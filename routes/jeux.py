"""
Routes principales pour les endpoints jeux
GET /jeu/{nom} - Informations complètes sur un jeu
GET /jeu/{nom}/prix - Prix sur différentes plateformes
GET /jeu/{nom}/similaires - Jeux similaires recommandés
"""

from fastapi import APIRouter, HTTPException, Depends, Request
from sqlalchemy.orm import Session
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
import hashlib
import json
import time

from database.db import get_db
from database.models import Game, Price, CacheEntry, RateLimitEntry
from services.rawg_service import RAWGService
from services.cheapshark_service import CheapSharkService
from services.steam_service import SteamService
from config import settings

router = APIRouter(prefix="/jeu", tags=["Jeux"])

# Services
rawg_service = RAWGService()
cheapshark_service = CheapSharkService()
steam_service = SteamService()

# Configuration rate limiting
RATE_LIMIT_REQUESTS = 100  # Nombre de requêtes
RATE_LIMIT_WINDOW = 3600  # Par heure (en secondes)

# Configuration cache
CACHE_TTL = 3600  # 1 heure en secondes


def check_rate_limit(db: Session, client_ip: str) -> bool:
    """
    Vérifie si le client a dépassé la limite de requêtes
    """
    now = datetime.utcnow()
    window_start = now - timedelta(seconds=RATE_LIMIT_WINDOW)
    
    # Nettoyer les anciennes entrées
    db.query(RateLimitEntry).filter(
        RateLimitEntry.timestamp < window_start
    ).delete()
    
    # Compter les requêtes dans la fenêtre
    request_count = db.query(RateLimitEntry).filter(
        RateLimitEntry.client_ip == client_ip,
        RateLimitEntry.timestamp >= window_start
    ).count()
    
    if request_count >= RATE_LIMIT_REQUESTS:
        return False
    
    # Ajouter la nouvelle requête
    new_entry = RateLimitEntry(
        client_ip=client_ip,
        timestamp=now
    )
    db.add(new_entry)
    db.commit()
    
    return True


def get_cache_key(endpoint: str, game_name: str) -> str:
    """
    Génère une clé de cache unique pour l'endpoint et le jeu
    """
    raw = f"{endpoint}:{game_name.lower()}"
    return hashlib.md5(raw.encode()).hexdigest()


def get_from_cache(db: Session, cache_key: str) -> Optional[Dict[Any, Any]]:
    """
    Récupère les données du cache si elles sont valides
    """
    cache_entry = db.query(CacheEntry).filter(
        CacheEntry.cache_key == cache_key
    ).first()
    
    if not cache_entry:
        return None
    
    # Vérifier si le cache est expiré
    if cache_entry.expires_at < datetime.utcnow():
        db.delete(cache_entry)
        db.commit()
        return None
    
    try:
        return json.loads(cache_entry.data)
    except json.JSONDecodeError:
        db.delete(cache_entry)
        db.commit()
        return None


def save_to_cache(db: Session, cache_key: str, data: Dict[Any, Any]) -> None:
    """
    Sauvegarde les données dans le cache avec TTL
    """
    expires_at = datetime.utcnow() + timedelta(seconds=CACHE_TTL)
    
    # Supprimer l'ancienne entrée si elle existe
    db.query(CacheEntry).filter(
        CacheEntry.cache_key == cache_key
    ).delete()
    
    cache_entry = CacheEntry(
        cache_key=cache_key,
        data=json.dumps(data, default=str),
        expires_at=expires_at
    )
    
    db.add(cache_entry)
    db.commit()


async def get_client_ip(request: Request) -> str:
    """
    Récupère l'adresse IP du client en tenant compte des proxies
    """
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip
    
    return request.client.host if request.client else "unknown"


