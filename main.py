"""
main.py - Point d'entrée principal de l'application GameLookup API
Application FastAPI complète avec CORS, rate limiting, logging et gestion du cycle de vie
"""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
import logging
import time
import sys
from contextlib import asynccontextmanager

# Import des modules internes
from config import settings
from database.database import engine, Base, init_database, close_database
from api.routes import games, search, prices, health

# Configuration du logging
logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('gamelookup.log')
    ]
)
logger = logging.getLogger(__name__)


# Configuration du rate limiter
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["100/minute", "1000/hour"],
    storage_uri=f"sqlite:///{settings.CACHE_DB_PATH}",
    strategy="fixed-window"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestion du cycle de vie de l'application (startup et shutdown)
    """
    # Startup
    logger.info("=" * 80)
    logger.info("🚀 Démarrage de GameLookup API")
    logger.info("=" * 80)
    
    try:
        # Initialisation de la base de données
        logger.info("📊 Initialisation de la base de données SQLite...")
        await init_database()
        logger.info("✅ Base de données initialisée avec succès")
        
        # Vérification des clés API
        logger.info("🔑 Vérification des clés API...")
        if settings.RAWG_API_KEY and settings.RAWG_API_KEY != "demo_key_for_testing":
            logger.info("✅ RAWG API Key configurée")
        else:
            logger.warning("⚠️  Utilisation de la clé de démo RAWG (limitations possibles)")
        
        logger.info("✅ CheapShark API configurée (pas de clé requise)")
        logger.info("✅ Steam Store API configurée (pas de clé requise)")
        
        # Affichage de la configuration
        logger.info(f"🌐 Application mode: {'DEBUG' if settings.DEBUG else 'PRODUCTION'}")
        logger.info(f"📦 Cache TTL: {settings.CACHE_TTL_HOURS} heure(s)")
        logger.info(f"🗄️  Base de données: {settings.DATABASE_URL}")
        logger.info(f"🔄 Rate limiting: {limiter.default_limits}")
        
        logger.info("=" * 80)
        logger.info("✨ GameLookup API démarrée avec succès!")
        logger.info(f"📖 Documentation: http://localhost:8000/docs")
        logger.info(f"🔍 Health check: http://localhost:8000/api/health")
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ Erreur lors du démarrage: {str(e)}", exc_info=True)
        raise
    
    yield
    
    # Shutdown
    logger.info("=" * 80)
    logger.info("🛑 Arrêt de GameLookup API...")
    logger.info("=" * 80)
    
    try:
        # Fermeture de la base de données
        logger.info("📊 Fermeture de la base de données...")
        await close_database()
        logger.info("✅ Base de données fermée proprement")
        
        logger.info("=" * 80)
        logger.info("👋 GameLookup API arrêtée avec succès")
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ Erreur lors de l'arrêt: {str(e)}", exc_info=True)


# Création de l'application FastAPI
app = FastAPI(
    title=settings.APP_NAME,
    description="""
    🎮 **GameLookup API** - L'API complète pour obtenir toutes les informations sur vos jeux vidéo préférés
    
    ## Fonctionnalités
    
    * 🔍 **Recherche intelligente** - Trouvez des jeux par nom avec des résultats pertinents
    * 📊 **Informations détaillées** - Notes, genres, plateformes, développeurs, éditeurs
    * 💰 **Prix en temps réel** - Comparaison des prix sur Steam, Epic, GOG et plus
    * 🖼️ **Médias** - Screenshots, trailers et images de couverture
    * ⚡ **Cache intelligent** - Réponses ultra-rapides avec un cache de 1 heure
    * 🚀 **Rate limiting** - 100 requêtes/minute, 1000 requêtes/heure
    
    ## Sources de données
    
    * 🎯 RAWG API - Métadonnées complètes des jeux
    * 💵 CheapShark API - Comparaison de prix multi-plateformes
    * 🎮 Steam Store API - Données Steam officielles
    
    ## Exemples d'utilisation
    
    ```bash
    # Rechercher un jeu
    curl "http://localhost:8000/api/search?query=witcher"
    
    # Obtenir les détails complets
    curl "http://localhost:8000/api/games/The%20Witcher%203"
    
    # Comparer les prix
    curl "http://localhost:8000/api/prices/Cyberpunk%202077"
    ```
    
    ## Rate Limiting
    
    * **Par minute**: 100 requêtes
    * **Par heure**: 1000 requêtes
    * **Stratégie**: Fixed window
    
    L'API retourne des headers de rate limit dans chaque réponse.
    """,
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
    contact={
        "name": "GameLookup API",
        "url": "https://github.com/yourusername/gamelookup-api",
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    }
)

# Ajout du rate limiter à l'application
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)


# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"]
)


# Middleware de logging des requêtes
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Middleware pour logger toutes les requêtes HTTP avec métriques de performance
    """
    start_time = time.time()
    
    # Log de la requête entrante
    logger.info(
        f"📥 {request.method} {request.url.path} - "
        f"Client: {request.client.host if request.client else 'unknown'}"
    )
    
    # Traitement de la requête
    try:
        response = await call_next(request)
        
        # Calcul du temps de traitement
        process_time = time.time() - start_time
        
        # Ajout du header de temps de traitement
        response.headers["X-Process-Time"] = str(process_time)
        
        # Log de la réponse
        logger.info(
            f"📤 {request.method} {request.url.path} - "
            f"Status: {response.status_code} - "
            f"Time: {process_time:.3f}s"
        )
        
        return response
        
    except Exception as e:
        process_time = time.time() - start_time
        logger.error(
            f"❌ {request.method} {request.url.path} - "
            f"Error: {str(e)} - "
            f"Time: {process_time:.3f}s",
            exc_info=True
        )
        
        # Retour d'une erreur 500 générique
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "Internal Server Error",
                "message": "Une erreur inattendue s'est produite",
                "path": str(request.url.path),
                "timestamp": time.time()
            }
        )


