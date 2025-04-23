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
        return _redis_client
        
    # Use configuration from config.py
    redis_host = REDIS_HOST
    redis_port = int(REDIS_PORT) if REDIS_PORT else 6379
    
    logger.info(f"Connecting to Google Cloud Redis at {redis_host}:{redis_port} via VPC")
    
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
            ssl=True,
            ssl_cert_reqs="none"  # Google Cloud Redis uses VPC-level security
        )
        
        # Test the connection with timeout
        try:
            await asyncio.wait_for(_redis_client.ping(), timeout=5.0)
            _connection_attempts = 0  # Reset attempts on success
            logger.info("✅ Successfully connected to Google Cloud Redis")
            return _redis_client
        except asyncio.TimeoutError:
            raise TimeoutError("Redis ping timed out")
            
    except Exception as e:
        _connection_attempts += 1
        backoff = min(_max_retry_delay, 2 ** _connection_attempts)  # Exponential backoff
        logger.error(f"Failed to connect to Google Cloud Redis (attempt {_connection_attempts}): {str(e)}")
        logger.info(f"Will retry in {backoff} seconds")
        await asyncio.sleep(backoff)
        return None

async def close_redis_client():
    """Close the Redis client connection pool."""
    global _redis_client
    if _redis_client:
        try:
            await _redis_client.close()
            logger.info("Redis connection closed")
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
        return None
        
    for attempt in range(max_retries):
        try:
            return await operation(client)
        except (redis.ConnectionError, redis.TimeoutError) as e:
            if attempt == max_retries - 1:
                logger.error(f"Redis operation failed after {max_retries} attempts: {str(e)}")
                return None
            logger.warning(f"Redis operation failed (attempt {attempt + 1}), retrying: {str(e)}")
            # Force reconnection on next attempt
            global _redis_client
            _redis_client = None
            client = await get_redis_client()
            if not client:
                return None
        except Exception as e:
            logger.error(f"Unexpected Redis error: {str(e)}")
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
    async def _store_operation(client):
        # Convert dict to JSON string
        api_key_json = json.dumps(api_key_data)
        
        # Store in Redis
        key = f"apikey:{api_key}"
        if expiry_seconds:
            await client.setex(key, expiry_seconds, api_key_json)
        else:
            await client.set(key, api_key_json)
            
        logger.debug(f"Stored API key in Redis: {api_key[:8]}")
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
    async def _get_operation(client):
        # Get from Redis
        key = f"apikey:{api_key}"
        api_key_json = await client.get(key)
        
        if not api_key_json:
            return {}
            
        # Parse JSON
        return json.loads(api_key_json)
    
    result = await execute_with_retry(_get_operation)
    return result or {}
