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
from app.utility.async_resource_manager import (
    get_resource_tracker, get_shutdown_manager, TimeoutManager
)

logger = logging.getLogger("rate_limiter.redis")

# Global Redis client
_redis_client: Optional[redis.Redis] = None
_connection_attempts = 0
_max_retry_delay = 30  # Maximum backoff in seconds
_connection_error = False  # Flag to track persistent connection issues
_skip_redis = False  # Flag to skip Redis operations entirely
_redis_client_lock = asyncio.Lock()  # Lock for thread-safe singleton initialization
_last_health_check_time = 0.0  # Track last health check time for time-based validation
_HEALTH_CHECK_INTERVAL = 30.0  # Check health every 30 seconds (time-based)
_HEALTH_CHECK_FREQUENCY = 10  # Check health every 10th attempt (frequency-based)

# Circuit breaker state tracking
_circuit_breaker_failures = 0
_circuit_breaker_last_failure_time = 0.0
_circuit_breaker_state = "closed"  # closed, open, half_open
CIRCUIT_BREAKER_FAILURE_THRESHOLD = 5  # Open circuit after 5 consecutive failures
CIRCUIT_BREAKER_RECOVERY_TIMEOUT = 60  # Try recovery after 60 seconds

async def get_redis_client() -> Optional[redis.Redis]:
    """Get or create Redis client with connection pooling for Google Cloud Redis."""
    global _redis_client, _connection_attempts, _connection_error, _skip_redis
    
    # **OPTIMIZATION 1: Fast fail if Redis operations should be skipped**
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping connection.")
        return None
    
    # Check if Redis is disabled in configuration
    if not REDIS_ENABLED:
        logger.info("Redis is disabled via configuration. Skipping connection.")
        _skip_redis = True
        return None
    
    # If we've had persistent connection issues, fail fast but only in development
    # In production (Cloud Run), we'll keep trying occasionally but with longer timeouts
    from app.config import IS_CLOUD_RUN
    if _connection_error and _connection_attempts > (10 if IS_CLOUD_RUN else 5):
        logger.warning("Skipping Redis connection attempt due to persistent connection issues")
        _skip_redis = True  # Stop trying Redis for this session
        return None
    
    if _redis_client is not None:
        # **IMPROVED: Health check frequency increased from every 100th to every 10th attempt**
        # Also check time-based (every 30 seconds) to catch stale connections faster
        global _last_health_check_time
        current_time = time.time()
        should_check_health = (
            (_connection_attempts > 0 and _connection_attempts % _HEALTH_CHECK_FREQUENCY == 0) or
            (current_time - _last_health_check_time > _HEALTH_CHECK_INTERVAL)
        )
        
        if should_check_health:
            try:
                is_connected = await _check_redis_health(_redis_client)
                _last_health_check_time = current_time
                if is_connected:
                    return _redis_client
                else:
                    logger.warning("Existing Redis client failed health check, creating new connection")
                    try:
                        await _cleanup_client()
                    except Exception as cleanup_error:
                        logger.error(f"Error during cleanup after health check failure: {cleanup_error}")
            except Exception as e:
                logger.warning(f"Error checking Redis health: {str(e)}. Reconnecting...")
                try:
                    await _cleanup_client()
                except Exception as cleanup_error:
                    logger.error(f"Error during cleanup after health check exception: {cleanup_error}")
        else:
            # Quick validation before return (non-blocking ping with short timeout)
            try:
                if await asyncio.wait_for(_redis_client.ping(), timeout=0.1):
                    return _redis_client
            except Exception:
                # Quick ping failed, fall through to health check or reconnect
                pass
    
    # Skip connection if host is not configured
    if not REDIS_HOST:
        logger.info("Redis host not configured. Skipping connection attempt.")
        _connection_error = True
        _skip_redis = True
        return None
    
    # **CRITICAL: Thread-safe singleton initialization with lock**
    async with _redis_client_lock:
        # Double-check after acquiring lock (another thread may have created it)
        if _redis_client is not None:
            return _redis_client
        
        # Convert port to integer
        redis_port = int(REDIS_PORT) if REDIS_PORT else 6379
        
        # In Cloud Run, use longer timeouts for more reliability through VPC connectors
        effective_timeout = REDIS_TIMEOUT * 2 if IS_CLOUD_RUN else REDIS_TIMEOUT
        
        logger.info(f"Attempting to connect to Google Cloud Redis at {REDIS_HOST}:{redis_port} via VPC (Attempt: {_connection_attempts + 1})")
        
        try:
            # **OPTIMIZATION: Use shorter timeouts for faster operation**
            connection_timeout = min(effective_timeout, 1.0)  # 1 second for connection (was 3s)
            
            # Create Redis client with optimized configuration for Google Cloud Run
            # Use TCP keepalive for better connection stability in Cloud Run
            connection_pool = redis.ConnectionPool(
                host=REDIS_HOST,
                port=redis_port,
                socket_timeout=1.5,  # Optimized for fast operations (was 2.0s)
                socket_connect_timeout=connection_timeout,
                socket_keepalive=True,
                retry_on_timeout=True,
                max_connections=REDIS_MAX_CONNECTIONS,
                health_check_interval=300  # 5 minutes (was 60s) - much less frequent
            )
            
            # Create Redis client with simpler configuration that works across Redis versions
            _redis_client = redis.Redis(
                connection_pool=connection_pool,
                decode_responses=True,
                auto_close_connection_pool=True
            )
            
            # Test the connection with timeout
            try:
                # **OPTIMIZATION: Faster ping timeout for quicker failure detection**
                ping_timeout = 1.0  # Reduced from 4.0 seconds
                await asyncio.wait_for(_redis_client.ping(), timeout=ping_timeout)
                _connection_attempts = 0  # Reset attempts on success
                _connection_error = False  # Reset error flag
                logger.info(f"✅ Successfully connected and pinged Google Cloud Redis at {REDIS_HOST}:{redis_port}")
                return _redis_client
            except asyncio.TimeoutError:
                logger.error(f"❌ Redis connection successful, but ping timed out after {ping_timeout} seconds.")
                _connection_error = True
                await _cleanup_client()
                raise TimeoutError("Redis ping timed out")
            
        except Exception as e:
            _connection_attempts += 1
            _connection_error = True
            
            # **OPTIMIZATION 4: Implement progressive backoff with longer delays**
            backoff = min(_max_retry_delay, 3 ** _connection_attempts)  # Use 3^n instead of 2^n for longer delays
            logger.error(f"❌ Failed to connect to Google Cloud Redis (attempt {_connection_attempts}): {str(e)}")
            
            # Stop trying Redis after a certain number of failures to avoid wasting resources
            if _connection_attempts >= (8 if IS_CLOUD_RUN else 4):
                logger.error(f"Giving up on Redis after {_connection_attempts} attempts. Disabling Redis for this session.")
                _skip_redis = True
            else:
                logger.info(f"Retrying connection in {backoff} seconds...")
                await asyncio.sleep(backoff)
            
            await _cleanup_client()
            return None