@router.get("/{nom}")
async def get_game_info(
    nom: str,
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Retourne toutes les informations sur un jeu vidéo
    
    Args:
        nom: Nom du jeu à rechercher
        
    Returns:
        Dict contenant:
        - informations_generales: nom, description, développeur, éditeur, etc.
        - notes: Metacritic, RAWG, Steam
        - plateformes: liste des plateformes disponibles
        - genres: liste des genres
        - tags: liste des tags
        - date_sortie: date de sortie du jeu
        - medias: screenshots, cover, vidéos
        - prix: prix sur différentes plateformes (si disponible)
        
    Raises:
        HTTPException 429: Rate limit dépassé
        HTTPException 404: Jeu non trouvé
        HTTPException 500: Erreur serveur
    """
    # Rate limiting
    client_ip = await get_client_ip(request)
    if not check_rate_limit(db, client_ip):
        raise HTTPException(
            status_code=429,
            detail={
                "error": "Rate limit exceeded",
                "message": f"Vous avez dépassé la limite de {RATE_LIMIT_REQUESTS} requêtes par heure",
                "retry_after": RATE_LIMIT_WINDOW
            }
        )
    
    # Cache
    cache_key = get_cache_key("game_info", nom)
    cached_data = get_from_cache(db, cache_key)
    if cached_data:
        cached_data["_from_cache"] = True
        return cached_data
    
    try:
        # Rechercher le jeu dans RAWG
        rawg_data = await rawg_service.search_game(nom)
        if not rawg_data:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "Game not found",
                    "message": f"Aucun jeu trouvé avec le nom '{nom}'",
                    "suggestion": "Vérifiez l'orthographe ou essayez un nom différent"
                }
            )
        
        # Récupérer les détails complets
        game_details = await rawg_service.get_game_details(rawg_data["id"])
        
        # Construire la réponse
        response = {
            "informations_generales": {
                "nom": game_details.get("name", "N/A"),
                "nom_slug": game_details.get("slug", ""),
                "description": game_details.get("description_raw", "N/A"),
                "description_html": game_details.get("description", "N/A"),
                "developpeurs": [dev["name"] for dev in game_details.get("developers", [])],
                "editeurs": [pub["name"] for pub in game_details.get("publishers", [])],
                "site_web": game_details.get("website", ""),
                "reddit": game_details.get("reddit_url", ""),
                "rawg_id": game_details.get("id"),
                "rawg_url": f"https://rawg.io/games/{game_details.get('slug', '')}"
            },
            "notes": {
                "metacritic": game_details.get("metacritic"),
                "metacritic_url": game_details.get("metacritic_url"),
                "rawg_rating": game_details.get("rating"),
                "rawg_rating_top": game_details.get("rating_top"),
                "nombre_avis": game_details.get("ratings_count", 0),
                "reviews_count": game_details.get("reviews_count", 0)
            },
            "plateformes": [
                {
                    "nom": platform["platform"]["name"],
                    "slug": platform["platform"]["slug"],
                    "requirements": platform.get("requirements")
                }
                for platform in game_details.get("platforms", [])
            ],
            "genres": [genre["name"] for genre in game_details.get("genres", [])],
            "tags": [tag["name"] for tag in game_details.get("tags", [])[:10]],  # Limiter à 10 tags
            "date_sortie": game_details.get("released"),
            "medias": {
                "cover": game_details.get("background_image"),
                "background_additional": game_details.get("background_image_additional"),
                "screenshots": [
                    screenshot["image"]
                    for screenshot in game_details.get("short_screenshots", [])[:5]
                ],
                "clip": game_details.get("clip", {}).get("clip") if game_details.get("clip") else None
            },
            "esrb_rating": game_details.get("esrb_rating", {}).get("name") if game_details.get("esrb_rating") else None,
            "playtime_moyen": game_details.get("playtime"),
            "achievements_count": game_details.get("achievements_count", 0),
            "stores": [
                {
                    "nom": store["store"]["name"],
                    "url": f"https://{store.get('url', '')}" if store.get('url') else None
                }
                for store in game_details.get("stores", [])
            ],
            "_metadata": {
                "timestamp": datetime.utcnow().isoformat(),
                "cache_ttl": CACHE_TTL,
                "source": "RAWG API"
            }
        }
        
        # Sauvegarder dans le cache
        save_to_cache(db, cache_key, response)
        
        # Sauvegarder ou mettre à jour dans la base de données
        existing_game = db.query(Game).filter(Game.rawg_id == game_details["id"]).first()
        if existing_game:
            existing_game.nom = game_details["name"]
            existing_game.slug = game_details.get("slug", "")
            existing_game.description = game_details.get("description_raw", "")
            existing_game.rating = game_details.get("rating")
            existing_game.metacritic = game_details.get("metacritic")
            existing_game.date_sortie = game_details.get("released")
            existing_game.image_url = game_details.get("background_image")
            existing_game.updated_at = datetime.utcnow()
        else:
            new_game = Game(
                rawg_id=game_details["id"],
                nom=game_details["name"],
                slug=game_details.get("slug", ""),
                description=game_details.get("description_raw", ""),
                rating=game_details.get("rating"),
                metacritic=game_details.get("metacritic"),
                date_sortie=game_details.get("released"),
                image_url=game_details.get("background_image")
            )
            db.add(new_game)
        
        db.commit()
        
        response["_from_cache"] = False
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "Internal server error",
                "message": "Une erreur est survenue lors de la récupération des données",
                "details": str(e) if settings.DEBUG else None
            }
        )


@router.get("/{nom}/prix")
async def get_game_prices(
    nom: str,
    request: Request,
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Retourne les prix du jeu sur différentes plateformes
    
    Args:
        nom: Nom du jeu à rechercher
        
    Returns:
        Dict contenant:
        - steam: prix Steam avec détails des soldes
        - epic: prix Epic Games Store
        - gog: prix GOG
        - meilleur_prix: meilleure offre disponible
        - historique: meilleur prix historique
        
    Raises:
        HTTPException 429: Rate limit dépassé
        HTTPException 404: Jeu non trouvé ou prix non disponibles
        HTTPException 500: Erreur serveur
    """
    # Rate limiting
    client_ip = await get_client_ip(request)
    if not check_rate_limit(db, client_ip):
        raise HTTPException(
            status_code=429,
            detail={
                "error": "Rate limit exceeded",
                "message": f"Vous avez dépassé la limite de {RATE_LIMIT_REQUESTS} requêtes par heure",
                "retry_after": RATE_LIMIT_WINDOW
            }
        )
    
    # Cache
    cache_key = get_cache_key("game_prices", nom)
    cached_data = get_from_cache(db, cache_key)
    if cached_data:
        cached_data["_from_cache"] = True
        return cached_data
    
    try:
        # D'abord, trouver le jeu via RAWG pour avoir le nom exact
        rawg_data = await rawg_service.search_game(nom)
        if not rawg_data:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "Game not found",
                    "message": f"Aucun jeu trouvé avec le nom '{nom}'"
                }
            )
        
        game_name = rawg_data["name"]
        
        # Rechercher les prix sur CheapShark
        cheapshark_prices = await cheapshark_service.search_game_deals(game_name)
        
        # Rechercher sur Steam
        steam_data = await steam_service.search_game(game_name)
        steam_prices = None
        if steam_data:
            steam_prices = await steam_service.get_game_price(steam_data["appid"])
        
        # Construire la réponse
        response = {
            "nom_jeu": game_name,
            "steam": None,
            "epic": None,
            "gog": None,
            "autres_magasins": [],
            "meilleur_prix": None,
            "prix_moyen": None,
            "_metadata": {
                "timestamp": datetime.utcnow().isoformat(),
                "cache_ttl": CACHE_TTL,
                "sources": ["CheapShark API", "Steam API"]
            }
        }
        
        all_prices = []
        
        # Traiter les prix CheapShark
        if cheapshark_prices:
            store_map = {
                "1": "steam",
                "2": "gamersgate",
                "3": "greenmangaming",
                "7": "gog",
                "8": "origin",
                "11": "humble",
                "13": "uplay",
                "15": "fanatical",
                "25": "epic"
            }
            
            for deal in cheapshark_prices[:10]:  # Limiter à 10 offres
                store_id = deal.get("storeID", "")
                store_name = store_map.get(store_id, f"Store {store_id}")
                
                price_data = {
                    "magasin": store_name,
                    "prix_normal": float(deal.get("normalPrice", 0)),
                    "prix_actuel": float(deal.get("salePrice", 0)),
                    "reduction": float(deal.get("savings", 0)),
                    "en_solde": float(deal.get("savings", 0)) > 0,
                    "deal_url": f"https://www.cheapshark.com/redirect?dealID={deal.get('dealID', '')}"
                }
                
                if store_name == "steam":
                    response["steam"] = price_data
                elif store_name == "epic":
                    response["epic"] = price_data
                elif store_name == "gog":
                    response["gog"] = price_data
                else:
                    response["autres_magasins"].append(price_data)
                
                if price_data["prix_actuel"] > 0:
                    all_prices.append(price_data["prix_actuel"])
        
        # Ajouter les prix Steam si disponibles et non déjà ajoutés
        if steam_prices and not response["steam"]:
            steam_price_data = {
                "magasin": "steam",
                "prix_normal": steam_prices.get("initial_price", 0),
                "prix_actuel": steam_prices.get("final_price", 0),
                "reduction": steam_prices.get("discount_percent", 0),
                "en_solde": steam_prices.get("discount_percent", 0) > 0,
                "devise": steam_prices.get("currency", "USD"),
                "appid": steam_data.get("appid"),
                "steam_url": f"https://store.steampowered.com/app/{steam_data.get('appid')}"
            }
            response["steam"] = steam_price_data
            if steam_price_data["prix_actuel"] > 0:
                all_prices.append(steam_price_data["prix_actuel"])
        
        # Calculer le meilleur prix et le prix moyen
        if all_prices:
            response["meilleur_prix"] = {
                "prix": min(all_prices),
                "devise": "USD"
            }
            response["prix_moyen"] = {
                "prix": round(sum(all_prices) / len(all_prices), 2),
                "devise": "USD"
            }
        
        # Si aucun prix trouvé
        if not all_prices:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "Prices not found",
                    "message": f"Aucun prix trouvé pour '{game_name}'",
                    "suggestion": "Le jeu n'est peut-être pas disponible sur les magasins suivis ou est gratuit"
                }
            )
        
        # Sauvegarder dans le cache
        save_to_cache(db, cache_key, response)
        
        # Sauvegarder dans la base de données
        game = db.query(Game).filter(Game.rawg_id == rawg_data["id"]).first()
        if game and response["steam"]:
            existing_price = db.query(Price).filter(
                Price.game_id == game.id,
                Price.store == "steam"
            ).first()
            
            if existing_price:
                existing_price.prix_normal = response["steam"]["prix_normal"]
                existing_price.prix_actuel = response["steam"]["prix_actuel"]
                existing_price.en_solde = response["steam"]["en_solde"]
                existing_price.reduction = response["steam"]["reduction"]
                existing_price.updated_at = datetime.utcnow()
            else:
                new_price = Price(
                    game_id=game.id,
                    store="steam",
                    prix_normal=response["steam"]["prix_normal"],
                    prix_actuel=response["steam"]["prix_actuel"],
                    en_solde=response["steam"]["en_solde"],
                    reduction=response["steam"]["reduction"]
                )
                db.add(new_price)
            
            db.commit()
        
        response["_from_cache"] = False
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "Internal server error",
                "message": "Une erreur est survenue lors de la récupération des prix",
                "details": str(e) if settings.DEBUG else None
            }
        )


