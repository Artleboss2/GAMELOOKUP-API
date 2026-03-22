 # Update hit count and last accessed
        entry.increment_hit()
        db.commit()
        
        return entry.get_value()
    except Exception as e:
        print(f"❌ Error getting cache for key '{key}': {str(e)}")
        return None


def set_cache(db: Session, key: str, value: Any, ttl_seconds: int = 3600) -> bool:
    """
    Set cache entry with TTL
    Default TTL: 1 hour (3600 seconds)
    Returns True if successful
    """
    try:
        # Check if entry exists
        entry = db.query(CacheEntry).filter(CacheEntry.key == key).first()
        
        expires_at = datetime.utcnow() + timedelta(seconds=ttl_seconds)
        json_value = json.dumps(value, ensure_ascii=False)
        
        if entry:
            # Update existing entry
            entry.value = json_value
            entry.expires_at = expires_at
            entry.ttl_seconds = ttl_seconds
            entry.created_at = datetime.utcnow()
            entry.hit_count = 0
            entry.last_accessed = datetime.utcnow()
        else:
            # Create new entry
            entry = CacheEntry(
                key=key,
                value=json_value,
                expires_at=expires_at,
                ttl_seconds=ttl_seconds,
                hit_count=0
            )
            db.add(entry)
        
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        print(f"❌ Error setting cache for key '{key}': {str(e)}")
        return False


def delete_cache(db: Session, key: str) -> bool:
    """
    Delete cache entry by key
    Returns True if deleted
    """
    try:
        deleted = db.query(CacheEntry).filter(CacheEntry.key == key).delete()
        db.commit()
        return deleted > 0
    except Exception as e:
        db.rollback()
        print(f"❌ Error deleting cache for key '{key}': {str(e)}")
        return False


def clear_all_cache(db: Session) -> int:
    """
    Clear all cache entries
    Returns number of deleted entries
    """
    try:
        deleted = db.query(CacheEntry).delete()
        db.commit()
        return deleted
    except Exception as e:
        db.rollback()
        print(f"❌ Error clearing all cache: {str(e)}")
        return 0


def get_cache_stats(db: Session) -> dict:
    """
    Get cache statistics
    """
    try:
        total = db.query(CacheEntry).count()
        expired = db.query(CacheEntry).filter(
            CacheEntry.expires_at < datetime.utcnow()
        ).count()
        valid = total - expired
        
        return {
            "total_entries": total,
            "valid_entries": valid,
            "expired_entries": expired,
            "hit_rate": None  # Calculate from APIMetrics if needed
        }
    except Exception as e:
        print(f"❌ Error getting cache stats: {str(e)}")
        return {
            "total_entries": 0,
            "valid_entries": 0,
            "expired_entries": 0,
            "hit_rate": None
        }


def log_search_query(
    db: Session,
    query: str,
    game_name: Optional[str] = None,
    found: bool = False,
    response_time_ms: Optional[float] = None,
    source: Optional[str] = None,
    user_agent: Optional[str] = None
) -> bool:
    """
    Log game search query to history
    """
    try:
        history = GameSearchHistory(
            query=query,
            game_name=game_name,
            found=1 if found else 0,
            response_time_ms=response_time_ms,
            source=source,
            user_agent=user_agent
        )
        db.add(history)
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        print(f"❌ Error logging search query: {str(e)}")
        return False


def log_api_call(
    db: Session,
    endpoint: str,
    source_api: str,
    status_code: int,
    response_time_ms: float,
    cached: bool = False,
    error_message: Optional[str] = None
) -> bool:
    """
    Log API call metrics
    """
    try:
        metric = APIMetrics(
            endpoint=endpoint,
            source_api=source_api,
            status_code=status_code,
            response_time_ms=response_time_ms,
            cached=1 if cached else 0,
            error_message=error_message
        )
        db.add(metric)
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        print(f"❌ Error logging API call: {str(e)}")
        return False


def get_popular_searches(db: Session, limit: int = 10) -> list:
    """
    Get most popular game searches
    """
    try:
        from sqlalchemy import func
        
        results = db.query(
            GameSearchHistory.game_name,
            func.count(GameSearchHistory.id).label('count')
        ).filter(
            GameSearchHistory.game_name.isnot(None),
            GameSearchHistory.found == 1
        ).group_by(
            GameSearchHistory.game_name
        ).order_by(
            func.count(GameSearchHistory.id).desc()
        ).limit(limit).all()
        
        return [{"game_name": r[0], "search_count": r[1]} for r in results]
    except Exception as e:
        print(f"❌ Error getting popular searches: {str(e)}")
        return []