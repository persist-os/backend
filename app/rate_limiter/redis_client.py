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
from app.config import (
    REDIS_HOST, 
    REDIS_PORT, 
    REDIS_ENABLED, 
    REDIS_MAX_CONNECTIONS, 
    REDIS_TIMEOUT, 
    REDIS_RETRY_LIMIT,
    REDIS_POOL_TIMEOUT
)

logger = logging.getLogger("rate_limiter.redis")

# Global Redis client
_redis_client: Optional[redis.Redis] = None
_connection_attempts = 0
_max_retry_delay = 30  # Maximum backoff in seconds
_connection_error = False  # Flag to track persistent connection issues

async def get_redis_client() -> Optional[redis.Redis]:
    """Get or create Redis client with connection pooling for Google Cloud Redis."""
    global _redis_client, _connection_attempts, _connection_error
    
    # Check if Redis is disabled in configuration
    if not REDIS_ENABLED:
        logger.info("Redis is disabled via configuration. Skipping connection.")
        return None
    
    # If we've had persistent connection issues, fail fast
    if _connection_error and _connection_attempts > 5:
        logger.warning("Skipping Redis connection attempt due to persistent connection issues")
        return None
    
    if _redis_client is not None:
        logger.debug("Returning existing Redis client instance.")
        return _redis_client
        
    # Skip connection if host is not configured
    if not REDIS_HOST:
        logger.info("Redis host not configured. Skipping connection attempt.")
        _connection_error = True
        return None
    
    # Convert port to integer
    redis_port = int(REDIS_PORT) if REDIS_PORT else 6379
    
    logger.info(f"Attempting to connect to Google Cloud Redis at {REDIS_HOST}:{redis_port} via VPC (Attempt: {_connection_attempts + 1})")
    
    try:
        # Create Redis client with optimized configuration for Google Cloud Run
        connection_pool = redis.ConnectionPool(
            host=REDIS_HOST,
            port=redis_port,
            socket_timeout=REDIS_TIMEOUT,
            socket_connect_timeout=REDIS_TIMEOUT,
            socket_keepalive=True,
            retry_on_timeout=True,
            max_connections=REDIS_MAX_CONNECTIONS,
            health_check_interval=30,
            client_name="content-api-rate-limiter"
        )
        
        _redis_client = redis.Redis(
            connection_pool=connection_pool,
            decode_responses=True,
            auto_close_connection_pool=True
        )
        
        # Test the connection with timeout
        try:
            await asyncio.wait_for(_redis_client.ping(), timeout=REDIS_TIMEOUT)
            _connection_attempts = 0  # Reset attempts on success
            _connection_error = False  # Reset error flag
            logger.info(f"✅ Successfully connected and pinged Google Cloud Redis at {REDIS_HOST}:{redis_port}")
            return _redis_client
        except asyncio.TimeoutError:
            logger.error(f"❌ Redis connection successful, but ping timed out after {REDIS_TIMEOUT} seconds.")
            _connection_error = True
            await _cleanup_client()
            raise TimeoutError("Redis ping timed out")
            
    except Exception as e:
        _connection_attempts += 1
        _connection_error = True
        backoff = min(_max_retry_delay, 2 ** _connection_attempts)  # Exponential backoff
        logger.error(f"❌ Failed to connect to Google Cloud Redis (attempt {_connection_attempts}): {str(e)}", exc_info=True)
        logger.info(f"Retrying connection in {backoff} seconds...")
        await _cleanup_client()
        await asyncio.sleep(backoff)
        return None

async def _cleanup_client():
    """Clean up the Redis client instance."""
    global _redis_client
    if _redis_client:
        try:
            await _redis_client.close()
        except Exception as e:
            logger.warning(f"Error while cleaning up Redis client: {str(e)}")
        finally:
            _redis_client = None

async def close_redis_client():
    """Close the Redis client connection pool."""
    global _redis_client, _connection_error
    if _redis_client:
        logger.info("Attempting to close Redis connection pool...")
        try:
            await _redis_client.close()
            logger.info("✅ Redis connection closed successfully")
        except Exception as e:
            logger.error(f"Error closing Redis connection: {str(e)}")
        finally:
            _redis_client = None
            _connection_error = False

async def execute_with_retry(operation: Callable[[redis.Redis], Awaitable[Any]], client: Optional[redis.Redis] = None, max_retries: int = None) -> Any:
    """Execute a Redis operation with retry logic.
    
    Args:
        operation: Async function that takes a Redis client and returns a value
        client: Optional redis client to use (will get a new one if None)
        max_retries: Maximum number of retry attempts, defaults to REDIS_RETRY_LIMIT
        
    Returns:
        The result of the operation or None if all retries fail
    """
    # Use configured retry limit if not provided
    if max_retries is None:
        max_retries = REDIS_RETRY_LIMIT
        
    # Use provided client or get a new one
    redis_client = client or await get_redis_client()
    if not redis_client:
        logger.error("Cannot execute Redis operation: client is not available.")
        return None
        
    operation_name = getattr(operation, '__name__', 'unknown_operation')
    logger.debug(f"Attempting Redis operation: {operation_name}")

    for attempt in range(max_retries):
        try:
            result = await operation(redis_client)
            logger.debug(f"Redis operation '{operation_name}' succeeded on attempt {attempt + 1}.")
            return result
        except (redis.ConnectionError, redis.TimeoutError, asyncio.TimeoutError) as e:
            logger.warning(f"Redis operation '{operation_name}' failed on attempt {attempt + 1} due to {type(e).__name__}: {str(e)}")
            if attempt == max_retries - 1:
                logger.error(f"Redis operation '{operation_name}' failed permanently after {max_retries} attempts: {str(e)}")
                return None
            
            retry_delay = random.uniform(0.5, 1.5) * (2 ** attempt) # Exponential backoff with jitter
            logger.info(f"Retrying Redis operation '{operation_name}' in {retry_delay:.2f} seconds...")
            await asyncio.sleep(retry_delay)

            # Force reconnection attempt on next loop
            global _redis_client
            await _cleanup_client()
            redis_client = await get_redis_client()
            if not redis_client:
                 logger.error(f"Failed to re-establish Redis connection during retry for '{operation_name}'. Aborting.")
                 return None
                 
        except Exception as e:
            logger.error(f"Unexpected Redis error during operation '{operation_name}': {str(e)}", exc_info=True)
            return None

# --- API Key Cache Functions ---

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