async def _check_redis_health(client: redis.Redis) -> bool:
    """Check if Redis client is healthy by performing a lightweight operation
    
    Args:
        client: Redis client to check
        
    Returns:
        bool: True if client is healthy, False otherwise
    """
    try:
        # **IMPROVED: Increase timeout for VPC connections (Cloud Run)**
        # VPC connections may take longer, so use 1.0s for Cloud Run, 0.3s for local
        from app.config import IS_CLOUD_RUN
        health_check_timeout = 1.0 if IS_CLOUD_RUN else 0.3
        result = await asyncio.wait_for(client.ping(), timeout=health_check_timeout)
        return result
    except (redis.RedisError, ConnectionError, TimeoutError, asyncio.TimeoutError) as e:
        logger.warning(f"Redis health check failed: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error during Redis health check: {str(e)}", exc_info=True)
        return False

async def _cleanup_client():
    """Clean up the Redis client instance (thread-safe)."""
    global _redis_client
    async with _redis_client_lock:
        if _redis_client:
            try:
                # Close client (this should close the pool if auto_close_connection_pool=True)
                await _redis_client.close()
                
                # Explicitly close pool if it exists
                if hasattr(_redis_client, 'connection_pool') and _redis_client.connection_pool:
                    await _redis_client.connection_pool.disconnect()
            except Exception as e:
                logger.warning(f"Error while cleaning up Redis client: {str(e)}")
            finally:
                _redis_client = None

async def close_redis_client():
    """Close the Redis client connection pool."""
    global _redis_client, _connection_error, _skip_redis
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
            _skip_redis = False  # Reset skip flag for potential future use

async def _check_circuit_breaker() -> bool:
    """Check if circuit breaker allows operation.
    
    Returns:
        bool: True if operation is allowed, False if circuit is open
    """
    global _circuit_breaker_state, _circuit_breaker_failures, _circuit_breaker_last_failure_time
    
    current_time = time.time()
    
    if _circuit_breaker_state == "closed":
        return True
    
    elif _circuit_breaker_state == "open":
        # Check if recovery timeout has passed
        if current_time - _circuit_breaker_last_failure_time > CIRCUIT_BREAKER_RECOVERY_TIMEOUT:
            _circuit_breaker_state = "half_open"
            logger.info("[CIRCUIT_BREAKER] Transitioning to half_open state - attempting recovery")
            return True
        else:
            logger.debug("[CIRCUIT_BREAKER] Circuit breaker is open, blocking operation")
            return False
    
    elif _circuit_breaker_state == "half_open":
        return True  # Allow one attempt
    
    return False

