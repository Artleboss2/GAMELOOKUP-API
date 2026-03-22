"""
Routes de recherche pour l'API GameLookup.
Endpoint GET /recherche avec recherche floue, filtres et pagination.
"""

from fastapi import APIRouter, Query, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta
import logging

from database import get_db
from models import Game, SearchCache
from config import settings
from services.rawg_service import RAWGService
from services.steam_service import SteamService
from services.cheapshark_service import CheapSharkService
from schemas import GameResponse, SearchResponse

router = APIRouter()
logger = logging.getLogger(__name__)

# Initialisation des services
rawg_service = RAWGService()
steam_service = SteamService()
cheapshark_service = CheapSharkService()


def calculate_similarity(query: str, text: str) -> float:
    """
    Calcule un score de similarité simple entre deux chaînes.
    Utilise une approche basée sur les sous-chaînes communes.
    
    Args:
        query: Terme de recherche
        text: Texte à comparer
        
    Returns:
        Score de similarité entre 0 et 1
    """
    query_lower = query.lower().strip()
    text_lower = text.lower().strip()
    
    # Correspondance exacte
    if query_lower == text_lower:
        return 1.0
    
    # Contient la requête complète
    if query_lower in text_lower:
        return 0.9
    
    # Le texte commence par la requête
    if text_lower.startswith(query_lower):
        return 0.85
    
    # Calcul basé sur les mots communs
    query_words = set(query_lower.split())
    text_words = set(text_lower.split())
    
    if not query_words or not text_words:
        return 0.0
    
    common_words = query_words.intersection(text_words)
    similarity = len(common_words) / max(len(query_words), len(text_words))
    
    return similarity


def get_cached_search(db: Session, query: str, platform: Optional[str], genre: Optional[str]) -> Optional[List[Game]]:
    """
    Récupère les résultats de recherche depuis le cache si disponibles.
    
    Args:
        db: Session de base de données
        query: Terme de recherche
        platform: Filtre de plateforme optionnel
        genre: Filtre de genre optionnel
        
    Returns:
        Liste de jeux depuis le cache ou None si expiré/inexistant
    """
    cache_key = f"{query}:{platform or ''}:{genre or ''}"
    
    cache_entry = db.query(SearchCache).filter(
        SearchCache.search_query == cache_key
    ).first()
    
    if cache_entry:
        # Vérifier si le cache est encore valide (1 heure)
        cache_age = datetime.utcnow() - cache_entry.created_at
        if cache_age < timedelta(hours=1):
            logger.info(f"Cache hit pour la recherche: {cache_key}")
            
            # Récupérer les IDs des jeux depuis le cache
            game_ids = [int(gid) for gid in cache_entry.game_ids.split(',') if gid]
            
            if game_ids:
                games = db.query(Game).filter(Game.id.in_(game_ids)).all()
                # Trier selon l'ordre du cache
                games_dict = {game.id: game for game in games}
                return [games_dict[gid] for gid in game_ids if gid in games_dict]
        else:
            # Cache expiré, le supprimer
            db.delete(cache_entry)
            db.commit()
            logger.info(f"Cache expiré pour: {cache_key}")
    
    return None


def save_search_cache(db: Session, query: str, platform: Optional[str], genre: Optional[str], game_ids: List[int]):
    """
    Sauvegarde les résultats de recherche dans le cache.
    
    Args:
        db: Session de base de données
        query: Terme de recherche
        platform: Filtre de plateforme
        genre: Filtre de genre
        game_ids: Liste des IDs de jeux trouvés
    """
    cache_key = f"{query}:{platform or ''}:{genre or ''}"
    
    # Supprimer l'ancien cache si existant
    db.query(SearchCache).filter(SearchCache.search_query == cache_key).delete()
    
    # Créer nouvelle entrée de cache
    cache_entry = SearchCache(
        search_query=cache_key,
        game_ids=','.join(map(str, game_ids))
    )
    
    db.add(cache_entry)
    db.commit()
    logger.info(f"Cache sauvegardé pour: {cache_key} ({len(game_ids)} résultats)")


