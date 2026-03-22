 # Configuration requise
    config_requise: Optional[ConfigRequise] = Field(None, description="Configuration système requise")
    
    # Métadonnées
    esrb_rating: Optional[str] = Field(None, description="Classification ESRB")
    categories: List[str] = Field(default_factory=list, description="Catégories Steam")
    multijoueur: Optional[bool] = Field(None, description="Support multijoueur")
    coop: Optional[bool] = Field(None, description="Support coopératif")
    
    # Source des données
    sources: Dict[str, bool] = Field(
        default_factory=lambda: {"rawg": False, "steam": False, "cheapshark": False},
        description="Sources de données utilisées"
    )

    @validator('genres', 'tags', 'plateformes', 'categories', pre=True)
    def nettoyer_listes(cls, v):
        """Nettoie et déduplique les listes."""
        if not v:
            return []
        if isinstance(v, str):
            return [v]
        # Dédupliquer tout en préservant l'ordre
        seen = set()
        return [x for x in v if not (x in seen or seen.add(x))]

    @validator('description', 'description_courte', pre=True)
    def nettoyer_description(cls, v):
        """Nettoie les descriptions HTML si nécessaire."""
        if v and isinstance(v, str):
            # Supprimer les balises HTML basiques
            import re
            v = re.sub(r'<[^>]+>', '', v)
            # Nettoyer les espaces multiples
            v = re.sub(r'\s+', ' ', v).strip()
            return v if v else None
        return v

    class Config:
        json_schema_extra = {
            "example": {
                "id_rawg": 3498,
                "steam_appid": 1174180,
                "slug": "red-dead-redemption-2",
                "nom": "Red Dead Redemption 2",
                "description": "America, 1899. The end of the Wild West era has begun...",
                "description_courte": "An epic tale of life in America's unforgiving heartland.",
                "date_sortie": "2019-11-05",
                "derniere_maj": "2025-01-15T10:30:00Z",
                "genres": ["Action", "Adventure", "Shooter"],
                "tags": ["Open World", "Western", "Story Rich", "Singleplayer"],
                "plateformes": ["PC", "PlayStation 4", "Xbox One"],
                "developpeur": "Rockstar Games",
                "editeur": "Rockstar Games",
                "site_web": "https://www.rockstargames.com/reddeadredemption2/",
                "notes": {
                    "metacritic": 93,
                    "rawg": 4.5,
                    "steam": 92,
                    "nombre_avis_steam": 125000,
                    "nombre_avis_rawg": 8500,
                    "note_moyenne": 92.5
                },
                "prix": {
                    "magasins": [
                        {
                            "magasin": "Steam",
                            "prix_actuel": 39.99,
                            "prix_normal": 79.99,
                            "en_solde": True,
                            "pourcentage_reduction": 50,
                            "url": "https://store.steampowered.com/app/1174180",
                            "devise": "CAD"
                        }
                    ],
                    "meilleur_prix_actuel": 39.99,
                    "meilleur_prix_historique": 29.99,
                    "magasin_meilleur_prix": "Steam",
                    "economie_max": 50.00,
                    "derniere_maj": "2025-01-15T10:30:00Z"
                },
                "media": {
                    "image_principale": "https://media.rawg.io/media/games/cover.jpg",
                    "screenshots": [
                        "https://media.rawg.io/media/screenshots/1.jpg"
                    ],
                    "videos": ["https://www.youtube.com/watch?v=trailer"],
                    "background_image": "https://media.rawg.io/media/games/bg.jpg"
                },
                "config_requise": {
                    "minimale": {
                        "os": "Windows 10 64-bit",
                        "processeur": "Intel Core i5-8400",
                        "memoire": "8 GB RAM",
                        "graphique": "NVIDIA GTX 1060 6GB",
                        "stockage": "150 GB"
                    }
                },
                "esrb_rating": "Mature 17+",
                "categories": ["Single-player", "Steam Achievements", "Full controller support"],
                "multijoueur": True,
                "coop": False,
                "sources": {
                    "rawg": True,
                    "steam": True,
                    "cheapshark": True
                }
            }
        }


class ResultatRecherche(BaseModel):
    """
    Résultat de recherche simplifié pour lister plusieurs jeux.
    """
    id_rawg: Optional[int] = Field(None, description="ID RAWG du jeu")
    steam_appid: Optional[int] = Field(None, description="AppID Steam si disponible")
    nom: str = Field(..., description="Nom du jeu")
    date_sortie: Optional[str] = Field(None, description="Date de sortie")
    image_principale: Optional[HttpUrl] = Field(None, description="URL de l'image")
    note_moyenne: Optional[float] = Field(None, description="Note moyenne", ge=0, le=100)
    plateformes: List[str] = Field(default_factory=list, description="Plateformes principales")
    genres: List[str] = Field(default_factory=list, description="Genres principaux")
    meilleur_prix: Optional[float] = Field(None, description="Meilleur prix actuel si disponible")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id_rawg": 3498,
                "steam_appid": 1174180,
                "nom": "Red Dead Redemption 2",
                "date_sortie": "2019-11-05",
                "image_principale": "https://media.rawg.io/media/games/cover.jpg",
                "note_moyenne": 92.5,
                "plateformes": ["PC", "PlayStation 4", "Xbox One"],
                "genres": ["Action", "Adventure"],
                "meilleur_prix": 39.99
            }
        }


class ListeResultatsRecherche(BaseModel):
    """
    Liste paginée de résultats de recherche.
    """
    resultats: List[ResultatRecherche] = Field(..., description="Liste des jeux trouvés")
    total: int = Field(..., description="Nombre total de résultats", ge=0)
    page: int = Field(default=1, description="Page actuelle", ge=1)
    par_page: int = Field(default=10, description="Résultats par page", ge=1, le=100)
    
    @validator('par_page')
    def limiter_par_page(cls, v):
        """Limite le nombre de résultats par page."""
        return min(v, 100)
    
    class Config:
        json_schema_extra = {
            "example": {
                "resultats": [
                    {
                        "id_rawg": 3498,
                        "steam_appid": 1174180,
                        "nom": "Red Dead Redemption 2",
                        "date_sortie": "2019-11-05",
                        "image_principale": "https://media.rawg.io/media/games/cover.jpg",
                        "note_moyenne": 92.5,
                        "plateformes": ["PC", "PlayStation 4"],
                        "genres": ["Action", "Adventure"],
                        "meilleur_prix": 39.99
                    }
                ],
                "total": 1,
                "page": 1,
                "par_page": 10
            }
        }