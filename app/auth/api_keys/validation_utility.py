import logging
from typing import Optional, Tuple, Dict, Any
import asyncio
import json

from app.auth.api_keys.generate import hash_api_key

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Ensure debug logs are enabled

try:
    # When imported as part of the package
    from app.convex_toolkit.api.api_keys import validate_api_key as validate_api_key_hash_in_convex
except ImportError:
    # When run directly
    from app.convex_toolkit.api.api_keys import validate_api_key as validate_api_key_hash_in_convex

try:
    # When imported as part of the package
    from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
    from app.auth.api_keys.failure_tracker import track_auth_failure
except ImportError:
    # When run directly
    from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
    from app.auth.api_keys.failure_tracker import track_auth_failure


# Cache configuration
API_KEY_CACHE_PREFIX = "api_key:"
API_KEY_CACHE_TTL_SECONDS = 3600  # Cache valid keys for 1 hour
API_KEY_INVALID_CACHE_TTL_SECONDS = 60 # Cache invalid keys for 1 minute to prevent hammering
REDIS_SHORT_TIMEOUT = 2.0  # Short timeout for Redis operations to fail fast


async def validate_api_key_with_cache(api_key: str, force_validation: bool = False) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Validates an API key using Redis cache first, then Convex as fallback.
    """
    if not api_key:
        logger.warning("❌ Empty API key provided")
        return False, None

    # Define key_prefix at the start of the function
    key_prefix = api_key[:8] if len(api_key) >= 8 else api_key
    logger.debug(f"🔑 Starting API key validation (prefix: {key_prefix}...)")

    # Use hash of full API key for lookups and tracking (privacy-respecting and precise)
    from app.auth.api_keys.generate import hash_api_key
    api_key_hash = hash_api_key(api_key)
    short_hash = api_key_hash[:8]

    # Check if this hashed key has had too many failures - with timeout
    try:
        auth_failure_task = track_auth_failure(f"api_key:{api_key_hash}")
        has_failures = await asyncio.wait_for(auth_failure_task, timeout=REDIS_SHORT_TIMEOUT)
        if has_failures:
            logger.warning(f"🚫 Blocking API key validation due to excessive failures: {short_hash}")
            return False, None
    except asyncio.TimeoutError:
        logger.warning(f"⏱️ Timeout checking auth failures for key {short_hash}, continuing with validation")
    except Exception as e:
        logger.warning(f"⚠️ Error checking auth failures, continuing: {str(e)}")

    redis_cache_checked = False
    redis_client = None
    
    # Try to get Redis client with timeout
    try:
        redis_client_task = get_redis_client()
        redis_client = await asyncio.wait_for(redis_client_task, timeout=REDIS_SHORT_TIMEOUT)
    except asyncio.TimeoutError:
        logger.warning("⏱️ Timeout getting Redis client, skipping cache check")
        redis_client = None
    except Exception as e:
        logger.error(f"💥 Error getting Redis client: {str(e)}")
        redis_client = None

    # Try cache check if we have a client and not forcing validation
    if redis_client and not force_validation:
        try:
            cache_key = f"{API_KEY_CACHE_PREFIX}{api_key_hash}"
            logger.debug(f"🔍 Checking Redis cache for key: {cache_key}")
            
            # Get from cache with timeout
            try:
                get_task = redis_client.get(cache_key)
                cached_status = await asyncio.wait_for(get_task, timeout=REDIS_SHORT_TIMEOUT)
                redis_cache_checked = True
                
                # Convert bytes to string if needed
                if cached_status is not None and isinstance(cached_status, (bytes, bytearray)):
                    cached_status = cached_status.decode("utf-8")
                
                if cached_status is not None:
                    if cached_status == "invalid":
                        logger.debug(f"❌ API key found in Redis cache as invalid (prefix: {key_prefix})")
                        return False, None
                    try:
                        key_data = json.loads(cached_status)
                        if isinstance(key_data, dict) and key_data.get("user_id"):
                            logger.info(f"✅ API key validated from Redis cache for user {key_data['user_id']}")
                            return True, key_data
                        else:
                            logger.warning(f"⚠️ Invalid data format in Redis cache: {cached_status}")
                            # Mark cache check as unsuccessful so we try Convex
                            redis_cache_checked = False
                    except json.JSONDecodeError:
                        logger.warning(f"⚠️ Failed to decode JSON from Redis cache: {cached_status}")
                        # Mark cache check as unsuccessful so we try Convex
                        redis_cache_checked = False
                else:
                    logger.debug("ℹ️ Key not found in Redis cache")
                    # Key not found - mark cache check as unsuccessful so we try Convex
                    redis_cache_checked = False
            except asyncio.TimeoutError:
                logger.error(f"⏱️ Redis cache check timed out after {REDIS_SHORT_TIMEOUT}s")
                # Continue to Convex validation as fallback
            except Exception as redis_error:
                logger.error(f"💥 Redis cache check failed: {str(redis_error)}")
                # Continue to Convex validation as fallback
        except Exception as e:
            logger.error(f"💥 Error during Redis cache flow: {str(e)}")
            # Will continue to Convex validation as fallback

    # If not in cache, cache check failed, or force validation, check with Convex
    if not redis_cache_checked or force_validation:
        logger.info(f"🔄 Validating API key with Convex (prefix: {key_prefix})")
        try:
            is_valid, key_data = await validate_api_key_direct(api_key)
            
            # If successful, try to update Redis cache (don't block on errors)
            if is_valid and key_data and redis_client:
                try:
                    cache_key = f"{API_KEY_CACHE_PREFIX}{api_key_hash}"
                    cache_data = json.dumps(key_data)
                    
                    # Simple direct set with timeout
                    try:
                        # Direct Redis operation with timeout
                        cache_result = await asyncio.wait_for(
                            redis_client.setex(
                                cache_key,
                                API_KEY_CACHE_TTL_SECONDS,
                                cache_data
                            ),
                            timeout=REDIS_SHORT_TIMEOUT
                        )
                        if cache_result:
                            logger.info(f"✅ Successfully cached API key in Redis (prefix: {key_prefix})")
                        else:
                            logger.warning(f"⚠️ Redis cache update returned unexpected result")
                    except asyncio.TimeoutError:
                        logger.warning(f"⏱️ Redis cache update timed out after {REDIS_SHORT_TIMEOUT}s")
                    except Exception as redis_error:
                        logger.warning(f"⚠️ Failed to cache API key in Redis: {str(redis_error)}")
                except Exception as cache_error:
                    logger.warning(f"⚠️ Failed to update Redis cache: {str(cache_error)}")
                    # Continue with validation result even if caching fails
            
            return is_valid, key_data
        except Exception as convex_error:
            logger.error(f"💥 Convex validation failed: {str(convex_error)}")
            return False, None
    
    # If we got here, validation failed
    logger.warning(f"❌ API key validation failed after all attempts (prefix: {key_prefix})")
    return False, None


async def validate_api_key_direct(api_key: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """Directly validates an API key hash against Convex without caching."""
    if not api_key:
        return False, None

    key_prefix = api_key[:8]
    logger.debug(f"🔍 Starting direct Convex validation for API key (prefix: {key_prefix})")

    try:
        # Hash the provided API key using the same method as when storing it
        hashed_key = hash_api_key(api_key)
        logger.debug(f"🔑 Hashed incoming key (prefix: {key_prefix}), validating hash with Convex...")

        # Call the secure Convex query function with the hash
        user_id = await validate_api_key_hash_in_convex(key_hash=hashed_key)

        if user_id:
            logger.info(f"✅ API key hash validated successfully via Convex for user {user_id}")
            # Return format expected by the caching function
            # Note: We don't get key_id or rate_limit from this query.
            # If needed elsewhere, another query or adjustment is required.
            # The cache function currently only seems to use user_id.
            return True, {"user_id": user_id}
        else:
            logger.warning(f"❌ API key hash validation failed via Convex (prefix: {key_prefix})")
            return False, None

    except Exception as e:
        logger.error(f"💥 Failed to validate API key hash with Convex: {str(e)}", exc_info=True)
        return False, None


import logging
from typing import Optional
from fastapi import Request, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

# Import the authentication helpers
from app.auth.api_keys.generate import hash_api_key  # Import the hashing function
from app.convex_toolkit.api.api_keys import validate_api_key

# Configure logger
logger = logging.getLogger("auth")
logger.setLevel(logging.DEBUG)  # Ensure debug logs are enabled

# Create security scheme for JWT
security = HTTPBearer(auto_error=False)


# --- New API Key Handling ---

async def get_api_key_from_bearer_header(request: Request) -> Optional[str]:
    """Extracts API key from 'Authorization: Bearer <key>' header."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        api_key = auth_header.split(" ", 1)[1]
        logger.debug(f"🔑 Found potential API key in Bearer token (prefix: {api_key[:8]}...)")
        # Basic check for expected format (optional, adjust as needed)
        if api_key.startswith("heycontent_"):
            return api_key
        else:
            logger.debug("Bearer token does not match expected API key prefix 'heycontent_'.")
            return None  # Not our API key, don't make assumptions about type
    logger.debug("ℹ️ No Authorization: Bearer header found or format incorrect.")
    return None


async def validate_api_key_with_convex(key_hash: str) -> Optional[str]:
    """Uses the convex_toolkit to validate the hashed API key and returns the user ID if valid."""
    logger.debug(f"📞 Calling Convex toolkit to validate hash: {key_hash[:8]}...")
    try:
        user_id = await validate_api_key(key_hash)
        if user_id:
            logger.info(f"✅ Convex toolkit validation successful for hash {key_hash[:8]}... User ID: {user_id}")
            return user_id
        else:
            logger.warning(f"❌ Convex toolkit validation failed for hash {key_hash[:8]}... (Returned None)")
            return None
    except Exception as e:  # Catch potential exceptions from the toolkit call itself
        logger.error(f"💥 Unexpected error calling Convex toolkit for API key validation: {e}", exc_info=True)
        return None