async def _record_circuit_breaker_success():
    """Record successful operation for circuit breaker."""
    global _circuit_breaker_state, _circuit_breaker_failures
    _circuit_breaker_failures = 0
    if _circuit_breaker_state == "half_open":
        _circuit_breaker_state = "closed"
        logger.info("[CIRCUIT_BREAKER] Transitioning to closed state (recovered)")

async def _record_circuit_breaker_failure():
    """Record failed operation for circuit breaker."""
    global _circuit_breaker_state, _circuit_breaker_failures, _circuit_breaker_last_failure_time
    _circuit_breaker_failures += 1
    _circuit_breaker_last_failure_time = time.time()
    
    if _circuit_breaker_failures >= CIRCUIT_BREAKER_FAILURE_THRESHOLD:
        _circuit_breaker_state = "open"
        logger.warning(f"[CIRCUIT_BREAKER] Circuit breaker opened after {_circuit_breaker_failures} failures")
    elif _circuit_breaker_state == "half_open":
        _circuit_breaker_state = "open"
        logger.warning("[CIRCUIT_BREAKER] Circuit breaker reopened after half_open failure")

async def execute_with_retry(operation: Callable[[redis.Redis], Awaitable[Any]], client: Optional[redis.Redis] = None, max_retries: int = None) -> Any:
    """Execute a Redis operation with retry logic and circuit breaker pattern.
    
    Args:
        operation: Async function that takes a Redis client and returns a value
        client: Optional redis client to use (will get a new one if None)
        max_retries: Maximum number of retry attempts, defaults to REDIS_RETRY_LIMIT
        
    Returns:
        The result of the operation or None if all retries fail
    """
    # **OPTIMIZATION 6: Fast fail if Redis is disabled**
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping operation.")
        return None
    
    # Check circuit breaker state before executing operation
    if not await _check_circuit_breaker():
        logger.debug("Circuit breaker is open, skipping Redis operation")
        return None
    
    # Use configured retry limit if not provided, but reduce it for faster failure
    if max_retries is None:
        max_retries = min(REDIS_RETRY_LIMIT, 2)  # Reduce default retries from 3 to 2
        
    # Use provided client or get a new one
    redis_client = client or await get_redis_client()
    if not redis_client:
        await _record_circuit_breaker_failure()
        logger.error("Cannot execute Redis operation: client is not available.")
        return None
        
    operation_name = getattr(operation, '__name__', 'unknown_operation')
    logger.debug(f"Attempting Redis operation: {operation_name}")

    for attempt in range(max_retries):
        try:
            # **OPTIMIZATION: Differentiate timeout by operation type**
            # GET operations: 1s (fast reads)
            # SET operations: 2s (writes can be slower)
            timeout = 1.0 if max_retries <= 2 else 2.0  # Fast for simple ops
            result = await asyncio.wait_for(operation(redis_client), timeout=timeout)
            logger.debug(f"Redis operation '{operation_name}' succeeded on attempt {attempt + 1}.")
            # Record success for circuit breaker
            await _record_circuit_breaker_success()
            return result
        except asyncio.TimeoutError:
            logger.warning(f"Redis operation '{operation_name}' timed out on attempt {attempt + 1}")
            if attempt == max_retries - 1:
                logger.error(f"Redis operation '{operation_name}' failed permanently after {max_retries} attempts due to timeout")
                await _record_circuit_breaker_failure()
                return None
        except (redis.ConnectionError, redis.TimeoutError) as e:
            logger.warning(f"Redis operation '{operation_name}' failed on attempt {attempt + 1} due to {type(e).__name__}: {str(e)}")
            if attempt == max_retries - 1:
                logger.error(f"Redis operation '{operation_name}' failed permanently after {max_retries} attempts: {str(e)}")
                await _record_circuit_breaker_failure()
                return None
            
            # Use shorter retry delay for faster recovery
            retry_delay = random.uniform(0.1, 0.5) * (1.5 ** attempt) # Reduced delay and factor
            logger.info(f"Retrying Redis operation '{operation_name}' in {retry_delay:.2f} seconds...")
            await asyncio.sleep(retry_delay)

            # Force reconnection attempt on next loop
            # Cleanup is now protected by lock in _cleanup_client()
            await _cleanup_client()
            redis_client = await get_redis_client()
            if not redis_client:
                 logger.error(f"Failed to re-establish Redis connection during retry for '{operation_name}'. Aborting.")
                 await _record_circuit_breaker_failure()
                 return None
                 
        except Exception as e:
            logger.error(f"Unexpected Redis error during operation '{operation_name}': {str(e)}", exc_info=True)
            await _record_circuit_breaker_failure()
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
    # **OPTIMIZATION 8: Fast fail if Redis is disabled**
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping API key storage.")
        return False
        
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
    # **OPTIMIZATION 9: Fast fail if Redis is disabled**
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping API key retrieval.")
        return {}
        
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
