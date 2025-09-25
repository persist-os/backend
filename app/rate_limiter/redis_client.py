"""
Redis client module for rate limiting with connection pooling and resilience for Google Cloud Redis.

This module provides comprehensive Redis caching functionality including:
- Rate limiting and API key caching (existing functionality)
- Semantic caching for agent responses using conversation content hashing
- Evolution state caching for project fingerprint development
- Agent memory caching for cross-session context
- Conversation state caching for incremental processing
- Cache invalidation strategies for conversation updates

Usage Examples:

1. Agent Response Caching:
   ```python
   from app.rate_limiter.redis_client import cache_agent_response, get_cached_agent_response, generate_conversation_hash
   
   # Generate conversation hash for semantic caching
   conversation = [{"role": "user", "content": "What is the project about?"}]
   conv_hash = generate_conversation_hash(conversation)
   
   # Cache agent response
   response_data = {"analysis": "This is a web development project", "confidence": 0.95}
   await cache_agent_response("project_analyzer", conv_hash, response_data)
   
   # Retrieve cached response
   cached_response = await get_cached_agent_response("project_analyzer", conv_hash)
   
   # Or use the convenience function for get-or-cache pattern
   async def generate_response():
       return {"analysis": "This is a web development project", "confidence": 0.95}
   
   response = await get_or_cache_agent_response("project_analyzer", conversation, generate_response)
   ```

2. Evolution State Caching:
   ```python
   from app.rate_limiter.redis_client import cache_evolution_state, get_cached_evolution_state
   
   # Cache evolution state
   evolution_data = {
       "current_fingerprint": {"technologies": ["React", "Node.js"]},
       "evolution_history": ["initial_analysis", "tech_stack_identified"],
       "confidence_score": 0.8
   }
   await cache_evolution_state("project_123", evolution_data)
   
   # Retrieve cached state
   cached_state = await get_cached_evolution_state("project_123")
   ```

3. Agent Memory Caching:
   ```python
   from app.rate_limiter.redis_client import cache_agent_memory, get_cached_agent_memory
   
   # Cache agent memory
   memory_data = {
       "previous_analyses": ["project_type", "tech_stack"],
       "learned_patterns": ["web_app_patterns"],
       "context": "user_prefers_modern_frameworks"
   }
   await cache_agent_memory("project_analyzer", "session_456", memory_data)
   
   # Retrieve cached memory
   cached_memory = await get_cached_agent_memory("project_analyzer", "session_456")
   ```

4. Cache Invalidation:
   ```python
   from app.rate_limiter.redis_client import invalidate_agent_responses, invalidate_evolution_state
   
   # Invalidate specific agent responses
   await invalidate_agent_responses("project_analyzer", conv_hash)
   
   # Invalidate all responses for an agent
   await invalidate_agent_responses("project_analyzer")
   
   # Invalidate evolution state for a project
   await invalidate_evolution_state("project_123")
   ```

5. Cache Metrics:
   ```python
   from app.rate_limiter.redis_client import get_semantic_cache_metrics
   
   # Get cache metrics
   metrics = await get_semantic_cache_metrics()
   print(f"Agent responses cached: {metrics['cache_metrics']['agent_response']['count']}")
   print(f"Evolution states cached: {metrics['cache_metrics']['evolution_state']['count']}")
   ```

Cache TTL Configuration:
- Agent Response Cache: 5 minutes (300 seconds)
- Evolution State Cache: 10 minutes (600 seconds)  
- Agent Memory Cache: 30 minutes (1800 seconds)
- Conversation State Cache: 15 minutes (900 seconds)

All cache operations include automatic retry logic, error handling, and graceful degradation
when Redis is unavailable. The system maintains backward compatibility with existing
rate limiting functionality.
"""
import os
import logging
import json
import time
import random
import hashlib
from typing import Optional, Dict, Any, Callable, Awaitable, List, Union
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

# Cache configuration constants
AGENT_RESPONSE_CACHE_TTL = 300  # 5 minutes TTL for agent responses
EVOLUTION_STATE_CACHE_TTL = 600  # 10 minutes TTL for evolution state
AGENT_MEMORY_CACHE_TTL = 1800  # 30 minutes TTL for agent memory
CONVERSATION_CACHE_TTL = 900  # 15 minutes TTL for conversation state

