"""
Redis client module for rate limiting
"""
import os
import logging
import json
from typing import Optional
import redis.asyncio as redis

logger = logging.getLogger("rate_limiter.redis")

# Redis connection singleton
_redis_client: Optional[redis.Redis] = None

async def get_redis_client() -> Optional[redis.Redis]:
    """
    Get or create a Redis client instance
    
    Returns:
        Optional[redis.Redis]: Redis client instance or None if connection fails
    """
    global _redis_client
    
    if _redis_client is not None:
        return _redis_client
    
    # Get Redis connection details from environment variables
    redis_host = os.getenv("REDIS_HOST")
    redis_port = int(os.getenv("REDIS_PORT", "6379"))
    redis_db = int(os.getenv("REDIS_DB", "0"))
    
    # Alternative: get full Redis URL if provided
    redis_url = os.getenv("REDIS_URL")
    
    try:
        if redis_url:
            logger.info(f"Connecting to Redis using URL")
            _redis_client = redis.from_url(
                redis_url, 
                decode_responses=True,
                socket_timeout=3,
                socket_connect_timeout=3,
                retry_on_timeout=True
            )
        elif redis_host:
            logger.info(f"Connecting to Redis at {redis_host}:{redis_port}")
            _redis_client = redis.Redis(
                host=redis_host,
                port=redis_port,
                db=redis_db,
                decode_responses=True,
                socket_timeout=3,
                socket_connect_timeout=3,
                retry_on_timeout=True
            )
        else:
            logger.warning("No Redis connection details provided")
            return None
        
        # Test connection
        await _redis_client.ping()
        logger.info("Successfully connected to Redis")
        return _redis_client
    
    except Exception as e:
        logger.error(f"Failed to connect to Redis: {str(e)}")
        _redis_client = None
        return None

async def close_redis_client():
    """Close Redis client connection if it exists"""
    global _redis_client
    
    if _redis_client is not None:
        logger.info("Closing Redis connection")
        await _redis_client.close()
        _redis_client = None

async def store_api_key(api_key: str, api_key_data: dict, expiry_seconds: int = None) -> bool:
    """Store API key data in Redis
    
    Args:
        api_key: The API key string
        api_key_data: Dictionary containing API key metadata
        expiry_seconds: Optional expiry time in seconds
    
    Returns:
        bool: True if successfully stored, False otherwise
    """
    redis_instance = await get_redis_client()
    if not redis_instance:
        logger.error("Cannot store API key: Redis unavailable")
        return False
        
    try:
        # Convert dict to JSON string
        api_key_json = json.dumps(api_key_data)
        
        # Store in Redis
        key = f"apikey:{api_key}"
        if expiry_seconds:
            await redis_instance.setex(key, expiry_seconds, api_key_json)
        else:
            await redis_instance.set(key, api_key_json)
            
        logger.debug(f"Stored API key in Redis: {api_key[:8]}")
        return True
    except Exception as e:
        logger.error(f"Failed to store API key in Redis: {str(e)}")
        return False
        
async def get_api_key_data(api_key: str) -> dict:
    """Retrieve API key data from Redis
    
    Args:
        api_key: The API key to look up
        
    Returns:
        dict: API key metadata or empty dict if not found
    """
    redis_instance = await get_redis_client()
    if not redis_instance:
        logger.error("Cannot retrieve API key: Redis unavailable")
        return {}
        
    try:
        # Get from Redis
        key = f"apikey:{api_key}"
        api_key_json = await redis_instance.get(key)
        
        if not api_key_json:
            return {}
            
        # Parse JSON
        return json.loads(api_key_json)
    except Exception as e:
        logger.error(f"Failed to retrieve API key from Redis: {str(e)}")
        return {}