# Middleware de sécurité - Trusted Host
if not settings.DEBUG:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["*"]  # À restreindre en production avec vos domaines
    )


# Montage des routes
app.include_router(
    health.router,
    prefix="/api",
    tags=["Health Check"]
)

app.include_router(
    search.router,
    prefix="/api",
    tags=["Search"]
)

app.include_router(
    games.router,
    prefix="/api",
    tags=["Games"]
)

app.include_router(
    prices.router,
    prefix="/api",
    tags=["Prices"]
)


# Route racine
@app.get("/", tags=["Root"])
@limiter.limit("30/minute")
async def root(request: Request):
    """
    🏠 Page d'accueil de l'API avec informations générales
    """
    return {
        "message": "🎮 Bienvenue sur GameLookup API",
        "version": settings.VERSION,
        "description": "API REST pour obtenir toutes les informations sur vos jeux vidéo",
        "documentation": {
            "swagger": "/docs",
            "redoc": "/redoc",
            "openapi": "/openapi.json"
        },
        "endpoints": {
            "health": "/api/health",
            "search": "/api/search?query={game_name}",
            "game_details": "/api/games/{game_name}",
            "prices": "/api/prices/{game_name}"
        },
        "rate_limits": {
            "per_minute": 100,
            "per_hour": 1000
        },
        "sources": [
            "RAWG API",
            "CheapShark API",
            "Steam Store API"
        ],
        "status": "operational",
        "cache_ttl_hours": settings.CACHE_TTL_HOURS
    }


# Handler global pour les erreurs 404
@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    """
    Handler personnalisé pour les erreurs 404
    """
    logger.warning(f"🔍 404 Not Found: {request.url.path}")
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={
            "error": "Not Found",
            "message": f"L'endpoint '{request.url.path}' n'existe pas",
            "suggestion": "Consultez /docs pour voir tous les endpoints disponibles",
            "timestamp": time.time()
        }
    )


# Handler global pour les erreurs 500
@app.exception_handler(500)
async def internal_error_handler(request: Request, exc):
    """
    Handler personnalisé pour les erreurs 500
    """
    logger.error(f"💥 500 Internal Server Error: {request.url.path}", exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal Server Error",
            "message": "Une erreur interne s'est produite",
            "path": str(request.url.path),
            "timestamp": time.time()
        }
    )


if __name__ == "__main__":
    import uvicorn
    
    logger.info("🚀 Démarrage du serveur de développement...")
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info" if not settings.DEBUG else "debug"
    )