# Cache key prefixes
AGENT_RESPONSE_PREFIX = "agent_response"
EVOLUTION_STATE_PREFIX = "evolution_state"
AGENT_MEMORY_PREFIX = "agent_memory"
CONVERSATION_STATE_PREFIX = "conversation_state"

# Global Redis client
_redis_client: Optional[redis.Redis] = None
_connection_attempts = 0
_max_retry_delay = 30  # Maximum backoff in seconds
_connection_error = False  # Flag to track persistent connection issues
_skip_redis = False  # Flag to skip Redis operations entirely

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
        # **OPTIMIZATION 2: Reduce health check frequency - only check every 10th attempt**
        try:
            if _connection_attempts > 0 and _connection_attempts % 10 == 0:  # Check less frequently
                is_connected = await _check_redis_health(_redis_client)
                if is_connected:
                    return _redis_client
                else:
                    logger.warning("Existing Redis client failed health check, creating new connection")
                    await _cleanup_client()
            else:
                return _redis_client
        except Exception as e:
            logger.warning(f"Error checking Redis health: {str(e)}. Reconnecting...")
            await _cleanup_client()
        
    # Skip connection if host is not configured
    if not REDIS_HOST:
        logger.info("Redis host not configured. Skipping connection attempt.")
        _connection_error = True
        _skip_redis = True
        return None
    
    # Convert port to integer
    redis_port = int(REDIS_PORT) if REDIS_PORT else 6379
    
    # In Cloud Run, use longer timeouts for more reliability through VPC connectors
    effective_timeout = REDIS_TIMEOUT * 2 if IS_CLOUD_RUN else REDIS_TIMEOUT
    
    logger.info(f"Attempting to connect to Google Cloud Redis at {REDIS_HOST}:{redis_port} via VPC (Attempt: {_connection_attempts + 1})")
    
    try:
        # **OPTIMIZATION 3: Use shorter connection timeout for faster failure detection**
        connection_timeout = min(effective_timeout, 3.0)  # Cap connection timeout at 3 seconds
        
        # Create Redis client with optimized configuration for Google Cloud Run
        # Use TCP keepalive for better connection stability in Cloud Run
        connection_pool = redis.ConnectionPool(
            host=REDIS_HOST,
            port=redis_port,
            socket_timeout=effective_timeout,
            socket_connect_timeout=connection_timeout,
            socket_keepalive=True,
            retry_on_timeout=True,
            max_connections=REDIS_MAX_CONNECTIONS,
            health_check_interval=60  # Increased from 30 to reduce health check frequency
        )
        
        # Create Redis client with simpler configuration that works across Redis versions
        _redis_client = redis.Redis(
            connection_pool=connection_pool,
            decode_responses=True,
            auto_close_connection_pool=True
        )
        
        # Test the connection with timeout
        try:
            # Use shorter timeout for ping to fail fast
            ping_timeout = min(effective_timeout * 1.5, 4.0)  # Cap ping timeout at 4 seconds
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
        # **OPTIMIZATION 5: Use shorter timeout for health checks to avoid blocking**
        result = await asyncio.wait_for(client.ping(), timeout=0.5)  # Reduced from 1.0 to 0.5
        return result
    except (redis.RedisError, ConnectionError, TimeoutError, asyncio.TimeoutError) as e:
        logger.warning(f"Redis health check failed: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error during Redis health check: {str(e)}", exc_info=True)
        return False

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

