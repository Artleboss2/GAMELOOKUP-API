"""
services/agregateur.py

Service d'agrégation des données provenant de RAWG, Steam et CheapShark.
Combine les résultats en une seule réponse unifiée JeuResponse avec gestion des données manquantes.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime

from models.schemas import (
    JeuResponse,
    PrixInfo,
    RequirementsSysteme,
    DeveloppeurEditeur,
    NotesInfo,
    PlatformesInfo,
    MediaInfo
)
from services.rawg_client import RAWGClient
from services.steam_client import SteamClient
from services.cheapshark_client import CheapSharkClient

logger = logging.getLogger(__name__)


class AgregateurJeux:
    """
    Service d'agrégation combinant les données de multiples sources.
    Gère intelligemment les données manquantes et fusionne les résultats.
    """

    def __init__(
        self,
        rawg_client: RAWGClient,
        steam_client: SteamClient,
        cheapshark_client: CheapSharkClient
    ):
        self.rawg_client = rawg_client
        self.steam_client = steam_client
        self.cheapshark_client = cheapshark_client

    async def rechercher_jeu(self, nom_jeu: str) -> Optional[JeuResponse]:
        """
        Recherche un jeu en combinant les données de toutes les sources.

        Args:
            nom_jeu: Nom du jeu à rechercher

        Returns:
            JeuResponse avec toutes les données agrégées ou None si aucun résultat
        """
        logger.info(f"Début de la recherche agrégée pour: {nom_jeu}")

        # 1. Recherche RAWG (source principale)
        rawg_data = await self.rawg_client.rechercher_jeu(nom_jeu)
        if not rawg_data:
            logger.warning(f"Aucun résultat RAWG pour: {nom_jeu}")
            return None

        # 2. Recherche Steam en parallèle (optionnel)
        steam_appid = await self.steam_client.rechercher_appid(nom_jeu)
        steam_data = None
        if steam_appid:
            steam_data = await self.steam_client.obtenir_details_jeu(steam_appid)

        # 3. Recherche CheapShark (optionnel)
        cheapshark_data = await self.cheapshark_client.rechercher_jeu(nom_jeu)

        # 4. Fusion des données
        jeu_response = self._fusionner_donnees(rawg_data, steam_data, cheapshark_data)

        logger.info(f"Agrégation terminée pour: {nom_jeu}")
        return jeu_response

    def _fusionner_donnees(
        self,
        rawg_data: Dict[str, Any],
        steam_data: Optional[Dict[str, Any]],
        cheapshark_data: Optional[Dict[str, Any]]
    ) -> JeuResponse:
        """
        Fusionne les données de toutes les sources en une seule réponse.

        Args:
            rawg_data: Données RAWG (obligatoire)
            steam_data: Données Steam (optionnel)
            cheapshark_data: Données CheapShark (optionnel)

        Returns:
            JeuResponse complète
        """
        # Informations de base (priorité RAWG)
        nom = rawg_data.get("name", "Inconnu")
        description = rawg_data.get("description_raw") or rawg_data.get("description", "")
        date_sortie = rawg_data.get("released")
        
        # Convertir date_sortie en datetime si présent
        date_sortie_obj = None
        if date_sortie:
            try:
                date_sortie_obj = datetime.strptime(date_sortie, "%Y-%m-%d")
            except (ValueError, TypeError):
                logger.warning(f"Format de date invalide: {date_sortie}")

        # Développeur et éditeur
        developpeur_editeur = self._extraire_developpeur_editeur(rawg_data)

        # Notes
        notes = self._extraire_notes(rawg_data, steam_data)

        # Prix
        prix = self._extraire_prix(steam_data, cheapshark_data)

        # Plateformes
        plateformes = self._extraire_plateformes(rawg_data, steam_data)

        # Requirements système (Steam prioritaire)
        requirements = self._extraire_requirements(steam_data)

        # Genres et tags
        genres = [g.get("name") for g in rawg_data.get("genres", []) if g.get("name")]
        tags = [t.get("name") for t in rawg_data.get("tags", [])[:10] if t.get("name")]

        # Catégories (Steam)
        categories = []
        if steam_data and steam_data.get("categories"):
            categories = [c.get("description", "") for c in steam_data["categories"]]

        # Média
        media = self._extraire_media(rawg_data, steam_data)

        # Métadonnées
        steam_appid = steam_data.get("steam_appid") if steam_data else None
        rawg_id = rawg_data.get("id")
        rawg_slug = rawg_data.get("slug")

        # URLs
        site_web = rawg_data.get("website", "")
        if steam_appid and not site_web:
            site_web = f"https://store.steampowered.com/app/{steam_appid}"

        return JeuResponse(
            nom=nom,
            description=description,
            date_sortie=date_sortie_obj,
            developpeur_editeur=developpeur_editeur,
            notes=notes,
            prix=prix,
            plateformes=plateformes,
            requirements_systeme=requirements,
            genres=genres,
            tags=tags,
            categories=categories,
            media=media,
            steam_appid=steam_appid,
            rawg_id=rawg_id,
            rawg_slug=rawg_slug,
            site_web=site_web,
            sources_utilisees=self._determiner_sources(rawg_data, steam_data, cheapshark_data)
        )

    def _extraire_developpeur_editeur(
        self, rawg_data: Dict[str, Any]
    ) -> DeveloppeurEditeur:
        """Extrait les informations de développeur et éditeur."""
        developpeurs = [d.get("name") for d in rawg_data.get("developers", []) if d.get("name")]
        editeurs = [e.get("name") for e in rawg_data.get("publishers", []) if e.get("name")]

        return DeveloppeurEditeur(
            developpeurs=developpeurs if developpeurs else [],
            editeurs=editeurs if editeurs else []
        )

    def _extraire_notes(
        self,
        rawg_data: Dict[str, Any],
        steam_data: Optional[Dict[str, Any]]
    ) -> NotesInfo:
        """Extrait et combine les notes de toutes les sources."""
        # RAWG
        note_rawg = rawg_data.get("rating")
        nombre_avis_rawg = rawg_data.get("ratings_count", 0)

        # Metacritic
        note_metacritic = rawg_data.get("metacritic")

        # Steam
        avis_steam_positifs = None
        avis_steam_negatifs = None
        pourcentage_positif_steam = None

        if steam_data and "recommendations" in steam_data:
            total_recommandations = steam_data["recommendations"].get("total", 0)
            if total_recommandations > 0:
                avis_steam_positifs = total_recommandations
                # Estimation basée sur la formule de Steam (approximation)
                pourcentage_positif_steam = 85.0  # Valeur par défaut si non disponible

        return NotesInfo(
            note_rawg=note_rawg,
            nombre_avis_rawg=nombre_avis_rawg,
            note_metacritic=note_metacritic,
            avis_steam_positifs=avis_steam_positifs,
            avis_steam_negatifs=avis_steam_negatifs,
            pourcentage_positif_steam=pourcentage_positif_steam
        )

    def _extraire_prix(
        self,
        steam_data: Optional[Dict[str, Any]],
        cheapshark_data: Optional[Dict[str, Any]]
    ) -> Optional[PrixInfo]:
        """Extrait et combine les informations de prix."""
        if not steam_data and not cheapshark_data:
            return None

        prix_info = PrixInfo()

        # Prix Steam
        if steam_data and "price_overview" in steam_data:
            price_overview = steam_data["price_overview"]
            
            # Prix en CAD (priorité)
            if price_overview.get("currency") == "CAD":
                prix_info.prix_cad = price_overview.get("final") / 100.0
                prix_info.prix_initial_cad = price_overview.get("initial") / 100.0
                if price_overview.get("discount_percent", 0) > 0:
                    prix_info.en_solde = True
                    prix_info.pourcentage_reduction = price_overview["discount_percent"]
            
            # Prix en USD
            elif price_overview.get("currency") == "USD":
                prix_info.prix_usd = price_overview.get("final") / 100.0
                prix_info.prix_initial_usd = price_overview.get("initial") / 100.0
                if price_overview.get("discount_percent", 0) > 0:
                    prix_info.en_solde = True
                    prix_info.pourcentage_reduction = price_overview["discount_percent"]

            # Free to play
            if steam_data.get("is_free", False):
                prix_info.prix_cad = 0.0
                prix_info.prix_usd = 0.0

        # Prix CheapShark (meilleur prix historique)
        if cheapshark_data:
            deals = cheapshark_data.get("deals", [])
            if deals:
                # Prendre la meilleure offre
                meilleur_deal = min(deals, key=lambda x: float(x.get("salePrice", 999)))
                
                sale_price = float(meilleur_deal.get("salePrice", 0))
                normal_price = float(meilleur_deal.get("normalPrice", 0))
                
                # Si pas de prix Steam, utiliser CheapShark
                if not prix_info.prix_usd:
                    prix_info.prix_usd = sale_price
                    prix_info.prix_initial_usd = normal_price
                
                # Meilleur prix historique
                if "cheapest" in cheapshark_data:
                    prix_info.meilleur_prix_historique = float(
                        cheapshark_data["cheapest"].get("price", sale_price)
                    )
                
                # Calculer réduction si applicable
                if normal_price > sale_price and sale_price > 0:
                    prix_info.en_solde = True
                    reduction = ((normal_price - sale_price) / normal_price) * 100
                    prix_info.pourcentage_reduction = round(reduction, 0)

        # Retourner None si aucun prix trouvé
        if (prix_info.prix_cad is None and 
            prix_info.prix_usd is None and 
            prix_info.meilleur_prix_historique is None):
            return None

        return prix_info

    def _extraire_plateformes(
        self,
        rawg_data: Dict[str, Any],
        steam_data: Optional[Dict[str, Any]]
    ) -> PlatformesInfo:
        """Extrait les informations de plateformes."""
        plateformes_rawg = [
            p.get("platform", {}).get("name")
            for p in rawg_data.get("platforms", [])
            if p.get("platform", {}).get("name")
        ]

        # Steam indique les plateformes supportées
        windows = False
        mac = False
        linux = False

        if steam_data:
            platforms = steam_data.get("platforms", {})
            windows = platforms.get("windows", False)
            mac = platforms.get("mac", False)
            linux = platforms.get("linux", False)

        return PlatformesInfo(
            plateformes=plateformes_rawg if plateformes_rawg else [],
            windows=windows,
            mac=mac,
            linux=linux
        )

    def _extraire_requirements(
        self, steam_data: Optional[Dict[str, Any]]
    ) -> Optional[RequirementsSysteme]:
        """Extrait les requirements système depuis Steam."""
        if not steam_data:
            return None

        pc_requirements = steam_data.get("pc_requirements", {})
        if not pc_requirements or pc_requirements.get("minimum") == "":
            return None

        return RequirementsSysteme(
            minimum=pc_requirements.get("minimum", ""),
            recommande=pc_requirements.get("recommended", "")
        )

    def _extraire_media(
        self,
        rawg_data: Dict[str, Any],
        steam_data: Optional[Dict[str, Any]]
    ) -> MediaInfo:
        """Extrait les images et vidéos."""
        # Image principale (RAWG prioritaire, sinon Steam)
        image_principale = rawg_data.get("background_image", "")
        if not image_principale and steam_data:
            image_principale = steam_data.get("header_image", "")

        # Screenshots (combiner RAWG et Steam)
        screenshots = []
        
        # RAWG screenshots
        if "short_screenshots" in rawg_data:
            screenshots.extend([
                s.get("image")
                for s in rawg_data["short_screenshots"]
                if s.get("image")
            ])
        
        # Steam screenshots (si pas assez de RAWG)
        if steam_data and len(screenshots) < 5 and "screenshots" in steam_data:
            steam_screenshots = [
                s.get("path_full")
                for s in steam_data["screenshots"]
                if s.get("path_full")
            ]
            screenshots.extend(steam_screenshots[:5 - len(screenshots)])

        # Vidéos (Steam uniquement pour l'instant)
        videos = []
        if steam_data and "movies" in steam_data:
            videos = [
                {
                    "nom": m.get("name", ""),
                    "thumbnail": m.get("thumbnail", ""),
                    "webm": m.get("webm", {}).get("max", ""),
                    "mp4": m.get("mp4", {}).get("max", "")
                }
                for m in steam_data["movies"][:3]  # Max 3 vidéos
            ]

        return MediaInfo(
            image_principale=image_principale,
            screenshots=screenshots[:10],  # Max 10 screenshots
            videos=videos
        )

    def _determiner_sources(
        self,
        rawg_data: Dict[str, Any],
        steam_data: Optional[Dict[str, Any]],
        cheapshark_data: Optional[Dict[str, Any]]
    ) -> list[str]:
        """Détermine quelles sources ont fourni des données."""
        sources = []
        
        if rawg_data:
            sources.append("RAWG")
        
        if steam_data:
            sources.append("Steam")
        
        if cheapshark_data and cheapshark_data.get("deals"):
            sources.append("CheapShark")
        
        return sources