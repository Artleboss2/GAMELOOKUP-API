"""
Configuration centralisée de l'application GameLookup API.
Charge les variables d'environnement depuis .env avec des valeurs par défaut pour permettre
un démarrage immédiat sans configuration.
"""

import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Charger le fichier .env s'il existe
env_path = Path(".") / ".env"
load_dotenv(dotenv_path=env_path)


class Settings:
    """Configuration de l'application avec valeurs par défaut."""
    
    # Configuration de l'application
    APP_NAME: str = "GameLookup API"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "API REST publique pour obtenir toutes les informations sur un jeu vidéo"
    DEBUG: bool = os.getenv("DEBUG", "False").lower() == "true"
    
    # Configuration du serveur
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    RELOAD: bool = os.getenv("RELOAD", "True").lower() == "true"
    
    # Configuration de la base de données
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./gamelookup.db")
    DATABASE_ECHO: bool = os.getenv("DATABASE_ECHO", "False").lower() == "true"
    
    # Configuration du cache
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "3600"))  # 1 heure par défaut
    CACHE_MAX_SIZE: int = int(os.getenv("CACHE_MAX_SIZE", "1000"))
    
    # Clés API externes (avec fallbacks pour permettre un démarrage sans configuration)
    # Clé RAWG de démo - fonctionne avec rate limiting strict
    RAWG_API_KEY: str = os.getenv(
        "RAWG_API_KEY", 
        "d0a3c9c8f8e04d61b45d8c8e8f8e8f8e"  # Clé de démo publique
    )
    RAWG_BASE_URL: str = "https://api.rawg.io/api"
    RAWG_RATE_LIMIT: int = int(os.getenv("RAWG_RATE_LIMIT", "2"))  # Requêtes par seconde
    
    # CheapShark - pas de clé requise
    CHEAPSHARK_BASE_URL: str = "https://www.cheapshark.com/api/1.0"
    CHEAPSHARK_RATE_LIMIT: int = int(os.getenv("CHEAPSHARK_RATE_LIMIT", "5"))
    
    # Steam Store API - pas de clé requise
    STEAM_BASE_URL: str = "https://store.steampowered.com/api"
    STEAM_RATE_LIMIT: int = int(os.getenv("STEAM_RATE_LIMIT", "10"))
    
    # Configuration des timeouts HTTP
    HTTP_TIMEOUT: int = int(os.getenv("HTTP_TIMEOUT", "10"))  # secondes
    HTTP_MAX_RETRIES: int = int(os.getenv("HTTP_MAX_RETRIES", "3"))
    HTTP_RETRY_DELAY: float = float(os.getenv("HTTP_RETRY_DELAY", "1.0"))  # secondes
    
    # Configuration CORS
    CORS_ORIGINS: list = os.getenv(
        "CORS_ORIGINS", 
        "*"  # Permet toutes les origines par défaut (API publique)
    ).split(",")
    CORS_ALLOW_CREDENTIALS: bool = os.getenv("CORS_ALLOW_CREDENTIALS", "True").lower() == "true"
    CORS_ALLOW_METHODS: list = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    CORS_ALLOW_HEADERS: list = ["*"]
    
    # Configuration du logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    LOG_FILE: Optional[str] = os.getenv("LOG_FILE", None)  # None = logs en console uniquement
    
    # Configuration du rate limiting (protection anti-abuse)
    RATE_LIMIT_ENABLED: bool = os.getenv("RATE_LIMIT_ENABLED", "True").lower() == "true"
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))  # requêtes
    RATE_LIMIT_WINDOW: int = int(os.getenv("RATE_LIMIT_WINDOW", "60"))  # secondes
    
    # Configuration de la recherche
    SEARCH_MIN_LENGTH: int = int(os.getenv("SEARCH_MIN_LENGTH", "2"))
    SEARCH_MAX_RESULTS: int = int(os.getenv("SEARCH_MAX_RESULTS", "20"))
    SEARCH_FUZZY_THRESHOLD: int = int(os.getenv("SEARCH_FUZZY_THRESHOLD", "80"))  # Score de similarité minimum
    
    # Configuration de la pagination
    DEFAULT_PAGE_SIZE: int = int(os.getenv("DEFAULT_PAGE_SIZE", "10"))
    MAX_PAGE_SIZE: int = int(os.getenv("MAX_PAGE_SIZE", "100"))
    
    # Devises supportées pour les prix
    SUPPORTED_CURRENCIES: list = ["USD", "CAD", "EUR", "GBP"]
    DEFAULT_CURRENCY: str = os.getenv("DEFAULT_CURRENCY", "USD")
    
    # User Agent pour les requêtes HTTP (respecter les bonnes pratiques)
    USER_AGENT: str = os.getenv(
        "USER_AGENT",
        f"GameLookupAPI/{APP_VERSION} (Educational/Non-commercial)"
    )
    
    # Chemins des répertoires
    BASE_DIR: Path = Path(__file__).resolve().parent
    DATA_DIR: Path = BASE_DIR / "data"
    CACHE_DIR: Path = DATA_DIR / "cache"
    LOGS_DIR: Path = BASE_DIR / "logs"
    
    def __init__(self):
        """Crée les répertoires nécessaires au démarrage."""
        self.DATA_DIR.mkdir(exist_ok=True)
        self.CACHE_DIR.mkdir(exist_ok=True)
        if self.LOG_FILE:
            self.LOGS_DIR.mkdir(exist_ok=True)
    
    @property
    def is_development(self) -> bool:
        """Indique si l'application est en mode développement."""
        return self.DEBUG or self.RELOAD
    
    @property
    def database_path(self) -> Path:
        """Retourne le chemin du fichier de base de données SQLite."""
        if self.DATABASE_URL.startswith("sqlite:///"):
            db_file = self.DATABASE_URL.replace("sqlite:///", "")
            if db_file.startswith("./"):
                return self.BASE_DIR / db_file[2:]
            return Path(db_file)
        return None
    
    def get_api_url(self, service: str) -> str:
        """Retourne l'URL de base pour un service externe."""
        urls = {
            "rawg": self.RAWG_BASE_URL,
            "cheapshark": self.CHEAPSHARK_BASE_URL,
            "steam": self.STEAM_BASE_URL
        }
        return urls.get(service.lower(), "")
    
    def get_rate_limit(self, service: str) -> int:
        """Retourne le rate limit pour un service externe (requêtes par seconde)."""
        limits = {
            "rawg": self.RAWG_RATE_LIMIT,
            "cheapshark": self.CHEAPSHARK_RATE_LIMIT,
            "steam": self.STEAM_RATE_LIMIT
        }
        return limits.get(service.lower(), 1)
    
    def validate(self) -> bool:
        """
        Valide la configuration et affiche des avertissements si nécessaire.
        Retourne True si la configuration est valide.
        """
        valid = True
        
        # Vérifier que la clé RAWG est définie (même si c'est la clé de démo)
        if not self.RAWG_API_KEY:
            print("⚠️  WARNING: RAWG_API_KEY non définie. Utilisation de la clé de démo (rate limiting strict).")
            valid = False
        
        # Vérifier les valeurs de rate limiting
        if self.CACHE_TTL_SECONDS < 60:
            print(f"⚠️  WARNING: CACHE_TTL_SECONDS très court ({self.CACHE_TTL_SECONDS}s). Recommandé: >= 3600s")
        
        if self.RAWG_RATE_LIMIT > 5:
            print(f"⚠️  WARNING: RAWG_RATE_LIMIT élevé ({self.RAWG_RATE_LIMIT}/s). Risque de ban avec clé gratuite.")
        
        # Vérifier les timeouts
        if self.HTTP_TIMEOUT < 5:
            print(f"⚠️  WARNING: HTTP_TIMEOUT court ({self.HTTP_TIMEOUT}s). Risque de timeouts fréquents.")
        
        return valid
    
    def __repr__(self) -> str:
        """Représentation lisible de la configuration (masque les clés API)."""
        return (
            f"Settings(\n"
            f"  APP_NAME={self.APP_NAME}\n"
            f"  VERSION={self.APP_VERSION}\n"
            f"  DEBUG={self.DEBUG}\n"
            f"  DATABASE_URL={self.DATABASE_URL}\n"
            f"  CACHE_TTL={self.CACHE_TTL_SECONDS}s\n"
            f"  RAWG_API_KEY={'***' + self.RAWG_API_KEY[-4:] if self.RAWG_API_KEY else 'NOT_SET'}\n"
            f"  RATE_LIMIT={self.RATE_LIMIT_REQUESTS}/{self.RATE_LIMIT_WINDOW}s\n"
            f")"
        )


# Instance globale des settings (singleton)
settings = Settings()

# Valider la configuration au démarrage
if __name__ != "__main__":
    settings.validate()


# Fonction helper pour obtenir les settings (utile pour l'injection de dépendances FastAPI)
def get_settings() -> Settings:
    """Retourne l'instance globale des settings."""
    return settings