async def execute_with_retry(operation: Callable[[redis.Redis], Awaitable[Any]], client: Optional[redis.Redis] = None, max_retries: int = None) -> Any:
    """Execute a Redis operation with retry logic.
    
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
    
    # Use configured retry limit if not provided, but reduce it for faster failure
    if max_retries is None:
        max_retries = min(REDIS_RETRY_LIMIT, 2)  # Reduce default retries from 3 to 2
        
    # Use provided client or get a new one
    redis_client = client or await get_redis_client()
    if not redis_client:
        logger.error("Cannot execute Redis operation: client is not available.")
        return None
        
    operation_name = getattr(operation, '__name__', 'unknown_operation')
    logger.debug(f"Attempting Redis operation: {operation_name}")

    for attempt in range(max_retries):
        try:
            # **OPTIMIZATION 7: Add timeout to Redis operations to prevent hanging**
            result = await asyncio.wait_for(operation(redis_client), timeout=5.0)
            logger.debug(f"Redis operation '{operation_name}' succeeded on attempt {attempt + 1}.")
            return result
        except asyncio.TimeoutError:
            logger.warning(f"Redis operation '{operation_name}' timed out on attempt {attempt + 1}")
            if attempt == max_retries - 1:
                logger.error(f"Redis operation '{operation_name}' failed permanently after {max_retries} attempts due to timeout")
                return None
        except (redis.ConnectionError, redis.TimeoutError) as e:
            logger.warning(f"Redis operation '{operation_name}' failed on attempt {attempt + 1} due to {type(e).__name__}: {str(e)}")
            if attempt == max_retries - 1:
                logger.error(f"Redis operation '{operation_name}' failed permanently after {max_retries} attempts: {str(e)}")
                return None
            
            # Use shorter retry delay for faster recovery
            retry_delay = random.uniform(0.1, 0.5) * (1.5 ** attempt) # Reduced delay and factor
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

# --- Semantic Caching Utility Functions ---

def generate_conversation_hash(conversation_content: Union[str, List[Dict[str, Any]]]) -> str:
    """Generate a semantic hash for conversation content.
    
    Args:
        conversation_content: String or list of message dictionaries
        
    Returns:
        str: SHA-256 hash of the conversation content
    """
    if isinstance(conversation_content, str):
        content_str = conversation_content
    elif isinstance(conversation_content, list):
        # Extract text content from message list for consistent hashing
        content_parts = []
        for msg in conversation_content:
            if isinstance(msg, dict):
                # Include role and content for semantic similarity
                role = msg.get('role', '')
                content = msg.get('content', '')
                content_parts.append(f"{role}:{content}")
            else:
                content_parts.append(str(msg))
        content_str = "|".join(content_parts)
    else:
        content_str = str(conversation_content)
    
    # Normalize content for consistent hashing
    normalized_content = content_str.lower().strip()
    return hashlib.sha256(normalized_content.encode('utf-8')).hexdigest()[:16]

def _create_cache_key(prefix: str, identifier: str, conversation_hash: str = None) -> str:
    """Create a standardized cache key.
    
    Args:
        prefix: Cache key prefix
        identifier: Unique identifier (user_id, project_id, etc.)
        conversation_hash: Optional conversation hash for semantic caching
        
    Returns:
        str: Formatted cache key
    """
    if conversation_hash:
        return f"{prefix}:{identifier}:{conversation_hash}"
    return f"{prefix}:{identifier}"

async def _store_cache_entry(key: str, data: Dict[str, Any], ttl: int) -> bool:
    """Store a cache entry with TTL.
    
    Args:
        key: Cache key
        data: Data to store
        ttl: Time to live in seconds
        
    Returns:
        bool: True if successfully stored, False otherwise
    """
    async def _store_operation(client):
        cache_entry = {
            "data": data,
            "timestamp": time.time(),
            "ttl": ttl
        }
        
        cache_json = json.dumps(cache_entry, default=str)
        await client.setex(key, ttl, cache_json)
        logger.debug(f"Stored cache entry '{key}' with TTL {ttl}s")
        return True
    
    result = await execute_with_retry(_store_operation)
    return bool(result)

async def _get_cache_entry(key: str) -> Optional[Dict[str, Any]]:
    """Retrieve a cache entry.
    
    Args:
        key: Cache key
        
    Returns:
        dict: Cache data or None if not found/expired
    """
    async def _get_operation(client):
        cached_json = await client.get(key)
        if not cached_json:
            return None
            
        try:
            cache_entry = json.loads(cached_json)
            # Check if cache is still valid
            current_time = time.time()
            cache_timestamp = cache_entry.get("timestamp", 0)
            cache_ttl = cache_entry.get("ttl", 0)
            
            if current_time - cache_timestamp > cache_ttl:
                # Cache expired, remove it
                await client.delete(key)
                logger.debug(f"Expired cache entry '{key}' removed")
                return None
                
            logger.debug(f"Cache hit for key '{key}'")
            return cache_entry["data"]
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Invalid cache data for key '{key}': {e}")
            await client.delete(key)  # Clean up corrupted cache
            return None
    
    result = await execute_with_retry(_get_operation)
    return result

# --- Agent Response Cache Functions ---

async def cache_agent_response(
    agent_id: str, 
    conversation_hash: str, 
    response_data: Dict[str, Any],
    ttl: int = None
) -> bool:
    """Cache agent response using conversation semantic hash.
    
    Args:
        agent_id: Unique identifier for the agent
        conversation_hash: Semantic hash of the conversation
        response_data: Agent response data to cache
        ttl: Optional TTL override (defaults to AGENT_RESPONSE_CACHE_TTL)
        
    Returns:
        bool: True if successfully cached, False otherwise
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping agent response cache.")
        return False
        
    ttl = ttl or AGENT_RESPONSE_CACHE_TTL
    cache_key = _create_cache_key(AGENT_RESPONSE_PREFIX, agent_id, conversation_hash)
    
    logger.debug(f"Caching agent response for agent '{agent_id}' with conversation hash '{conversation_hash[:8]}...'")
    return await _store_cache_entry(cache_key, response_data, ttl)