@router.get("/{nom}/similaires")
async def get_similar_games(
    nom: str,
    request: Request,
    limit: int = 5,
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Retourne une liste de jeux similaires recommandés
    
    Args:
        nom: Nom du jeu de référence
        limit: Nombre de jeux similaires à retourner (max 20)
        
    Returns:
        Dict contenant:
        - jeu_reference: informations sur le jeu de départ
        - jeux_similaires: liste des jeux recommandés avec leurs infos
        
    Raises:
        HTTPException 429: Rate limit dépassé
        HTTPException 404: Jeu non trouvé
        HTTPException 500: Erreur serveur
    """
    # Rate limiting
    client_ip = await get_client_ip(request)
    if not check_rate_limit(db, client_ip):
        raise HTTPException(
            status_code=429,
            detail={
                "error": "Rate limit exceeded",
                "message": f"Vous avez dépassé la limite de {RATE_LIMIT_REQUESTS} requêtes par heure",
                "retry_after": RATE_LIMIT_WINDOW
            }
        )
    
    # Valider le paramètre limit
    if limit < 1 or limit > 20:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "Invalid parameter",
                "message": "Le paramètre 'limit' doit être entre 1 et 20"
            }
        )
    
    # Cache
    cache_key = get_cache_key(f"similar_games_{limit}", nom)
    cached_data = get_from_cache(db, cache_key)
    if cached_data:
        cached_data["_from_cache"] = True
        return cached_data
    
    try:
        # Rechercher le jeu de référence
        rawg_data = await rawg_service.search_game(nom)
        if not rawg_data:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "Game not found",
                    "message": f"Aucun jeu trouvé avec le nom '{nom}'"
                }
            )
        
        # Récupérer les jeux similaires
        similar_games = await rawg_service.get_similar_games(rawg_data["id"], limit)
        
        if not similar_games:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "No similar games found",
                    "message": f"Aucun jeu similaire trouvé pour '{rawg_data['name']}'"
                }
            )
        
        # Construire la réponse
        response = {
            "jeu_reference": {
                "nom": rawg_data["name"],
                "rawg_id": rawg_data["id"],
                "image": rawg_data.get("background_image"),
                "rating": rawg_data.get("rating"),
                "date_sortie": rawg_data.get("released")
            },
            "jeux_similaires": [
                {
                    "nom": game["name"],
                    "rawg_id": game["id"],
                    "slug": game["slug"],
                    "image": game.get("background_image"),
                    "rating": game.get("rating"),
                    "rating_top": game.get("rating_top"),
                    "date_sortie": game.get("released"),
                    "genres": [genre["name"] for genre in game.get("genres", [])],
                    "plateformes": [
                        platform["platform"]["name"]
                        for platform in game.get("platforms", [])
                    ],
                    "metacritic": game.get("metacritic"),
                    "playtime": game.get("playtime"),
                    "url": f"https://rawg.io/games/{game['slug']}"
                }
                for game in similar_games
            ],
            "criteres_similarite": [
                "Mêmes genres",
                "Même gameplay",
                "Même période",
                "Tags similaires"
            ],
            "_metadata": {
                "timestamp": datetime.utcnow().isoformat(),
                "cache_ttl": CACHE_TTL,
                "count": len(similar_games),
                "source": "RAWG API"
            }
        }
        
        # Sauvegarder dans le cache
        save_to_cache(db, cache_key, response)
        
        response["_from_cache"] = False
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "Internal server error",
                "message": "Une erreur est survenue lors de la récupération des jeux similaires",
                "details": str(e) if settings.DEBUG else None
            }
        )