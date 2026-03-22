"""
Service Steam Store API
Recherche d'appid par nom de jeu et récupération des détails/prix
"""

import asyncio
import re
from typing import Optional, Dict, Any
from urllib.parse import quote_plus
import aiohttp
from datetime import datetime

from config import settings


class SteamService:
    """Client pour interagir avec Steam Store API"""
    
    STORE_API_BASE = "https://store.steampowered.com/api"
    SEARCH_URL = "https://store.steampowered.com/search/suggest"
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        
    async def _get_session(self) -> aiohttp.ClientSession:
        """Récupère ou crée une session aiohttp"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=settings.API_TIMEOUT)
            self.session = aiohttp.ClientSession(
                timeout=timeout,
                headers={
                    'User-Agent': 'GameLookupAPI/1.0',
                    'Accept': 'application/json'
                }
            )
        return self.session
    
    async def close(self):
        """Ferme la session aiohttp"""
        if self.session and not self.session.closed:
            await self.session.close()
            
    async def _search_appid(self, game_name: str) -> Optional[int]:
        """
        Recherche l'appid Steam d'un jeu par son nom
        Utilise l'endpoint de suggestion de recherche Steam
        """
        try:
            session = await self._get_session()
            url = f"{self.SEARCH_URL}"
            params = {
                'term': game_name,
                'f': 'json',
                'cc': 'US',
                'l': 'english'
            }
            
            async with session.get(url, params=params) as response:
                if response.status != 200:
                    return None
                    
                # Steam retourne du HTML/JSON mixte, on doit parser
                text = await response.text()
                
                # Recherche du premier appid dans la réponse
                # Format: data-ds-appid="XXXXX"
                match = re.search(r'data-ds-appid="(\d+)"', text)
                if match:
                    return int(match.group(1))
                
                # Alternative: chercher dans les URLs
                # Format: /app/XXXXX/
                match = re.search(r'/app/(\d+)/', text)
                if match:
                    return int(match.group(1))
                    
                return None
                
        except asyncio.TimeoutError:
            return None
        except Exception as e:
            print(f"Erreur recherche Steam appid: {e}")
            return None
    
    async def _get_app_details(self, appid: int) -> Optional[Dict[str, Any]]:
        """
        Récupère les détails d'un jeu Steam via appid
        Utilise l'API appdetails officielle
        """
        try:
            session = await self._get_session()
            url = f"{self.STORE_API_BASE}/appdetails"
            params = {
                'appids': appid,
                'cc': 'us',  # Pour prix USD
                'l': 'english'
            }
            
            async with session.get(url, params=params) as response:
                if response.status != 200:
                    return None
                    
                data = await response.json()
                
                # Format de réponse: {appid: {success: bool, data: {}}}
                app_data = data.get(str(appid))
                if not app_data or not app_data.get('success'):
                    return None
                    
                return app_data.get('data')
                
        except asyncio.TimeoutError:
            return None
        except Exception as e:
            print(f"Erreur récupération détails Steam: {e}")
            return None
    
    def _parse_price_data(self, price_overview: Optional[Dict]) -> Dict[str, Any]:
        """
        Parse les données de prix Steam
        Gère les jeux gratuits et les prix en différentes devises
        """
        if not price_overview:
            return {
                'is_free': True,
                'price_usd': 0.0,
                'price_cad': 0.0,
                'original_price_usd': 0.0,
                'discount_percent': 0,
                'on_sale': False
            }
        
        # Prix en centimes, diviser par 100
        final_price = price_overview.get('final', 0) / 100
        initial_price = price_overview.get('initial', 0) / 100
        discount = price_overview.get('discount_percent', 0)
        
        return {
            'is_free': False,
            'price_usd': final_price,
            'price_cad': final_price * 1.35,  # Approximation CAD
            'original_price_usd': initial_price if initial_price > 0 else final_price,
            'discount_percent': discount,
            'on_sale': discount > 0,
            'currency': price_overview.get('currency', 'USD')
        }
    
    def _parse_requirements(self, data: Dict) -> Dict[str, Any]:
        """Parse les configuration requise système"""
        pc_requirements = data.get('pc_requirements', {})
        
        return {
            'minimum': self._clean_html(pc_requirements.get('minimum', '')),
            'recommended': self._clean_html(pc_requirements.get('recommended', ''))
        }
    
    def _clean_html(self, html: str) -> str:
        """Nettoie les balises HTML basiques"""
        if not html:
            return ''
        # Supprimer les balises HTML
        clean = re.sub(r'<[^>]+>', '', html)
        # Supprimer les espaces multiples
        clean = re.sub(r'\s+', ' ', clean)
        return clean.strip()
    
    def _extract_screenshots(self, data: Dict) -> list:
        """Extrait les URLs des screenshots"""
        screenshots = data.get('screenshots', [])
        return [
            {
                'id': shot.get('id'),
                'thumbnail': shot.get('path_thumbnail'),
                'full': shot.get('path_full')
            }
            for shot in screenshots[:5]  # Limite à 5 screenshots
        ]
    
    def _extract_categories(self, data: Dict) -> list:
        """Extrait les catégories Steam (multijoueur, solo, etc.)"""
        categories = data.get('categories', [])
        return [cat.get('description') for cat in categories if cat.get('description')]
    
    def _extract_genres(self, data: Dict) -> list:
        """Extrait les genres Steam"""
        genres = data.get('genres', [])
        return [genre.get('description') for genre in genres if genre.get('description')]
    
    async def get_game_info(self, game_name: str) -> Optional[Dict[str, Any]]:
        """
        Point d'entrée principal: récupère toutes les infos Steam pour un jeu
        
        Args:
            game_name: Nom du jeu à rechercher
            
        Returns:
            Dictionnaire avec toutes les données Steam ou None si non trouvé
        """
        try:
            # Étape 1: Trouver l'appid
            appid = await self._search_appid(game_name)
            if not appid:
                return None
            
            # Étape 2: Récupérer les détails
            details = await self._get_app_details(appid)
            if not details:
                return None
            
            # Étape 3: Parser et structurer les données
            price_data = self._parse_price_data(details.get('price_overview'))
            
            # Déterminer si le jeu est gratuit
            is_free = details.get('is_free', False) or price_data['is_free']
            
            return {
                'steam_appid': appid,
                'name': details.get('name'),
                'is_free': is_free,
                'pricing': price_data,
                'release_date': {
                    'coming_soon': details.get('release_date', {}).get('coming_soon', False),
                    'date': details.get('release_date', {}).get('date', 'N/A')
                },
                'short_description': details.get('short_description', ''),
                'header_image': details.get('header_image'),
                'developers': details.get('developers', []),
                'publishers': details.get('publishers', []),
                'platforms': {
                    'windows': details.get('platforms', {}).get('windows', False),
                    'mac': details.get('platforms', {}).get('mac', False),
                    'linux': details.get('platforms', {}).get('linux', False)
                },
                'metacritic_score': details.get('metacritic', {}).get('score'),
                'categories': self._extract_categories(details),
                'genres': self._extract_genres(details),
                'screenshots': self._extract_screenshots(details),
                'system_requirements': self._parse_requirements(details),
                'website': details.get('website'),
                'supported_languages': self._clean_html(details.get('supported_languages', '')),
                'steam_url': f"https://store.steampowered.com/app/{appid}"
            }
            
        except Exception as e:
            print(f"Erreur get_game_info Steam: {e}")
            return None


# Instance globale réutilisable
_steam_service: Optional[SteamService] = None


def get_steam_service() -> SteamService:
    """Factory pour obtenir l'instance du service Steam"""
    global _steam_service
    if _steam_service is None:
        _steam_service = SteamService()
    return _steam_service


async def cleanup_steam_service():
    """Nettoie les ressources du service Steam"""
    global _steam_service
    if _steam_service:
        await _steam_service.close()
        _steam_service = None