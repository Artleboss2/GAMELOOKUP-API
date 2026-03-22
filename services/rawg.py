"""
Service client pour l'API RAWG.io
Gère la recherche de jeux, récupération des détails, retry automatique et rate limiting.
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
import aiohttp
from aiohttp import ClientSession, ClientTimeout, ClientError
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)

from config import settings

logger = logging.getLogger(__name__)


class RAWGAPIError(Exception):
    """Exception levée lors d'erreurs avec l'API RAWG"""
    pass


class RAWGRateLimitError(RAWGAPIError):
    """Exception levée lors de dépassement du rate limit"""
    pass


class RAWGNotFoundError(RAWGAPIError):
    """Exception levée quand un jeu n'est pas trouvé"""
    pass


class RAWGClient:
    """
    Client asynchrone pour l'API RAWG.io
    Implémente retry automatique, rate limiting et gestion des erreurs
    """
    
    BASE_URL = "https://api.rawg.io/api"
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialise le client RAWG
        
        Args:
            api_key: Clé API RAWG (optionnelle, utilise settings.RAWG_API_KEY par défaut)
        """
        self.api_key = api_key or settings.RAWG_API_KEY
        self.session: Optional[ClientSession] = None
        self._rate_limit_remaining = 100
        self._rate_limit_reset = datetime.now()
        
    async def __aenter__(self):
        """Context manager entry"""
        await self.connect()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        await self.close()
        
    async def connect(self):
        """Initialise la session HTTP"""
        if self.session is None or self.session.closed:
            timeout = ClientTimeout(total=30, connect=10)
            self.session = ClientSession(
                timeout=timeout,
                headers={
                    "User-Agent": "GameLookup-API/1.0",
                    "Accept": "application/json"
                }
            )
            logger.info("Session RAWG initialisée")
    
    async def close(self):
        """Ferme la session HTTP"""
        if self.session and not self.session.closed:
            await self.session.close()
            logger.info("Session RAWG fermée")
    
    def _check_rate_limit(self):
        """Vérifie si le rate limit est atteint"""
        if datetime.now() < self._rate_limit_reset and self._rate_limit_remaining <= 0:
            wait_time = (self._rate_limit_reset - datetime.now()).total_seconds()
            raise RAWGRateLimitError(
                f"Rate limit atteint. Réessayez dans {wait_time:.0f} secondes"
            )
    
    def _update_rate_limit(self, headers: Dict[str, str]):
        """
        Met à jour les informations de rate limit depuis les headers de réponse
        
        Args:
            headers: Headers HTTP de la réponse
        """
        try:
            if "X-RateLimit-Remaining" in headers:
                self._rate_limit_remaining = int(headers["X-RateLimit-Remaining"])
            
            if "X-RateLimit-Reset" in headers:
                reset_timestamp = int(headers["X-RateLimit-Reset"])
                self._rate_limit_reset = datetime.fromtimestamp(reset_timestamp)
                
        except (ValueError, KeyError) as e:
            logger.warning(f"Impossible de parser les headers de rate limit: {e}")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((ClientError, asyncio.TimeoutError)),
        before_sleep=before_sleep_log(logger, logging.WARNING)
    )
    async def _make_request(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Effectue une requête HTTP vers l'API RAWG avec retry automatique
        
        Args:
            endpoint: Endpoint API (ex: "/games")
            params: Paramètres de requête optionnels
            
        Returns:
            Données JSON de la réponse
            
        Raises:
            RAWGRateLimitError: Si le rate limit est atteint
            RAWGAPIError: Pour toute autre erreur API
        """
        await self.connect()
        self._check_rate_limit()
        
        # Ajoute la clé API aux paramètres
        if params is None:
            params = {}
        params["key"] = self.api_key
        
        url = f"{self.BASE_URL}{endpoint}"
        
        try:
            logger.debug(f"Requête RAWG: {endpoint} avec params: {params}")
            
            async with self.session.get(url, params=params) as response:
                self._update_rate_limit(response.headers)
                
                # Gestion des codes d'erreur HTTP
                if response.status == 429:
                    raise RAWGRateLimitError("Rate limit dépassé")
                
                if response.status == 404:
                    raise RAWGNotFoundError(f"Ressource non trouvée: {endpoint}")
                
                if response.status >= 400:
                    error_text = await response.text()
                    raise RAWGAPIError(
                        f"Erreur API RAWG {response.status}: {error_text}"
                    )
                
                data = await response.json()
                return data
                
        except aiohttp.ClientError as e:
            logger.error(f"Erreur client HTTP RAWG: {e}")
            raise RAWGAPIError(f"Erreur de connexion à RAWG: {str(e)}")
        
        except asyncio.TimeoutError:
            logger.error(f"Timeout lors de la requête RAWG: {endpoint}")
            raise RAWGAPIError(f"Timeout de la requête RAWG")
    
    async def search_games(
        self,
        query: str,
        page: int = 1,
        page_size: int = 10
    ) -> Dict[str, Any]:
        """
        Recherche des jeux par nom
        
        Args:
            query: Nom du jeu à rechercher
            page: Numéro de page (défaut: 1)
            page_size: Nombre de résultats par page (défaut: 10, max: 40)
            
        Returns:
            Dict contenant:
                - count: Nombre total de résultats
                - results: Liste des jeux trouvés
                - next: URL de la page suivante (si existe)
                - previous: URL de la page précédente (si existe)
        """
        params = {
            "search": query.strip(),
            "page": page,
            "page_size": min(page_size, 40)  # RAWG limite à 40
        }
        
        logger.info(f"Recherche RAWG pour: '{query}'")
        data = await self._make_request("/games", params)
        
        logger.info(f"Trouvé {data.get('count', 0)} résultats pour '{query}'")
        return data
    
    async def get_game_by_id(self, game_id: int) -> Dict[str, Any]:
        """
        Récupère les détails complets d'un jeu par son ID RAWG
        
        Args:
            game_id: ID RAWG du jeu
            
        Returns:
            Dict contenant tous les détails du jeu
            
        Raises:
            RAWGNotFoundError: Si le jeu n'existe pas
        """
        logger.info(f"Récupération des détails RAWG pour l'ID: {game_id}")
        data = await self._make_request(f"/games/{game_id}")
        return data
    
    async def get_game_by_slug(self, slug: str) -> Dict[str, Any]:
        """
        Récupère les détails d'un jeu par son slug RAWG
        
        Args:
            slug: Slug RAWG du jeu (ex: "the-witcher-3-wild-hunt")
            
        Returns:
            Dict contenant tous les détails du jeu
        """
        logger.info(f"Récupération des détails RAWG pour le slug: {slug}")
        data = await self._make_request(f"/games/{slug}")
        return data
    
    async def find_game_by_name(self, game_name: str) -> Optional[Dict[str, Any]]:
        """
        Trouve le jeu le plus pertinent correspondant au nom donné
        
        Args:
            game_name: Nom du jeu à rechercher
            
        Returns:
            Détails complets du jeu le plus pertinent, ou None si non trouvé
        """
        try:
            # Recherche avec le nom
            search_results = await self.search_games(game_name, page_size=5)
            
            if not search_results.get("results"):
                logger.warning(f"Aucun résultat RAWG pour: {game_name}")
                return None
            
            # Prend le premier résultat (le plus pertinent selon RAWG)
            best_match = search_results["results"][0]
            game_id = best_match["id"]
            
            # Récupère les détails complets
            game_details = await self.get_game_by_id(game_id)
            
            logger.info(
                f"Jeu RAWG trouvé: {game_details.get('name')} "
                f"(ID: {game_id}, score: {game_details.get('rating', 'N/A')})"
            )
            
            return game_details
            
        except RAWGNotFoundError:
            logger.warning(f"Jeu non trouvé sur RAWG: {game_name}")
            return None
        
        except RAWGAPIError as e:
            logger.error(f"Erreur lors de la recherche RAWG: {e}")
            raise
    
    async def get_game_screenshots(self, game_id: int) -> List[Dict[str, Any]]:
        """
        Récupère les captures d'écran d'un jeu
        
        Args:
            game_id: ID RAWG du jeu
            
        Returns:
            Liste des screenshots avec leurs URLs
        """
        logger.info(f"Récupération des screenshots pour le jeu ID: {game_id}")
        data = await self._make_request(f"/games/{game_id}/screenshots")
        return data.get("results", [])
    
    async def get_game_stores(self, game_id: int) -> List[Dict[str, Any]]:
        """
        Récupère les informations des stores où le jeu est disponible
        
        Args:
            game_id: ID RAWG du jeu
            
        Returns:
            Liste des stores avec URLs et IDs
        """
        logger.info(f"Récupération des stores pour le jeu ID: {game_id}")
        data = await self._make_request(f"/games/{game_id}/stores")
        return data.get("results", [])
    
    def extract_game_info(self, rawg_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extrait et normalise les informations importantes d'un jeu RAWG
        
        Args:
            rawg_data: Données brutes de l'API RAWG
            
        Returns:
            Dict avec les données normalisées et nettoyées
        """
        # Extraction des développeurs
        developers = [
            dev["name"] for dev in rawg_data.get("developers", [])
        ] if rawg_data.get("developers") else []
        
        # Extraction des éditeurs
        publishers = [
            pub["name"] for pub in rawg_data.get("publishers", [])
        ] if rawg_data.get("publishers") else []
        
        # Extraction des genres
        genres = [
            genre["name"] for genre in rawg_data.get("genres", [])
        ] if rawg_data.get("genres") else []
        
        # Extraction des plateformes
        platforms = [
            plat["platform"]["name"] for plat in rawg_data.get("platforms", [])
        ] if rawg_data.get("platforms") else []
        
        # Extraction des tags
        tags = [
            tag["name"] for tag in rawg_data.get("tags", [])[:10]  # Limite à 10
        ] if rawg_data.get("tags") else []
        
        # Extraction des stores
        stores = [
            {
                "name": store.get("store", {}).get("name"),
                "url": store.get("url")
            }
            for store in rawg_data.get("stores", [])
        ] if rawg_data.get("stores") else []
        
        return {
            "rawg_id": rawg_data.get("id"),
            "name": rawg_data.get("name"),
            "slug": rawg_data.get("slug"),
            "description": rawg_data.get("description_raw"),
            "released": rawg_data.get("released"),
            "rating": rawg_data.get("rating"),
            "rating_top": rawg_data.get("rating_top"),
            "ratings_count": rawg_data.get("ratings_count"),
            "reviews_count": rawg_data.get("reviews_text_count"),
            "metacritic": rawg_data.get("metacritic"),
            "playtime": rawg_data.get("playtime"),
            "background_image": rawg_data.get("background_image"),
            "background_image_additional": rawg_data.get("background_image_additional"),
            "website": rawg_data.get("website"),
            "developers": developers,
            "publishers": publishers,
            "genres": genres,
            "platforms": platforms,
            "tags": tags,
            "stores": stores,
            "esrb_rating": rawg_data.get("esrb_rating", {}).get("name") if rawg_data.get("esrb_rating") else None,
            "reddit_url": rawg_data.get("reddit_url"),
            "reddit_name": rawg_data.get("reddit_name"),
            "reddit_description": rawg_data.get("reddit_description"),
            "reddit_count": rawg_data.get("reddit_count"),
            "updated": rawg_data.get("updated"),
        }


# Instance globale pour réutilisation
_rawg_client: Optional[RAWGClient] = None


async def get_rawg_client() -> RAWGClient:
    """
    Récupère ou crée l'instance globale du client RAWG
    
    Returns:
        Instance du RAWGClient
    """
    global _rawg_client
    
    if _rawg_client is None:
        _rawg_client = RAWGClient()
        await _rawg_client.connect()
    
    return _rawg_client


async def close_rawg_client():
    """Ferme le client RAWG global"""
    global _rawg_client
    
    if _rawg_client is not None:
        await _rawg_client.close()
        _rawg_client = None