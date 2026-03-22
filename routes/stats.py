"""
routes/stats.py
Endpoints pour les statistiques et la santé de l'API
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import psutil
import os
from database import get_db
from models import Game, SearchLog, CacheEntry

router = APIRouter(prefix="/stats", tags=["Statistiques"])


def get_system_stats() -> Dict[str, Any]:
    """Récupère les statistiques système"""
    try:
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        return {
            "cpu_usage_percent": round(cpu_percent, 2),
            "memory_usage_percent": round(memory.percent, 2),
            "memory_used_mb": round(memory.used / (1024 * 1024), 2),
            "memory_total_mb": round(memory.total / (1024 * 1024), 2),
            "disk_usage_percent": round(disk.percent, 2),
            "disk_used_gb": round(disk.used / (1024 * 1024 * 1024), 2),
            "disk_total_gb": round(disk.total / (1024 * 1024 * 1024), 2)
        }
    except Exception as e:
        return {
            "cpu_usage_percent": 0,
            "memory_usage_percent": 0,
            "memory_used_mb": 0,
            "memory_total_mb": 0,
            "disk_usage_percent": 0,
            "disk_used_gb": 0,
            "disk_total_gb": 0,
            "error": str(e)
        }


def get_database_stats(db: Session) -> Dict[str, Any]:
    """Récupère les statistiques de la base de données"""
    try:
        total_games = db.query(Game).count()
        total_searches = db.query(SearchLog).count()
        total_cache_entries = db.query(CacheEntry).count()
        
        # Recherches des dernières 24h
        yesterday = datetime.utcnow() - timedelta(days=1)
        searches_24h = db.query(SearchLog).filter(
            SearchLog.searched_at >= yesterday
        ).count()
        
        # Cache valide (non expiré)
        valid_cache = db.query(CacheEntry).filter(
            CacheEntry.expires_at > datetime.utcnow()
        ).count()
        
        # Taille de la base de données
        db_path = "gamelookup.db"
        db_size_mb = 0
        if os.path.exists(db_path):
            db_size_mb = round(os.path.getsize(db_path) / (1024 * 1024), 2)
        
        return {
            "total_games": total_games,
            "total_searches": total_searches,
            "total_cache_entries": total_cache_entries,
            "valid_cache_entries": valid_cache,
            "searches_last_24h": searches_24h,
            "database_size_mb": db_size_mb
        }
    except Exception as e:
        return {
            "total_games": 0,
            "total_searches": 0,
            "total_cache_entries": 0,
            "valid_cache_entries": 0,
            "searches_last_24h": 0,
            "database_size_mb": 0,
            "error": str(e)
        }


def get_top_searched_games(db: Session, limit: int = 10) -> List[Dict[str, Any]]:
    """Récupère les jeux les plus recherchés"""
    try:
        top_games = db.query(
            SearchLog.game_name,
            func.count(SearchLog.id).label('search_count')
        ).filter(
            SearchLog.game_name.isnot(None)
        ).group_by(
            SearchLog.game_name
        ).order_by(
            desc('search_count')
        ).limit(limit).all()
        
        return [
            {
                "game_name": game.game_name,
                "search_count": game.search_count
            }
            for game in top_games
        ]
    except Exception as e:
        return []


def get_recent_searches(db: Session, limit: int = 10) -> List[Dict[str, Any]]:
    """Récupère les recherches récentes"""
    try:
        recent = db.query(SearchLog).order_by(
            desc(SearchLog.searched_at)
        ).limit(limit).all()
        
        return [
            {
                "game_name": search.game_name,
                "searched_at": search.searched_at.isoformat(),
                "success": search.success
            }
            for search in recent
        ]
    except Exception as e:
        return []


def get_cache_stats(db: Session) -> Dict[str, Any]:
    """Récupère les statistiques du cache"""
    try:
        total_cache = db.query(CacheEntry).count()
        
        # Cache par type
        cache_by_type = db.query(
            CacheEntry.cache_type,
            func.count(CacheEntry.id).label('count')
        ).group_by(CacheEntry.cache_type).all()
        
        # Cache expiré vs valide
        now = datetime.utcnow()
        expired_cache = db.query(CacheEntry).filter(
            CacheEntry.expires_at <= now
        ).count()
        valid_cache = total_cache - expired_cache
        
        # Taux de hit (approximatif basé sur les recherches et le cache)
        total_searches = db.query(SearchLog).count()
        cache_hit_rate = 0
        if total_searches > 0:
            cache_hit_rate = round((valid_cache / total_searches) * 100, 2)
        
        return {
            "total_cache_entries": total_cache,
            "valid_cache_entries": valid_cache,
            "expired_cache_entries": expired_cache,
            "cache_hit_rate_percent": cache_hit_rate,
            "cache_by_type": [
                {
                    "type": item.cache_type,
                    "count": item.count
                }
                for item in cache_by_type
            ]
        }
    except Exception as e:
        return {
            "total_cache_entries": 0,
            "valid_cache_entries": 0,
            "expired_cache_entries": 0,
            "cache_hit_rate_percent": 0,
            "cache_by_type": [],
            "error": str(e)
        }


def get_api_sources_status() -> Dict[str, Any]:
    """Vérifie le statut des sources d'API externes"""
    return {
        "rawg_api": {
            "status": "configured" if os.getenv("RAWG_API_KEY") else "using_demo_key",
            "url": "https://api.rawg.io/api"
        },
        "cheapshark_api": {
            "status": "available",
            "url": "https://www.cheapshark.com/api/1.0"
        },
        "steam_api": {
            "status": "available",
            "url": "https://store.steampowered.com/api"
        }
    }


@router.get(
    "",
    summary="Statistiques globales",
    description="Retourne les statistiques complètes de l'API : système, base de données, cache, recherches",
    response_description="Objet contenant toutes les statistiques"
)
async def get_statistics(
    top_limit: Optional[int] = 10,
    recent_limit: Optional[int] = 10,
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Endpoint principal pour récupérer toutes les statistiques de l'API
    
    Args:
        top_limit: Nombre de jeux les plus recherchés à retourner (défaut: 10)
        recent_limit: Nombre de recherches récentes à retourner (défaut: 10)
        db: Session de base de données
    
    Returns:
        Dict contenant toutes les statistiques
    """
    try:
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "system": get_system_stats(),
            "database": get_database_stats(db),
            "cache": get_cache_stats(db),
            "top_searched_games": get_top_searched_games(db, top_limit),
            "recent_searches": get_recent_searches(db, recent_limit),
            "api_sources": get_api_sources_status()
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la récupération des statistiques: {str(e)}"
        )


@router.get(
    "/sante",
    summary="Santé de l'API",
    description="Endpoint de health check pour vérifier que l'API fonctionne correctement",
    response_description="Statut de santé de l'API"
)
async def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Health check endpoint pour les outils de monitoring
    
    Args:
        db: Session de base de données
    
    Returns:
        Dict contenant le statut de santé et des métriques de base
    """
    try:
        # Test de connexion à la base de données
        db.execute("SELECT 1")
        db_status = "healthy"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"
    
    # Vérification du système
    try:
        memory = psutil.virtual_memory()
        memory_status = "healthy" if memory.percent < 90 else "warning"
        cpu_percent = psutil.cpu_percent(interval=1)
        cpu_status = "healthy" if cpu_percent < 90 else "warning"
    except Exception:
        memory_status = "unknown"
        cpu_status = "unknown"
    
    # Statut global
    overall_status = "healthy"
    if db_status != "healthy" or memory_status == "warning" or cpu_status == "warning":
        overall_status = "degraded"
    if db_status != "healthy":
        overall_status = "unhealthy"
    
    return {
        "status": overall_status,
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "components": {
            "database": db_status,
            "memory": memory_status,
            "cpu": cpu_status
        },
        "uptime_seconds": int(
            (datetime.utcnow() - datetime.fromtimestamp(psutil.boot_time())).total_seconds()
        )
    }


@router.get(
    "/cache/cleanup",
    summary="Nettoyer le cache expiré",
    description="Supprime toutes les entrées de cache expirées de la base de données",
    response_description="Nombre d'entrées supprimées"
)
async def cleanup_expired_cache(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Nettoie le cache expiré de la base de données
    
    Args:
        db: Session de base de données
    
    Returns:
        Dict contenant le nombre d'entrées supprimées
    """
    try:
        now = datetime.utcnow()
        expired_entries = db.query(CacheEntry).filter(
            CacheEntry.expires_at <= now
        )
        
        count = expired_entries.count()
        expired_entries.delete(synchronize_session=False)
        db.commit()
        
        return {
            "status": "success",
            "deleted_entries": count,
            "timestamp": now.isoformat()
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors du nettoyage du cache: {str(e)}"
        )


@router.get(
    "/recherches/tendances",
    summary="Tendances de recherche",
    description="Analyse les tendances de recherche sur différentes périodes",
    response_description="Statistiques de tendances"
)
async def search_trends(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Analyse les tendances de recherche
    
    Args:
        db: Session de base de données
    
    Returns:
        Dict contenant les tendances de recherche
    """
    try:
        now = datetime.utcnow()
        
        # Dernières 24h
        searches_24h = db.query(SearchLog).filter(
            SearchLog.searched_at >= now - timedelta(days=1)
        ).count()
        
        # Derniers 7 jours
        searches_7d = db.query(SearchLog).filter(
            SearchLog.searched_at >= now - timedelta(days=7)
        ).count()
        
        # Dernier mois
        searches_30d = db.query(SearchLog).filter(
            SearchLog.searched_at >= now - timedelta(days=30)
        ).count()
        
        # Taux de succès
        total_searches = db.query(SearchLog).count()
        successful_searches = db.query(SearchLog).filter(
            SearchLog.success == True
        ).count()
        
        success_rate = 0
        if total_searches > 0:
            success_rate = round((successful_searches / total_searches) * 100, 2)
        
        # Recherches par heure de la journée (dernières 24h)
        searches_by_hour = db.query(
            func.strftime('%H', SearchLog.searched_at).label('hour'),
            func.count(SearchLog.id).label('count')
        ).filter(
            SearchLog.searched_at >= now - timedelta(days=1)
        ).group_by('hour').all()
        
        return {
            "timestamp": now.isoformat(),
            "searches": {
                "last_24h": searches_24h,
                "last_7d": searches_7d,
                "last_30d": searches_30d,
                "total": total_searches
            },
            "success_rate_percent": success_rate,
            "hourly_distribution": [
                {
                    "hour": int(item.hour),
                    "count": item.count
                }
                for item in searches_by_hour
            ]
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de l'analyse des tendances: {str(e)}"
        )