async def search_games_from_apis(query: str, platform: Optional[str], genre: Optional[str]) -> List[dict]:
    """
    Recherche des jeux via les APIs externes (RAWG principalement).
    
    Args:
        query: Terme de recherche
        platform: Filtre de plateforme
        genre: Filtre de genre
        
    Returns:
        Liste de dictionnaires contenant les données des jeux
    """
    games_data = []
    
    try:
        # Recherche via RAWG API
        rawg_params = {"search": query, "page_size": 20}
        
        if platform:
            # Mapping des noms de plateformes vers les IDs RAWG
            platform_map = {
                "pc": "4",
                "playstation": "187",  # PlayStation (général)
                "ps5": "187",
                "ps4": "18",
                "xbox": "186",  # Xbox (général)
                "xbox-series-x": "186",
                "xbox-one": "1",
                "nintendo-switch": "7",
                "nintendo": "7"
            }
            platform_id = platform_map.get(platform.lower())
            if platform_id:
                rawg_params["platforms"] = platform_id
        
        if genre:
            rawg_params["genres"] = genre.lower()
        
        rawg_results = await rawg_service.search_games(query, **rawg_params)
        
        if rawg_results and "results" in rawg_results:
            for game in rawg_results["results"]:
                game_data = {
                    "name": game.get("name", ""),
                    "slug": game.get("slug", ""),
                    "rawg_id": game.get("id"),
                    "description": game.get("description_raw", ""),
                    "released": game.get("released"),
                    "rating": game.get("rating", 0.0),
                    "metacritic": game.get("metacritic"),
                    "platforms": [p["platform"]["name"] for p in game.get("platforms", [])],
                    "genres": [g["name"] for g in game.get("genres", [])],
                    "background_image": game.get("background_image", "")
                }
                games_data.append(game_data)
        
        logger.info(f"Trouvé {len(games_data)} jeux via RAWG pour '{query}'")
        
    except Exception as e:
        logger.error(f"Erreur lors de la recherche via APIs: {e}")
        # Ne pas lever d'exception, retourner une liste vide
    
    return games_data


def filter_and_rank_results(games: List[Game], query: str, platform: Optional[str], genre: Optional[str]) -> List[Game]:
    """
    Filtre et classe les résultats par pertinence.
    
    Args:
        games: Liste de jeux à filtrer
        query: Terme de recherche
        platform: Filtre de plateforme
        genre: Filtre de genre
        
    Returns:
        Liste de jeux filtrés et triés par pertinence
    """
    filtered = []
    
    for game in games:
        # Appliquer les filtres de plateforme
        if platform and game.platforms:
            platforms_lower = game.platforms.lower()
            if platform.lower() not in platforms_lower:
                continue
        
        # Appliquer les filtres de genre
        if genre and game.genres:
            genres_lower = game.genres.lower()
            if genre.lower() not in genres_lower:
                continue
        
        # Calculer le score de pertinence
        similarity = calculate_similarity(query, game.name)
        
        # Bonus pour les jeux très bien notés
        if game.rating and game.rating >= 4.5:
            similarity += 0.05
        
        filtered.append((game, similarity))
    
    # Trier par score de pertinence décroissant
    filtered.sort(key=lambda x: x[1], reverse=True)
    
    return [game for game, _ in filtered]


