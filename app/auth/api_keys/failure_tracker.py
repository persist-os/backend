import logging
import os
# Added imports for failure tracking
import asyncio
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry 

logger = logging.getLogger(__name__)

# --- Failure Tracking --- 

# Configuration (consider moving to app/config.py if used elsewhere)
AUTH_FAILURE_THRESHOLD = int(os.getenv("AUTH_FAILURE_THRESHOLD", "10"))
AUTH_FAILURE_WINDOW_SECONDS = int(os.getenv("AUTH_FAILURE_WINDOW_SECONDS", "300")) # 5 minutes default
FAILURE_TRACKING_PREFIX = "failure_track:"

async def track_auth_failure(key: str) -> bool:
    """
    Tracks failed authentication attempts for a key and returns True if threshold exceeded.
    
    Args:
        key: The key to track (e.g., "api_key:prefix" or "jwt:userid")
        
    Returns:
        bool: True if failure threshold exceeded, False otherwise
    """
    try:
        # Try to get Redis client
        redis_client = await get_redis_client()
        
        if not redis_client:
            logger.warning("Redis client not available for tracking auth failures.")
            return False
            
        # Maximum number of failures allowed within window
        max_failures = 10
        # Window in seconds (10 minutes)
        window_seconds = 600
        
        async def _increment_and_check(client):
            # Increment counter
            current_failures = await client.incr(key)
            
            # Set expiry on first increment
            if int(current_failures) == 1:
                await client.expire(key, window_seconds)
                
            # Return True if threshold exceeded
            return int(current_failures) > max_failures
        
        # Use the execute_with_retry utility with explicit client instance
        threshold_exceeded = await execute_with_retry(_increment_and_check, redis_client)
        
        if threshold_exceeded:
            logger.warning(f"Authentication failure threshold exceeded for '{key}'")
        
        return threshold_exceeded
        
    except Exception as e:
        logger.error(f"Error tracking authentication failure for '{key}' in Redis: {e}")
        # Fail open - allow authentication to proceed even if tracking fails
        return False