async def get_cached_agent_response(
    agent_id: str, 
    conversation_hash: str
) -> Optional[Dict[str, Any]]:
    """Retrieve cached agent response using conversation semantic hash.
    
    Args:
        agent_id: Unique identifier for the agent
        conversation_hash: Semantic hash of the conversation
        
    Returns:
        dict: Cached response data or None if not found/expired
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping agent response retrieval.")
        return None
        
    cache_key = _create_cache_key(AGENT_RESPONSE_PREFIX, agent_id, conversation_hash)
    
    logger.debug(f"Retrieving cached agent response for agent '{agent_id}' with conversation hash '{conversation_hash[:8]}...'")
    return await _get_cache_entry(cache_key)

async def get_or_cache_agent_response(
    agent_id: str,
    conversation_content: Union[str, List[Dict[str, Any]]],
    response_generator: Callable[[], Awaitable[Dict[str, Any]]],
    ttl: int = None
) -> Dict[str, Any]:
    """Get cached agent response or generate and cache new response.
    
    This is a convenience function that combines caching and retrieval for agent responses.
    It first checks the cache, and if no cached response exists, calls the response generator
    function and caches the result.
    
    Args:
        agent_id: Unique identifier for the agent
        conversation_content: Conversation content to generate hash from
        response_generator: Async function that generates the agent response
        ttl: Optional TTL override (defaults to AGENT_RESPONSE_CACHE_TTL)
        
    Returns:
        dict: Agent response data (either cached or newly generated)
    """
    # Generate conversation hash
    conversation_hash = generate_conversation_hash(conversation_content)
    
    # Try to get cached response first
    cached_response = await get_cached_agent_response(agent_id, conversation_hash)
    if cached_response is not None:
        logger.debug(f"Using cached response for agent '{agent_id}' with conversation hash '{conversation_hash[:8]}...'")
        return cached_response
    
    # Generate new response
    logger.debug(f"Generating new response for agent '{agent_id}' with conversation hash '{conversation_hash[:8]}...'")
    response_data = await response_generator()
    
    # Cache the new response
    await cache_agent_response(agent_id, conversation_hash, response_data, ttl)
    
    return response_data

# --- Evolution State Cache Functions ---

async def cache_evolution_state(
    project_id: str,
    evolution_data: Dict[str, Any],
    ttl: int = None
) -> bool:
    """Cache fingerprint evolution state for a project.
    
    Args:
        project_id: Unique identifier for the project
        evolution_data: Evolution state data to cache
        ttl: Optional TTL override (defaults to EVOLUTION_STATE_CACHE_TTL)
        
    Returns:
        bool: True if successfully cached, False otherwise
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping evolution state cache.")
        return False
        
    ttl = ttl or EVOLUTION_STATE_CACHE_TTL
    cache_key = _create_cache_key(EVOLUTION_STATE_PREFIX, project_id)
    
    logger.debug(f"Caching evolution state for project '{project_id}'")
    return await _store_cache_entry(cache_key, evolution_data, ttl)

async def get_cached_evolution_state(project_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve cached evolution state for a project.
    
    Args:
        project_id: Unique identifier for the project
        
    Returns:
        dict: Cached evolution state or None if not found/expired
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping evolution state retrieval.")
        return None
        
    cache_key = _create_cache_key(EVOLUTION_STATE_PREFIX, project_id)
    
    logger.debug(f"Retrieving cached evolution state for project '{project_id}'")
    return await _get_cache_entry(cache_key)

# --- Agent Memory Cache Functions ---

async def cache_agent_memory(
    agent_id: str,
    session_id: str,
    memory_data: Dict[str, Any],
    ttl: int = None
) -> bool:
    """Cache agent memory for cross-session context.
    
    Args:
        agent_id: Unique identifier for the agent
        session_id: Session identifier
        memory_data: Memory data to cache
        ttl: Optional TTL override (defaults to AGENT_MEMORY_CACHE_TTL)
        
    Returns:
        bool: True if successfully cached, False otherwise
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping agent memory cache.")
        return False
        
    ttl = ttl or AGENT_MEMORY_CACHE_TTL
    cache_key = _create_cache_key(AGENT_MEMORY_PREFIX, f"{agent_id}:{session_id}")
    
    logger.debug(f"Caching agent memory for agent '{agent_id}' session '{session_id}'")
    return await _store_cache_entry(cache_key, memory_data, ttl)

async def get_cached_agent_memory(
    agent_id: str,
    session_id: str
) -> Optional[Dict[str, Any]]:
    """Retrieve cached agent memory for cross-session context.
    
    Args:
        agent_id: Unique identifier for the agent
        session_id: Session identifier
        
    Returns:
        dict: Cached memory data or None if not found/expired
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping agent memory retrieval.")
        return None
        
    cache_key = _create_cache_key(AGENT_MEMORY_PREFIX, f"{agent_id}:{session_id}")
    
    logger.debug(f"Retrieving cached agent memory for agent '{agent_id}' session '{session_id}'")
    return await _get_cache_entry(cache_key)

# --- Conversation State Cache Functions ---

async def cache_conversation_state(
    conversation_id: str,
    conversation_data: Dict[str, Any],
    ttl: int = None
) -> bool:
    """Cache conversation state for incremental processing.
    
    Args:
        conversation_id: Unique identifier for the conversation
        conversation_data: Conversation state data to cache
        ttl: Optional TTL override (defaults to CONVERSATION_CACHE_TTL)
        
    Returns:
        bool: True if successfully cached, False otherwise
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping conversation state cache.")
        return False
        
    ttl = ttl or CONVERSATION_CACHE_TTL
    cache_key = _create_cache_key(CONVERSATION_STATE_PREFIX, conversation_id)
    
    logger.debug(f"Caching conversation state for conversation '{conversation_id}'")
    return await _store_cache_entry(cache_key, conversation_data, ttl)

async def get_cached_conversation_state(conversation_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve cached conversation state.
    
    Args:
        conversation_id: Unique identifier for the conversation
        
    Returns:
        dict: Cached conversation state or None if not found/expired
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping conversation state retrieval.")
        return None
        
    cache_key = _create_cache_key(CONVERSATION_STATE_PREFIX, conversation_id)
    
    logger.debug(f"Retrieving cached conversation state for conversation '{conversation_id}'")
    return await _get_cache_entry(cache_key)

# --- Cache Invalidation Functions ---

async def invalidate_agent_responses(agent_id: str = None, conversation_hash: str = None) -> int:
    """Invalidate agent response cache entries.
    
    Args:
        agent_id: Optional agent ID to invalidate (if None, invalidates all)
        conversation_hash: Optional conversation hash to invalidate specific responses
        
    Returns:
        int: Number of cache entries invalidated
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping cache invalidation.")
        return 0
        
    async def _invalidate_operation(client):
        if agent_id and conversation_hash:
            # Invalidate specific agent response
            cache_key = _create_cache_key(AGENT_RESPONSE_PREFIX, agent_id, conversation_hash)
            result = await client.delete(cache_key)
            return 1 if result else 0
        elif agent_id:
            # Invalidate all responses for an agent
            pattern = f"{AGENT_RESPONSE_PREFIX}:{agent_id}:*"
            keys = await client.keys(pattern)
            if keys:
                return await client.delete(*keys)
            return 0
        else:
            # Invalidate all agent responses
            pattern = f"{AGENT_RESPONSE_PREFIX}:*"
            keys = await client.keys(pattern)
            if keys:
                return await client.delete(*keys)
            return 0
    
    result = await execute_with_retry(_invalidate_operation)
    invalidated_count = result or 0
    
    if agent_id:
        logger.info(f"Invalidated {invalidated_count} agent response cache entries for agent '{agent_id}'")
    else:
        logger.info(f"Invalidated {invalidated_count} agent response cache entries")
    
    return invalidated_count

async def invalidate_evolution_state(project_id: str = None) -> int:
    """Invalidate evolution state cache entries.
    
    Args:
        project_id: Optional project ID to invalidate (if None, invalidates all)
        
    Returns:
        int: Number of cache entries invalidated
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping cache invalidation.")
        return 0
        
    async def _invalidate_operation(client):
        if project_id:
            # Invalidate specific project evolution state
            cache_key = _create_cache_key(EVOLUTION_STATE_PREFIX, project_id)
            result = await client.delete(cache_key)
            return 1 if result else 0
        else:
            # Invalidate all evolution state entries
            pattern = f"{EVOLUTION_STATE_PREFIX}:*"
            keys = await client.keys(pattern)
            if keys:
                return await client.delete(*keys)
            return 0
    
    result = await execute_with_retry(_invalidate_operation)
    invalidated_count = result or 0
    
    if project_id:
        logger.info(f"Invalidated evolution state cache for project '{project_id}'")
    else:
        logger.info(f"Invalidated {invalidated_count} evolution state cache entries")
    
    return invalidated_count

async def invalidate_conversation_cache(conversation_id: str = None) -> int:
    """Invalidate conversation-related cache entries.
    
    Args:
        conversation_id: Optional conversation ID to invalidate (if None, invalidates all)
        
    Returns:
        int: Number of cache entries invalidated
    """
    if _skip_redis:
        logger.debug("Redis operations are disabled. Skipping cache invalidation.")
        return 0
        
    async def _invalidate_operation(client):
        if conversation_id:
            # Invalidate specific conversation state
            cache_key = _create_cache_key(CONVERSATION_STATE_PREFIX, conversation_id)
            result = await client.delete(cache_key)
            return 1 if result else 0
        else:
            # Invalidate all conversation state entries
            pattern = f"{CONVERSATION_STATE_PREFIX}:*"
            keys = await client.keys(pattern)
            if keys:
                return await client.delete(*keys)
            return 0
    
    result = await execute_with_retry(_invalidate_operation)
    invalidated_count = result or 0
    
    if conversation_id:
        logger.info(f"Invalidated conversation cache for conversation '{conversation_id}'")
    else:
        logger.info(f"Invalidated {invalidated_count} conversation cache entries")
    
    return invalidated_count

# --- Cache Metrics Functions ---

async def get_semantic_cache_metrics() -> Dict[str, Any]:
    """Get semantic cache metrics for monitoring.
    
    Returns:
        dict: Cache metrics including counts and TTL information
    """
    if _skip_redis:
        return {"redis_available": False, "cache_metrics": {}}
        
    try:
        redis_client = await get_redis_client()
        if not redis_client:
            return {"redis_available": False, "cache_metrics": {}}
        
        async def _get_cache_stats(client):
            metrics = {}
            
            # Count cache entries by type
            for prefix, ttl in [
                (AGENT_RESPONSE_PREFIX, AGENT_RESPONSE_CACHE_TTL),
                (EVOLUTION_STATE_PREFIX, EVOLUTION_STATE_CACHE_TTL),
                (AGENT_MEMORY_PREFIX, AGENT_MEMORY_CACHE_TTL),
                (CONVERSATION_STATE_PREFIX, CONVERSATION_CACHE_TTL)
            ]:
                pattern = f"{prefix}:*"
                keys = await client.keys(pattern)
                metrics[prefix] = {
                    "count": len(keys),
                    "ttl_seconds": ttl
                }
            
            return metrics
        
        cache_metrics = await execute_with_retry(_get_cache_stats, redis_client, max_retries=1)
        return {
            "redis_available": True,
            "cache_metrics": cache_metrics or {}
        }
    except Exception as e:
        logger.warning(f"Failed to get semantic cache stats: {e}")
        return {"redis_available": False, "cache_metrics": {}, "error": str(e)}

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
