"""
Redis client module for rate limiting with connection pooling and resilience for Google Cloud Redis
"""
import os
import logging
import json
import time
import random
from typing import Optional, Dict, Any, Callable, Awaitable
import redis.asyncio as redis
from redis.exceptions import RedisError, ConnectionError, TimeoutError
import asyncio
from app.config import REDIS_HOST, REDIS_PORT

logger = logging.getLogger("rate_limiter.redis")

# Global Redis client
_redis_client: Optional[redis.Redis] = None
_connection_attempts = 0
_max_retry_delay = 30  # Maximum backoff in seconds

async def get_redis_client() -> Optional[redis.Redis]:
    """Get or create Redis client with connection pooling for Google Cloud Redis."""
    global _redis_client, _connection_attempts
    
    if _redis_client is not None:
        logger.debug("Returning existing Redis client instance.")
        return _redis_client
        
    # Use configuration from config.py
    redis_host = REDIS_HOST
    redis_port = int(REDIS_PORT) if REDIS_PORT else 6379
    
    logger.info(f"Attempting to connect to Google Cloud Redis at {redis_host}:{redis_port} via VPC (Attempt: {_connection_attempts + 1})")
    
    try:
        # Create Redis client with optimized configuration for Google Cloud Redis
        _redis_client = redis.Redis(
            host=redis_host,
            port=redis_port,
            socket_timeout=10.0,
            socket_connect_timeout=5.0,
            socket_keepalive=True,
            retry_on_timeout=True,
            decode_responses=True,
            health_check_interval=30,
            client_name="content-api-rate-limiter",
            ssl=False,
        )
        
        # Test the connection with timeout
        try:
            await asyncio.wait_for(_redis_client.ping(), timeout=5.0)
            _connection_attempts = 0  # Reset attempts on success
            logger.info("✅ Successfully connected and pinged Google Cloud Redis")
            return _redis_client
        except asyncio.TimeoutError:
            logger.error("❌ Redis connection successful, but ping timed out after 5 seconds.")
            raise TimeoutError("Redis ping timed out")
            
    except Exception as e:
        _connection_attempts += 1
        backoff = min(_max_retry_delay, 2 ** _connection_attempts)  # Exponential backoff
        logger.error(f"❌ Failed to connect to Google Cloud Redis (attempt {_connection_attempts}): {str(e)}", exc_info=True)
        logger.info(f"Retrying connection in {backoff} seconds...")
        await asyncio.sleep(backoff)
        return None

async def close_redis_client():
    """Close the Redis client connection pool."""
    global _redis_client
    if _redis_client:
        logger.info("Attempting to close Redis connection pool...")
        try:
            await _redis_client.close()
            logger.info("✅ Redis connection closed successfully")
        except Exception as e:
            logger.error(f"Error closing Redis connection: {str(e)}")
        finally:
            _redis_client = None

async def execute_with_retry(operation: Callable[[redis.Redis], Awaitable[Any]], max_retries: int = 3) -> Any:
    """Execute a Redis operation with retry logic.
    
    Args:
        operation: Async function that takes a Redis client and returns a value
        max_retries: Maximum number of retry attempts
        
    Returns:
        The result of the operation or None if all retries fail
    """
    client = await get_redis_client()
    if not client:
        logger.error("Cannot execute Redis operation: client is not available.")
        return None
        
    operation_name = getattr(operation, '__name__', 'unknown_operation')
    logger.debug(f"Attempting Redis operation: {operation_name}")

    for attempt in range(max_retries):
        try:
            result = await operation(client)
            logger.debug(f"Redis operation '{operation_name}' succeeded on attempt {attempt + 1}.")
            return result
        except (redis.ConnectionError, redis.TimeoutError) as e:
            logger.warning(f"Redis operation '{operation_name}' failed on attempt {attempt + 1} due to {type(e).__name__}: {str(e)}")
            if attempt == max_retries - 1:
                logger.error(f"Redis operation '{operation_name}' failed permanently after {max_retries} attempts: {str(e)}")
                return None
            
            retry_delay = random.uniform(0.5, 1.5) * (2 ** attempt) # Exponential backoff with jitter
            logger.info(f"Retrying Redis operation '{operation_name}' in {retry_delay:.2f} seconds...")
            await asyncio.sleep(retry_delay)

            # Force reconnection attempt on next loop or if get_redis_client is called again
            logger.info("Attempting to re-establish Redis connection before next retry...")
            global _redis_client
            _redis_client = None 
            client = await get_redis_client()
            if not client:
                 logger.error(f"Failed to re-establish Redis connection during retry for '{operation_name}'. Aborting.")
                 return None
                 
        except Exception as e:
            logger.error(f"Unexpected Redis error during operation '{operation_name}': {str(e)}", exc_info=True)
            return None

async def store_api_key(api_key: str, api_key_data: dict, expiry_seconds: int = None) -> bool:
    """Store API key data in Redis with retry logic
    
    Args:
        api_key: The API key string
        api_key_data: Dictionary containing API key metadata
        expiry_seconds: Optional expiry time in seconds
    
    Returns:
        bool: True if successfully stored, False otherwise
    """
    key_prefix = api_key[:8] # For logging sensitive data safely
    logger.debug(f"Attempting to store API key data in Redis (key prefix: {key_prefix}, expiry: {expiry_seconds}s)")

    async def _store_operation(client):
        # Convert dict to JSON string
        api_key_json = json.dumps(api_key_data)
        
        # Store in Redis
        key = f"apikey:{api_key}"
        if expiry_seconds:
            await client.setex(key, expiry_seconds, api_key_json)
            logger.debug(f"Stored API key '{key_prefix}...' in Redis with expiry {expiry_seconds}s")
        else:
            await client.set(key, api_key_json)
            logger.debug(f"Stored API key '{key_prefix}...' in Redis without expiry")
            
        return True
    
    result = await execute_with_retry(_store_operation)
    return bool(result)
        
async def get_api_key_data(api_key: str) -> Dict[str, Any]:
    """Retrieve API key data from Redis with retry logic
    
    Args:
        api_key: The API key to look up
        
    Returns:
        dict: API key metadata or empty dict if not found
    """
    key_prefix = api_key[:8] # For logging sensitive data safely
    logger.debug(f"Attempting to retrieve API key data from Redis (key prefix: {key_prefix})")

    async def _get_operation(client):
        # Get from Redis
        key = f"apikey:{api_key}"
        api_key_json = await client.get(key)
        
        if not api_key_json:
            logger.debug(f"API key data not found in Redis for key prefix: {key_prefix}")
            return {}
            
        # Parse JSON
        logger.debug(f"API key data found in Redis for key prefix: {key_prefix}")
        return json.loads(api_key_json)
    
    result = await execute_with_retry(_get_operation)
    return result or {}
