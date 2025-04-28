"""
Convex-based rate limiting strategy for use as a fallback when Redis is unavailable
"""
import time
import logging
import json
import asyncio
from typing import Dict, Tuple, List, Optional, Any
from datetime import datetime, timedelta

from app.config import CONVEX_HTTP_URL
from app.convex_toolkit.api.rate_limit import get_rate_limit_data, add_rate_limit_request
from .core import RateLimitStrategy

logger = logging.getLogger("rate_limiter.convex")

class ConvexRateLimitStrategy(RateLimitStrategy):
    """Convex-based implementation of rate limiting using a sliding window
    
    This strategy serves as a fallback when Redis is unavailable
    """

    def __init__(self, requests_per_window: int = 100, window_minutes: int = 15):
        self.requests_per_window = requests_per_window
        self.window_seconds = window_minutes * 60
        # Local cache to reduce Convex calls
        self._request_cache: Dict[str, List[float]] = {}
        self._last_cleanup = time.time()
        logger.info(f"ConvexRateLimitStrategy initialized: {requests_per_window} req/{window_minutes} min")
        
        if not CONVEX_HTTP_URL:
            logger.warning("CONVEX_HTTP_URL not set - rate limiting will use local cache only!")
    
    async def _fetch_rate_limit_data(self, rate_limit_key: str) -> List[float]:
        """Fetch rate limit data from Convex
        
        Args:
            rate_limit_key: The unique identifier for rate limiting
            
        Returns:
            List[float]: List of timestamps for requests
        """
        if not CONVEX_HTTP_URL:
            return self._request_cache.get(rate_limit_key, [])
            
        try:
            # Calculate the window start time
            window_start = time.time() - self.window_seconds
            
            # Use the specialized toolkit function
            timestamps = await get_rate_limit_data(rate_limit_key, window_start)
            
            # If we got a valid response, update the cache
            if timestamps is not None:
                self._request_cache[rate_limit_key] = timestamps
                return timestamps
            
            # Fall back to cache if Convex call failed
            logger.warning(f"Using cached rate limit data for key {rate_limit_key} due to Convex error")
            return self._request_cache.get(rate_limit_key, [])
            
        except Exception as e:
            logger.error(f"Error fetching rate limit data from Convex: {str(e)}")
            return self._request_cache.get(rate_limit_key, [])
    
    async def _store_request(self, rate_limit_key: str, timestamp: float) -> bool:
        """Store a request timestamp in Convex
        
        Args:
            rate_limit_key: The unique identifier for rate limiting
            timestamp: The timestamp of the request
            
        Returns:
            bool: True if successfully stored, False otherwise
        """
        # Always update local cache regardless of Convex availability
        if rate_limit_key not in self._request_cache:
            self._request_cache[rate_limit_key] = []
        self._request_cache[rate_limit_key].append(timestamp)
        
        if not CONVEX_HTTP_URL:
            return True
            
        try:
            # Use the specialized toolkit function
            success = await add_rate_limit_request(rate_limit_key, timestamp)
            
            if not success:
                logger.error(f"Failed to store rate limit data in Convex for key {rate_limit_key}")
                return False
                
            return True
        except Exception as e:
            logger.error(f"Error storing rate limit data in Convex: {str(e)}")
            return False
    
    async def _cleanup_cache(self) -> None:
        """Clean up expired entries from the local cache"""
        current_time = time.time()
        
        # Only clean up every minute to reduce overhead
        if current_time - self._last_cleanup < 60:
            return
            
        window_start = current_time - self.window_seconds
        for key in list(self._request_cache.keys()):
            self._request_cache[key] = [t for t in self._request_cache[key] if t > window_start]
            
        self._last_cleanup = current_time

    async def check_rate_limit(self, rate_limit_key: str, route: str) -> Tuple[bool, int]:
        """Check if a user has exceeded their rate limit
        
        Args:
            rate_limit_key: The unique identifier for rate limiting
            route: The API route being accessed
            
        Returns:
            Tuple[bool, int]: (is_allowed, retry_after_seconds)
        """
        await self._cleanup_cache()
        
        current_time = time.time()
        window_start = current_time - self.window_seconds
        
        # Fetch current requests from Convex
        timestamps = await self._fetch_rate_limit_data(rate_limit_key)
        
        # Remove timestamps outside current window
        valid_timestamps = [t for t in timestamps if t > window_start]
        
        # Check if user has exceeded their limit
        if len(valid_timestamps) >= self.requests_per_window:
            # Calculate retry-after in seconds
            if valid_timestamps:
                oldest_timestamp = min(valid_timestamps)
                retry_after = max(1, int(oldest_timestamp + self.window_seconds - current_time))
            else:
                retry_after = 60  # Default if no valid timestamps
                
            logger.warning(
                f"Rate limit exceeded (Convex) for key: {rate_limit_key}, path: {route}. "
                f"Limit: {self.requests_per_window}/{self.window_seconds}s. Retry after: {retry_after}s"
            )
            return False, retry_after
        
        # Add current request timestamp
        await self._store_request(rate_limit_key, current_time)
        
        logger.debug(f"Request allowed (Convex) for key: {rate_limit_key}, path: {route}")
        return True, 0

    async def get_remaining(self, rate_limit_key: str) -> int:
        """Get remaining requests for a rate limit key
        
        Args:
            rate_limit_key: The unique identifier for rate limiting
            
        Returns:
            int: Number of remaining requests
        """
        await self._cleanup_cache()
        
        current_time = time.time()
        window_start = current_time - self.window_seconds
        
        # Fetch current requests from Convex
        timestamps = await self._fetch_rate_limit_data(rate_limit_key)
        
        # Count valid requests
        valid_count = sum(1 for t in timestamps if t > window_start)
        remaining = max(0, self.requests_per_window - valid_count)
        
        logger.debug(f"Remaining requests (Convex) for key {rate_limit_key}: {remaining}")
        return remaining
        
    async def cleanup(self):
        """Clean up any resources
        
        This should be called during application shutdown
        """
        # We no longer need to clean up HTTP client as we're using the central Convex API
        # Just log that cleanup was called
        logger.info("ConvexRateLimitStrategy cleanup called - nothing to clean up")
        return True
