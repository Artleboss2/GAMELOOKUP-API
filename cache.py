"""
Module de gestion du cache avec SQLite et TTL
Fournit un système de cache persistant avec expiration automatique des entrées
"""

import sqlite3
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional
import logging
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class CacheManager:
    """
    Gestionnaire de cache basé sur SQLite avec support TTL (Time To Live)
    Stocke les données en JSON avec expiration automatique
    """

    def __init__(self, db_path: str = "cache.db", default_ttl: int = 3600):
        """
        Initialise le gestionnaire de cache
        
        Args:
            db_path: Chemin vers le fichier SQLite de cache
            default_ttl: Durée de vie par défaut en secondes (1 heure par défaut)
        """
        self.db_path = Path(db_path)
        self.default_ttl = default_ttl
        self._init_db()
        logger.info(f"CacheManager initialisé: {self.db_path}, TTL par défaut: {self.default_ttl}s")

    def _init_db(self) -> None:
        """Initialise la base de données du cache avec la table nécessaire"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    access_count INTEGER DEFAULT 0,
                    last_accessed_at REAL
                )
            """)
            
            # Index pour améliorer les performances de cleanup
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_expires_at 
                ON cache(expires_at)
            """)
            
            conn.commit()
            logger.debug("Base de données cache initialisée")

    @contextmanager
    def _get_connection(self):
        """
        Context manager pour gérer les connexions SQLite
        Assure la fermeture automatique de la connexion
        """
        conn = sqlite3.connect(str(self.db_path))
        try:
            yield conn
        finally:
            conn.close()

    def get(self, key: str) -> Optional[Any]:
        """
        Récupère une valeur du cache
        
        Args:
            key: Clé de l'entrée de cache
            
        Returns:
            La valeur désérialisée ou None si la clé n'existe pas ou est expirée
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            current_time = time.time()
            
            cursor.execute("""
                SELECT value, expires_at, access_count 
                FROM cache 
                WHERE key = ?
            """, (key,))
            
            result = cursor.fetchone()
            
            if result is None:
                logger.debug(f"Cache MISS: {key}")
                return None
            
            value_json, expires_at, access_count = result
            
            # Vérifier si l'entrée est expirée
            if expires_at < current_time:
                logger.debug(f"Cache EXPIRED: {key}")
                self.invalidate(key)
                return None
            
            # Mettre à jour les statistiques d'accès
            cursor.execute("""
                UPDATE cache 
                SET access_count = ?, last_accessed_at = ?
                WHERE key = ?
            """, (access_count + 1, current_time, key))
            
            conn.commit()
            
            try:
                value = json.loads(value_json)
                logger.debug(f"Cache HIT: {key} (accès: {access_count + 1})")
                return value
            except json.JSONDecodeError as e:
                logger.error(f"Erreur de désérialisation pour {key}: {e}")
                self.invalidate(key)
                return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        Stocke une valeur dans le cache avec TTL
        
        Args:
            key: Clé de l'entrée de cache
            value: Valeur à stocker (doit être sérialisable en JSON)
            ttl: Durée de vie en secondes (utilise default_ttl si None)
            
        Returns:
            True si le stockage a réussi, False sinon
        """
        if ttl is None:
            ttl = self.default_ttl
        
        current_time = time.time()
        expires_at = current_time + ttl
        
        try:
            value_json = json.dumps(value)
        except (TypeError, ValueError) as e:
            logger.error(f"Erreur de sérialisation pour {key}: {e}")
            return False
        
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT OR REPLACE INTO cache 
                    (key, value, created_at, expires_at, access_count, last_accessed_at)
                    VALUES (?, ?, ?, ?, 0, ?)
                """, (key, value_json, current_time, expires_at, current_time))
                
                conn.commit()
                
                expires_in = timedelta(seconds=ttl)
                logger.debug(f"Cache SET: {key} (expire dans {expires_in})")
                return True
                
        except sqlite3.Error as e:
            logger.error(f"Erreur SQLite lors du stockage de {key}: {e}")
            return False

    def invalidate(self, key: str) -> bool:
        """
        Supprime une entrée du cache
        
        Args:
            key: Clé de l'entrée à supprimer
            
        Returns:
            True si l'entrée a été supprimée, False sinon
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM cache WHERE key = ?", (key,))
                conn.commit()
                
                if cursor.rowcount > 0:
                    logger.debug(f"Cache INVALIDATE: {key}")
                    return True
                else:
                    logger.debug(f"Cache INVALIDATE: {key} (n'existait pas)")
                    return False
                    
        except sqlite3.Error as e:
            logger.error(f"Erreur SQLite lors de l'invalidation de {key}: {e}")
            return False

    def cleanup(self) -> int:
        """
        Supprime toutes les entrées expirées du cache
        Devrait être appelé périodiquement pour libérer de l'espace
        
        Returns:
            Nombre d'entrées supprimées
        """
        current_time = time.time()
        
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Compter les entrées expirées avant suppression
                cursor.execute("""
                    SELECT COUNT(*) FROM cache 
                    WHERE expires_at < ?
                """, (current_time,))
                
                count = cursor.fetchone()[0]
                
                if count > 0:
                    # Supprimer les entrées expirées
                    cursor.execute("""
                        DELETE FROM cache 
                        WHERE expires_at < ?
                    """, (current_time,))
                    
                    conn.commit()
                    logger.info(f"Cache CLEANUP: {count} entrées expirées supprimées")
                else:
                    logger.debug("Cache CLEANUP: aucune entrée expirée")
                
                return count
                
        except sqlite3.Error as e:
            logger.error(f"Erreur SQLite lors du cleanup: {e}")
            return 0

    def get_stats(self) -> dict:
        """
        Récupère des statistiques sur le cache
        
        Returns:
            Dictionnaire avec les statistiques du cache
        """
        current_time = time.time()
        
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Nombre total d'entrées
                cursor.execute("SELECT COUNT(*) FROM cache")
                total_entries = cursor.fetchone()[0]
                
                # Nombre d'entrées valides
                cursor.execute("""
                    SELECT COUNT(*) FROM cache 
                    WHERE expires_at >= ?
                """, (current_time,))
                valid_entries = cursor.fetchone()[0]
                
                # Nombre d'entrées expirées
                expired_entries = total_entries - valid_entries
                
                # Taille de la base de données
                db_size = self.db_path.stat().st_size if self.db_path.exists() else 0
                
                # Entrée la plus accédée
                cursor.execute("""
                    SELECT key, access_count 
                    FROM cache 
                    WHERE expires_at >= ?
                    ORDER BY access_count DESC 
                    LIMIT 1
                """, (current_time,))
                
                most_accessed = cursor.fetchone()
                
                stats = {
                    "total_entries": total_entries,
                    "valid_entries": valid_entries,
                    "expired_entries": expired_entries,
                    "db_size_bytes": db_size,
                    "db_size_mb": round(db_size / (1024 * 1024), 2),
                    "default_ttl_seconds": self.default_ttl,
                    "most_accessed": {
                        "key": most_accessed[0] if most_accessed else None,
                        "count": most_accessed[1] if most_accessed else 0
                    }
                }
                
                logger.debug(f"Stats cache: {stats}")
                return stats
                
        except sqlite3.Error as e:
            logger.error(f"Erreur SQLite lors de la récupération des stats: {e}")
            return {}

    def clear_all(self) -> int:
        """
        Supprime toutes les entrées du cache (valides et expirées)
        ATTENTION: Cette opération est irréversible
        
        Returns:
            Nombre d'entrées supprimées
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                cursor.execute("SELECT COUNT(*) FROM cache")
                count = cursor.fetchone()[0]
                
                cursor.execute("DELETE FROM cache")
                conn.commit()
                
                # Optimiser la base de données après suppression massive
                cursor.execute("VACUUM")
                
                logger.warning(f"Cache CLEAR ALL: {count} entrées supprimées")
                return count
                
        except sqlite3.Error as e:
            logger.error(f"Erreur SQLite lors du clear all: {e}")
            return 0

    def exists(self, key: str) -> bool:
        """
        Vérifie si une clé existe et est valide dans le cache
        
        Args:
            key: Clé à vérifier
            
        Returns:
            True si la clé existe et n'est pas expirée, False sinon
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            current_time = time.time()
            
            cursor.execute("""
                SELECT expires_at 
                FROM cache 
                WHERE key = ?
            """, (key,))
            
            result = cursor.fetchone()
            
            if result is None:
                return False
            
            expires_at = result[0]
            return expires_at >= current_time

    def get_remaining_ttl(self, key: str) -> Optional[int]:
        """
        Récupère le temps restant avant expiration d'une clé
        
        Args:
            key: Clé à vérifier
            
        Returns:
            Nombre de secondes restantes ou None si la clé n'existe pas/est expirée
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            current_time = time.time()
            
            cursor.execute("""
                SELECT expires_at 
                FROM cache 
                WHERE key = ?
            """, (key,))
            
            result = cursor.fetchone()
            
            if result is None:
                return None
            
            expires_at = result[0]
            remaining = int(expires_at - current_time)
            
            return remaining if remaining > 0 else None


# Instance globale du cache pour utilisation facile
cache = CacheManager()