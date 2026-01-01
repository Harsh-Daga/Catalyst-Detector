"""
Caching Layer for API Calls and Database Queries
Reduces redundant requests and improves performance
"""

import os
import sys
import hashlib
import json
from datetime import datetime, timedelta
from typing import Any, Optional, Callable
from functools import wraps
from loguru import logger

# Try to use diskcache for persistent caching, fallback to in-memory
try:
    import diskcache
    DISKCACHE_AVAILABLE = True
except ImportError:
    DISKCACHE_AVAILABLE = False
    logger.warning("diskcache not available, using in-memory cache only")

try:
    from cachetools import TTLCache
    CACHETOOLS_AVAILABLE = True
except ImportError:
    CACHETOOLS_AVAILABLE = False
    logger.warning("cachetools not available, using basic dict cache")


class CacheManager:
    """Centralized cache management for API calls and queries"""
    
    def __init__(self, cache_dir: Optional[str] = None):
        """
        Initialize cache manager
        
        Args:
            cache_dir: Directory for disk cache (default: data/cache)
        """
        if cache_dir is None:
            cache_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'data', 'cache')
        
        os.makedirs(cache_dir, exist_ok=True)
        
        # Initialize caches with different TTLs
        self.caches = {
            'sec_filings': self._create_cache(ttl_hours=24),  # SEC filing metadata
            'llm_responses': self._create_cache(ttl_hours=168),  # LLM responses (7 days)
            'rss_feeds': self._create_cache(ttl_hours=1),  # RSS feed content
            'company_lookups': self._create_cache(ttl_hours=24),  # Company lookups
            'financial_metrics': self._create_cache(ttl_hours=24),  # Financial calculations
            'xbrl_data': self._create_cache(ttl_hours=24),  # XBRL data
        }
        
        # Disk cache for persistent storage (if available)
        if DISKCACHE_AVAILABLE:
            self.disk_cache = diskcache.Cache(cache_dir)
        else:
            self.disk_cache = None
        
        logger.info(f"Cache Manager initialized (disk cache: {DISKCACHE_AVAILABLE})")
    
    def _create_cache(self, ttl_hours: int):
        """Create a cache with specified TTL"""
        if CACHETOOLS_AVAILABLE:
            # TTL cache with max size
            maxsize = 1000
            return TTLCache(maxsize=maxsize, ttl=ttl_hours * 3600)
        else:
            # Simple dict-based cache with manual TTL
            return {'data': {}, 'timestamps': {}}
    
    def _get_cache_key(self, prefix: str, *args, **kwargs) -> str:
        """Generate cache key from arguments"""
        # Create a hash of the arguments
        key_data = json.dumps({'args': args, 'kwargs': kwargs}, sort_keys=True, default=str)
        key_hash = hashlib.md5(key_data.encode()).hexdigest()
        return f"{prefix}:{key_hash}"
    
    def get(self, cache_name: str, key: str) -> Optional[Any]:
        """
        Get value from cache
        
        Args:
            cache_name: Name of the cache (e.g., 'sec_filings')
            key: Cache key
            
        Returns:
            Cached value or None if not found/expired
        """
        if cache_name not in self.caches:
            logger.warning(f"Unknown cache name: {cache_name}")
            return None
        
        cache = self.caches[cache_name]
        
        # Try in-memory cache first
        if CACHETOOLS_AVAILABLE:
            return cache.get(key)
        else:
            # Manual TTL check
            if key in cache['data']:
                timestamp = cache['timestamps'].get(key)
                if timestamp and datetime.now() - timestamp < timedelta(hours=24):
                    return cache['data'][key]
                else:
                    # Expired, remove it
                    del cache['data'][key]
                    del cache['timestamps'][key]
            return None
    
    def set(self, cache_name: str, key: str, value: Any, ttl_hours: Optional[int] = None):
        """
        Set value in cache
        
        Args:
            cache_name: Name of the cache
            key: Cache key
            value: Value to cache
            ttl_hours: Optional TTL override (in hours)
        """
        if cache_name not in self.caches:
            logger.warning(f"Unknown cache name: {cache_name}")
            return
        
        cache = self.caches[cache_name]
        
        if CACHETOOLS_AVAILABLE:
            cache[key] = value
        else:
            cache['data'][key] = value
            cache['timestamps'][key] = datetime.now()
        
        # Also store in disk cache if available
        if self.disk_cache:
            try:
                disk_key = f"{cache_name}:{key}"
                self.disk_cache.set(disk_key, value, expire=ttl_hours * 3600 if ttl_hours else None)
            except Exception as e:
                logger.debug(f"Disk cache set failed: {e}")
    
    def get_or_set(self, cache_name: str, key: str, func: Callable, *args, **kwargs) -> Any:
        """
        Get from cache or compute and cache result
        
        Args:
            cache_name: Name of the cache
            key: Cache key
            func: Function to call if cache miss
            *args, **kwargs: Arguments to pass to func
            
        Returns:
            Cached or computed value
        """
        # Try to get from cache
        cached = self.get(cache_name, key)
        if cached is not None:
            logger.debug(f"Cache hit: {cache_name}:{key[:20]}...")
            return cached
        
        # Cache miss, compute
        logger.debug(f"Cache miss: {cache_name}:{key[:20]}...")
        value = func(*args, **kwargs)
        
        # Store in cache
        self.set(cache_name, key, value)
        
        return value
    
    def invalidate(self, cache_name: str, key: Optional[str] = None):
        """
        Invalidate cache entries
        
        Args:
            cache_name: Name of the cache
            key: Specific key to invalidate (None = all keys in cache)
        """
        if cache_name not in self.caches:
            return
        
        cache = self.caches[cache_name]
        
        if key:
            if CACHETOOLS_AVAILABLE:
                cache.pop(key, None)
            else:
                cache['data'].pop(key, None)
                cache['timestamps'].pop(key, None)
        else:
            # Clear entire cache
            if CACHETOOLS_AVAILABLE:
                cache.clear()
            else:
                cache['data'].clear()
                cache['timestamps'].clear()
        
        logger.info(f"Invalidated cache: {cache_name}" + (f":{key}" if key else ""))
    
    def clear_all(self):
        """Clear all caches"""
        for cache_name in self.caches:
            self.invalidate(cache_name)
        logger.info("All caches cleared")
    
    def get_stats(self) -> dict:
        """Get cache statistics"""
        stats = {}
        for cache_name, cache in self.caches.items():
            if CACHETOOLS_AVAILABLE:
                stats[cache_name] = {
                    'size': len(cache),
                    'maxsize': cache.maxsize
                }
            else:
                stats[cache_name] = {
                    'size': len(cache['data']),
                    'maxsize': 'unlimited'
                }
        return stats


# Global cache manager instance
_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """Get or create global cache manager instance"""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
    return _cache_manager


def cached(cache_name: str, ttl_hours: Optional[int] = None):
    """
    Decorator to cache function results
    
    Usage:
        @cached('llm_responses', ttl_hours=168)
        def call_llm(prompt):
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            cache_manager = get_cache_manager()
            
            # Generate cache key from function name and arguments
            key = cache_manager._get_cache_key(func.__name__, *args, **kwargs)
            
            # Try to get from cache
            cached_value = cache_manager.get(cache_name, key)
            if cached_value is not None:
                return cached_value
            
            # Cache miss, compute
            value = func(*args, **kwargs)
            
            # Store in cache
            cache_manager.set(cache_name, key, value, ttl_hours=ttl_hours)
            
            return value
        return wrapper
    return decorator

