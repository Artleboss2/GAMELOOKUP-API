"""
Service d'intégration avec l'API CheapShark pour récupérer les prix des jeux
sur différentes plateformes (Steam, Epic Games, GOG, etc.)
"""

import logging
from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
import httpx
from sqlalchemy.orm import Session

from config import settings
from models.game import GamePrice, PriceHistory
from services.cache import CacheService

logger = logging.getLogger(__name__)


class CheapSharkService:
    """Client pour interagir avec l'API CheapShark"""
    
    BASE_URL = "https://www.cheapshark.com/api/1.0"
    
    # Mapping des store IDs CheapShark vers noms lisibles
    STORE_NAMES = {
        "1": "Steam",
        "2": "GamersGate",
        "3": "GreenManGaming",
        "4": "Amazon",
        "5": "GameStop",
        "6": "Direct2Drive",
        "7": "GOG",
        "8": "Origin",
        "9": "Humble Store",
        "10": "Uplay",
        "11": "Fanatical",
        "12": "WinGameStore",
        "13": "GameBillet",
        "14": "DLGamer",
        "15": "Noctre",
        "16": "DreamGame",
        "17": "IndieGala",
        "18": "Gamesplanet",
        "19": "Voidu",
        "20": "Epic Games Store",
        "21": "Razer Game Store",
        "22": "GameJolt",
        "23": "Gamesload",
        "24": "2Game",
        "25": "IndieGalaStore",
        "26": "AllYouPlay",
        "27": "SquareEnixStore",
        "28": "Playfield",
        "29": "Chrono.gg",
        "30": "ZOOM Platform",
    }
    
    def __init__(self):
        """Initialise le service CheapShark"""
        self.cache_service = CacheService()
        self.client = httpx.AsyncClient(
            timeout=30.0,
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
            headers={"User-Agent": "GameLookupAPI/1.0"}
        )
    
    async def close(self):
        """Ferme les connexions HTTP"""
        await self.client.aclose()
    
    async def search_game(self, game_title: str, exact: bool = False) -> Optional[str]:
        """
        Recherche un jeu sur CheapShark et retourne son ID
        
        Args:
            game_title: Titre du jeu à rechercher
            exact: Si True, recherche une correspondance exacte
            
        Returns:
            L'ID du jeu CheapShark ou None si non trouvé
        """
        cache_key = f"cheapshark_search:{game_title.lower()}:{exact}"
        cached = self.cache_service.get(cache_key)
        
        if cached:
            logger.info(f"CheapShark search cache hit for: {game_title}")
            return cached
        
        try:
            params = {
                "title": game_title,
                "exact": "1" if exact else "0",
                "limit": 1
            }
            
            response = await self.client.get(
                f"{self.BASE_URL}/games",
                params=params
            )
            response.raise_for_status()
            
            games = response.json()
            
            if not games:
                logger.warning(f"No game found on CheapShark for: {game_title}")
                return None
            
            game_id = games[0].get("gameID")
            
            # Cache pour 24 heures
            if game_id:
                self.cache_service.set(cache_key, game_id, ttl=86400)
            
            return game_id
            
        except httpx.HTTPError as e:
            logger.error(f"CheapShark search error for {game_title}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in CheapShark search: {e}")
            return None
    
    async def get_game_deals(self, game_id: str) -> Optional[Dict[str, Any]]:
        """
        Récupère les deals actuels pour un jeu spécifique
        
        Args:
            game_id: ID CheapShark du jeu
            
        Returns:
            Dictionnaire contenant les informations de prix
        """
        cache_key = f"cheapshark_deals:{game_id}"
        cached = self.cache_service.get(cache_key)
        
        if cached:
            logger.info(f"CheapShark deals cache hit for game ID: {game_id}")
            return cached
        
        try:
            response = await self.client.get(
                f"{self.BASE_URL}/games",
                params={"id": game_id}
            )
            response.raise_for_status()
            
            data = response.json()
            
            # Cache pour 1 heure (les prix changent fréquemment)
            self.cache_service.set(cache_key, data, ttl=3600)
            
            return data
            
        except httpx.HTTPError as e:
            logger.error(f"CheapShark deals error for game {game_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting CheapShark deals: {e}")
            return None
    
    def _parse_deal_data(self, deal_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse les données de deal CheapShark en format standardisé
        
        Args:
            deal_data: Données brutes de l'API CheapShark
            
        Returns:
            Dictionnaire avec les prix formatés
        """
        info = deal_data.get("info", {})
        cheapest_price = deal_data.get("cheapestPriceEver", {})
        
        # Récupère tous les deals disponibles
        deals = deal_data.get("deals", [])
        
        # Organise les prix par store
        prices_by_store = {}
        lowest_price = None
        lowest_store = None
        
        for deal in deals:
            store_id = deal.get("storeID")
            store_name = self.STORE_NAMES.get(store_id, f"Store {store_id}")
            
            retail_price = float(deal.get("retailPrice", 0))
            sale_price = float(deal.get("price", 0))
            savings = float(deal.get("savings", 0))
            
            prices_by_store[store_name] = {
                "regular_price": retail_price,
                "sale_price": sale_price,
                "discount_percent": round(savings, 2),
                "is_on_sale": sale_price < retail_price,
                "store_id": store_id
            }
            
            # Trouve le prix le plus bas actuel
            if lowest_price is None or sale_price < lowest_price:
                lowest_price = sale_price
                lowest_store = store_name
        
        return {
            "title": info.get("title", "Unknown"),
            "steam_app_id": info.get("steamAppID"),
            "prices_by_store": prices_by_store,
            "lowest_current_price": lowest_price,
            "lowest_price_store": lowest_store,
            "historical_low": {
                "price": float(cheapest_price.get("price", 0)) if cheapest_price else None,
                "date": datetime.fromtimestamp(
                    int(cheapest_price.get("date", 0))
                ).isoformat() if cheapest_price and cheapest_price.get("date") else None
            },
            "total_stores": len(deals),
            "last_updated": datetime.utcnow().isoformat()
        }
    
    async def get_game_prices(
        self,
        game_title: str,
        db: Session,
        exact: bool = False
    ) -> Optional[Dict[str, Any]]:
        """
        Récupère toutes les informations de prix pour un jeu
        
        Args:
            game_title: Titre du jeu
            db: Session de base de données
            exact: Recherche exacte ou non
            
        Returns:
            Dictionnaire complet avec tous les prix
        """
        # Recherche le jeu
        game_id = await self.search_game(game_title, exact=exact)
        
        if not game_id:
            # Tente une recherche moins stricte si la recherche exacte échoue
            if exact:
                logger.info(f"Retrying search without exact match for: {game_title}")
                game_id = await self.search_game(game_title, exact=False)
            
            if not game_id:
                return None
        
        # Récupère les deals
        deal_data = await self.get_game_deals(game_id)
        
        if not deal_data:
            return None
        
        # Parse les données
        parsed_data = self._parse_deal_data(deal_data)
        
        # Sauvegarde en base de données
        try:
            self._save_to_database(db, game_title, parsed_data)
        except Exception as e:
            logger.error(f"Error saving CheapShark data to database: {e}")
        
        return parsed_data
    
    def _save_to_database(
        self,
        db: Session,
        game_title: str,
        price_data: Dict[str, Any]
    ):
        """
        Sauvegarde les données de prix en base de données
        
        Args:
            db: Session de base de données
            game_title: Titre du jeu
            price_data: Données de prix parsées
        """
        timestamp = datetime.utcnow()
        
        # Sauvegarde pour chaque store
        for store_name, store_data in price_data.get("prices_by_store", {}).items():
            # Crée ou met à jour le prix actuel
            game_price = db.query(GamePrice).filter(
                GamePrice.game_title == game_title,
                GamePrice.store == store_name
            ).first()
            
            if game_price:
                game_price.regular_price = store_data["regular_price"]
                game_price.sale_price = store_data["sale_price"]
                game_price.discount_percent = store_data["discount_percent"]
                game_price.is_on_sale = store_data["is_on_sale"]
                game_price.last_updated = timestamp
            else:
                game_price = GamePrice(
                    game_title=game_title,
                    store=store_name,
                    regular_price=store_data["regular_price"],
                    sale_price=store_data["sale_price"],
                    discount_percent=store_data["discount_percent"],
                    is_on_sale=store_data["is_on_sale"],
                    currency="USD",
                    last_updated=timestamp
                )
                db.add(game_price)
            
            # Ajoute à l'historique
            price_history = PriceHistory(
                game_title=game_title,
                store=store_name,
                price=store_data["sale_price"],
                discount_percent=store_data["discount_percent"],
                timestamp=timestamp
            )
            db.add(price_history)
        
        db.commit()
        logger.info(f"Saved CheapShark price data for {game_title}")
    
    async def get_price_history(
        self,
        db: Session,
        game_title: str,
        store: Optional[str] = None,
        days: int = 30
    ) -> List[Dict[str, Any]]:
        """
        Récupère l'historique des prix depuis la base de données
        
        Args:
            db: Session de base de données
            game_title: Titre du jeu
            store: Nom du store (optionnel, tous si None)
            days: Nombre de jours d'historique
            
        Returns:
            Liste d'entrées d'historique de prix
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        query = db.query(PriceHistory).filter(
            PriceHistory.game_title == game_title,
            PriceHistory.timestamp >= cutoff_date
        )
        
        if store:
            query = query.filter(PriceHistory.store == store)
        
        history = query.order_by(PriceHistory.timestamp.desc()).all()
        
        return [
            {
                "store": entry.store,
                "price": entry.price,
                "discount_percent": entry.discount_percent,
                "timestamp": entry.timestamp.isoformat()
            }
            for entry in history
        ]
    
    async def get_best_current_deal(
        self,
        game_title: str
    ) -> Optional[Dict[str, Any]]:
        """
        Trouve le meilleur deal actuel pour un jeu
        
        Args:
            game_title: Titre du jeu
            
        Returns:
            Informations sur le meilleur deal ou None
        """
        price_data = await self.get_game_prices(game_title, None, exact=False)
        
        if not price_data or not price_data.get("prices_by_store"):
            return None
        
        best_deal = None
        best_price = float('inf')
        
        for store_name, store_data in price_data["prices_by_store"].items():
            if store_data["sale_price"] < best_price:
                best_price = store_data["sale_price"]
                best_deal = {
                    "store": store_name,
                    "price": store_data["sale_price"],
                    "regular_price": store_data["regular_price"],
                    "discount_percent": store_data["discount_percent"],
                    "savings": round(
                        store_data["regular_price"] - store_data["sale_price"],
                        2
                    )
                }
        
        return best_deal
    
    async def compare_prices(
        self,
        game_title: str,
        stores: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Compare les prix entre différents stores
        
        Args:
            game_title: Titre du jeu
            stores: Liste des stores à comparer (tous si None)
            
        Returns:
            Comparaison des prix
        """
        price_data = await self.get_game_prices(game_title, None, exact=False)
        
        if not price_data or not price_data.get("prices_by_store"):
            return {
                "game_title": game_title,
                "comparison": {},
                "error": "No price data available"
            }
        
        all_prices = price_data["prices_by_store"]
        
        # Filtre par stores si spécifié
        if stores:
            all_prices = {
                k: v for k, v in all_prices.items()
                if k in stores
            }
        
        # Trie par prix croissant
        sorted_prices = sorted(
            all_prices.items(),
            key=lambda x: x[1]["sale_price"]
        )
        
        return {
            "game_title": price_data.get("title", game_title),
            "comparison": dict(sorted_prices),
            "best_deal": {
                "store": sorted_prices[0][0],
                "price": sorted_prices[0][1]["sale_price"]
            } if sorted_prices else None,
            "worst_deal": {
                "store": sorted_prices[-1][0],
                "price": sorted_prices[-1][1]["sale_price"]
            } if sorted_prices else None,
            "price_range": {
                "min": sorted_prices[0][1]["sale_price"] if sorted_prices else 0,
                "max": sorted_prices[-1][1]["sale_price"] if sorted_prices else 0,
                "difference": round(
                    sorted_prices[-1][1]["sale_price"] - sorted_prices[0][1]["sale_price"],
                    2
                ) if len(sorted_prices) > 1 else 0
            },
            "total_stores": len(sorted_prices)
        }