@router.get("/recherche", response_model=SearchResponse, tags=["Recherche"])
async def rechercher_jeux(
    q: str = Query(..., min_length=1, description="Terme de recherche (nom du jeu)"),
    platform: Optional[str] = Query(None, description="Filtre par plateforme (ex: pc, playstation, xbox, nintendo-switch)"),
    genre: Optional[str] = Query(None, description="Filtre par genre (ex: action, rpg, adventure)"),
    page: int = Query(1, ge=1, description="Numéro de page (commence à 1)"),
    page_size: int = Query(10, ge=1, le=50, description="Nombre de résultats par page (max 50)"),
    db: Session = Depends(get_db)
):
    """
    Recherche de jeux avec recherche floue, filtres et pagination.
    
    **Fonctionnalités:**
    - Recherche floue sur les noms de jeux
    - Filtrage par plateforme et genre
    - Pagination des résultats
    - Cache des résultats (1 heure)
    - Recherche en base de données locale + APIs externes
    
    **Plateformes supportées:**
    - pc, playstation, ps4, ps5, xbox, xbox-one, xbox-series-x, nintendo-switch
    
    **Genres supportés:**
    - action, adventure, rpg, strategy, shooter, puzzle, racing, sports, simulation, etc.
    
    **Exemples:**
    - `/recherche?q=witcher`
    - `/recherche?q=zelda&platform=nintendo-switch`
    - `/recherche?q=souls&genre=rpg&page=2&page_size=20`
    """
    
    try:
        logger.info(f"Recherche: q={q}, platform={platform}, genre={genre}, page={page}")
        
        # Vérifier le cache
        cached_games = get_cached_search(db, q, platform, genre)
        
        if cached_games:
            all_games = cached_games
        else:
            # Rechercher dans la base de données locale
            query_filter = db.query(Game)
            
            # Recherche floue sur le nom
            query_filter = query_filter.filter(Game.name.ilike(f"%{q}%"))
            
            local_games = query_filter.all()
            
            # Rechercher aussi via les APIs
            api_games_data = await search_games_from_apis(q, platform, genre)
            
            # Fusionner et dédupliquer les résultats
            existing_names = {game.name.lower() for game in local_games}
            new_games = []
            
            for game_data in api_games_data:
                if game_data["name"].lower() not in existing_names:
                    # Créer un nouveau jeu en base
                    new_game = Game(
                        name=game_data["name"],
                        slug=game_data["slug"],
                        rawg_id=game_data.get("rawg_id"),
                        description=game_data.get("description", ""),
                        released=game_data.get("released"),
                        rating=game_data.get("rating"),
                        metacritic_score=game_data.get("metacritic"),
                        platforms=",".join(game_data.get("platforms", [])),
                        genres=",".join(game_data.get("genres", [])),
                        background_image=game_data.get("background_image", "")
                    )
                    db.add(new_game)
                    new_games.append(new_game)
                    existing_names.add(game_data["name"].lower())
            
            if new_games:
                db.commit()
                for game in new_games:
                    db.refresh(game)
                logger.info(f"Ajouté {len(new_games)} nouveaux jeux en base")
            
            # Combiner tous les résultats
            all_games = local_games + new_games
            
            # Filtrer et classer par pertinence
            all_games = filter_and_rank_results(all_games, q, platform, genre)
            
            # Sauvegarder dans le cache
            if all_games:
                save_search_cache(db, q, platform, genre, [game.id for game in all_games])
        
        # Pagination
        total_results = len(all_games)
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        
        paginated_games = all_games[start_idx:end_idx]
        
        # Calculer les métadonnées de pagination
        total_pages = (total_results + page_size - 1) // page_size
        has_next = page < total_pages
        has_previous = page > 1
        
        logger.info(f"Retour de {len(paginated_games)} résultats (page {page}/{total_pages})")
        
        return SearchResponse(
            query=q,
            total_results=total_results,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=has_next,
            has_previous=has_previous,
            results=[
                GameResponse(
                    id=game.id,
                    name=game.name,
                    slug=game.slug,
                    description=game.description or "",
                    released=game.released,
                    rating=game.rating,
                    metacritic_score=game.metacritic_score,
                    platforms=game.platforms.split(",") if game.platforms else [],
                    genres=game.genres.split(",") if game.genres else [],
                    background_image=game.background_image,
                    steam_appid=game.steam_appid,
                    prices={
                        "steam": game.price_steam,
                        "epic": game.price_epic,
                        "gog": game.price_gog
                    } if any([game.price_steam, game.price_epic, game.price_gog]) else None,
                    created_at=game.created_at,
                    updated_at=game.updated_at
                ) for game in paginated_games
            ]
        )
        
    except Exception as e:
        logger.error(f"Erreur lors de la recherche: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la recherche: {str(e)}"
        )