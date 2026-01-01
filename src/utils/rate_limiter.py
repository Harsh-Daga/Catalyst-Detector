"""
Rate Limiting for API Calls
Prevents exceeding API rate limits and implements exponential backoff
"""

import time
import random
from typing import Dict, Optional
from collections import defaultdict
from datetime import datetime, timedelta
from loguru import logger
from threading import Lock


class RateLimiter:
    """Token bucket rate limiter with exponential backoff"""
    
    def __init__(self):
        """Initialize rate limiter"""
        self.limits: Dict[str, Dict] = {
            'sec_edgar': {'rate': 10, 'per_second': 1},  # 10 requests per second
            'groq': {'rate': 30, 'per_second': 1},  # 30 requests per second (adjust based on tier)
            'gemini': {'rate': 60, 'per_second': 1},  # 60 requests per minute
            'rss': {'rate': 5, 'per_second': 1},  # 5 requests per second per domain
        }
        
        # Token buckets: {api_name: {'tokens': count, 'last_refill': timestamp}}
        self.buckets: Dict[str, Dict] = defaultdict(lambda: {'tokens': 0, 'last_refill': time.time()})
        
        # Track API usage
        self.usage: Dict[str, list] = defaultdict(list)  # List of timestamps
        
        # Circuit breakers: {api_name: {'open': bool, 'opened_at': timestamp, 'failures': int}}
        self.circuit_breakers: Dict[str, Dict] = defaultdict(lambda: {'open': False, 'opened_at': None, 'failures': 0})
        
        # Locks for thread safety
        self.locks: Dict[str, Lock] = defaultdict(Lock)
        
        logger.info("Rate Limiter initialized")
    
    def wait_if_needed(self, api_name: str, wait_on_limit: bool = True) -> bool:
        """
        Wait if rate limit would be exceeded
        
        Args:
            api_name: Name of the API (e.g., 'sec_edgar', 'groq')
            wait_on_limit: Whether to wait or return False if limit reached
            
        Returns:
            True if can proceed, False if limit reached and wait_on_limit=False
        """
        if api_name not in self.limits:
            logger.warning(f"Unknown API: {api_name}, allowing request")
            return True
        
        # Check circuit breaker
        cb = self.circuit_breakers[api_name]
        if cb['open']:
            # Check if we should try again (after 60 seconds)
            if cb['opened_at'] and (time.time() - cb['opened_at']) > 60:
                logger.info(f"Circuit breaker half-open for {api_name}, attempting request")
                cb['open'] = False
                cb['failures'] = 0
            else:
                logger.warning(f"Circuit breaker open for {api_name}, blocking request")
                return False
        
        with self.locks[api_name]:
            limit = self.limits[api_name]
            bucket = self.buckets[api_name]
            now = time.time()
            
            # Refill tokens
            time_since_refill = now - bucket['last_refill']
            if time_since_refill >= limit['per_second']:
                # Refill tokens
                tokens_to_add = int(time_since_refill / limit['per_second']) * limit['rate']
                bucket['tokens'] = min(limit['rate'], bucket['tokens'] + tokens_to_add)
                bucket['last_refill'] = now
            
            # Check if we have tokens
            if bucket['tokens'] > 0:
                bucket['tokens'] -= 1
                self.usage[api_name].append(now)
                # Clean old usage records (keep last minute)
                self.usage[api_name] = [t for t in self.usage[api_name] if now - t < 60]
                return True
            
            # No tokens available
            if wait_on_limit:
                # Calculate wait time
                wait_time = limit['per_second'] - (now - bucket['last_refill'])
                if wait_time > 0:
                    logger.debug(f"Rate limit reached for {api_name}, waiting {wait_time:.2f}s")
                    time.sleep(wait_time)
                    # Refill and retry
                    return self.wait_if_needed(api_name, wait_on_limit=False)
                else:
                    # Shouldn't happen, but refill and allow
                    bucket['tokens'] = limit['rate'] - 1
                    bucket['last_refill'] = now
                    return True
            else:
                logger.warning(f"Rate limit reached for {api_name}, request blocked")
                return False
    
    def record_success(self, api_name: str):
        """Record successful API call"""
        cb = self.circuit_breakers[api_name]
        if cb['open']:
            # Reset on success
            cb['open'] = False
            cb['failures'] = 0
            cb['opened_at'] = None
            logger.info(f"Circuit breaker closed for {api_name} after successful request")
    
    def record_failure(self, api_name: str, error_code: Optional[int] = None):
        """
        Record failed API call and update circuit breaker
        
        Args:
            api_name: Name of the API
            error_code: HTTP error code (429 = rate limit, 5xx = server error)
        """
        cb = self.circuit_breakers[api_name]
        cb['failures'] += 1
        
        # Open circuit breaker after 5 consecutive failures
        if cb['failures'] >= 5:
            cb['open'] = True
            cb['opened_at'] = time.time()
            logger.warning(f"Circuit breaker opened for {api_name} after {cb['failures']} failures")
    
    def get_wait_time_with_backoff(self, api_name: str, attempt: int, base_delay: float = 1.0) -> float:
        """
        Calculate exponential backoff wait time
        
        Args:
            api_name: Name of the API
            attempt: Attempt number (1-based)
            base_delay: Base delay in seconds
            
        Returns:
            Wait time in seconds with jitter
        """
        # Exponential backoff: base_delay * 2^(attempt-1)
        delay = base_delay * (2 ** (attempt - 1))
        
        # Add jitter (random 0-25% of delay)
        jitter = random.uniform(0, delay * 0.25)
        total_delay = delay + jitter
        
        # Cap at 60 seconds
        return min(total_delay, 60.0)
    
    def get_stats(self) -> Dict:
        """Get rate limiter statistics"""
        stats = {}
        for api_name in self.limits:
            usage_count = len([t for t in self.usage[api_name] if time.time() - t < 60])
            limit = self.limits[api_name]['rate']
            bucket = self.buckets[api_name]
            cb = self.circuit_breakers[api_name]
            
            stats[api_name] = {
                'usage_last_minute': usage_count,
                'limit': limit,
                'available_tokens': bucket['tokens'],
                'circuit_breaker_open': cb['open'],
                'consecutive_failures': cb['failures']
            }
        return stats


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get or create global rate limiter instance"""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter

