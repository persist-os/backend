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
            
        # Use environment variables or fallback to defaults
        max_failures = AUTH_FAILURE_THRESHOLD
        window_seconds = AUTH_FAILURE_WINDOW_SECONDS
        
        # Create a proper key with prefix
        track_key = f"{FAILURE_TRACKING_PREFIX}{key}"
        
        async def _increment_and_check(client):
            try:
                # Increment counter and ensure we get an integer back
                current_failures = await client.incr(track_key)
                
                # Convert to int explicitly and safely
                failure_count = int(current_failures) if current_failures is not None else 1
                
                # Set expiry on first increment
                if failure_count == 1:
                    await client.expire(track_key, window_seconds)
                    
                # Return True if threshold exceeded
                return failure_count > max_failures
            except (ValueError, TypeError) as e:
                logger.error(f"Error processing Redis response in failure tracking: {e}")
                # Fail open in case of data conversion errors
                return False
        
        # Execute with proper error handling and retry
        try:
            threshold_exceeded = await execute_with_retry(_increment_and_check, redis_client)
            
            if threshold_exceeded:
                logger.warning(f"Authentication failure threshold exceeded for '{key}'")
            
            return threshold_exceeded
        except Exception as e:
            logger.error(f"Error executing Redis operation for failure tracking: {e}")
            return False
        
    except Exception as e:
        logger.error(f"Error tracking authentication failure for '{key}' in Redis: {e}")
        # Fail open - allow authentication to proceed even if tracking fails
        return False


