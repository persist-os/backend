import logging
import os
from typing import Optional, Tuple, Dict, Any
import asyncio
import json

from app.auth.api_keys.generate import hash_api_key
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)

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
    
    Uses context_cache_service pattern for consistent caching (Gold Standard).
    """
    # Import here to avoid circular import (context_cache_service -> redis_client -> middleware -> auth_service -> validation_utility)
    from app.services.context_cache_service import context_cache_service
    
    if not api_key:
        logger.warning("❌ Empty API key provided")
        return False, None

    # Define key_prefix at the start of the function
    key_prefix = api_key[:8] if len(api_key) >= 8 else api_key

    # Use hash of full API key for lookups and tracking (privacy-respecting and precise)
    api_key_hash = hash_api_key(api_key)
    cache_key = f"apikey:{api_key_hash}"
    
    # Skip cache if forcing validation
    if force_validation:
        logger.debug(f"Force validation - skipping cache (prefix: {key_prefix})")
        is_valid, key_data = await validate_api_key_direct(api_key)
        
        # Update cache with fresh result if valid
        if is_valid and key_data:
            try:
                await context_cache_service._redis_set_json(
                    cache_key,
                    key_data,
                    ttl=API_KEY_CACHE_TTL_SECONDS
                )
                logger.debug(f"Cached fresh API key validation (prefix: {key_prefix})")
            except Exception as e:
                logger.warning(f"Failed to cache API key: {str(e)}")
        
        return is_valid, key_data
    
    # Try cache first (Gold Standard pattern - COPY from context_cache_service.get_user_info_cached)
    try:
        api_key_data = await context_cache_service._redis_get_json(cache_key)
        if api_key_data:
            # Cache hit
            if isinstance(api_key_data, dict) and api_key_data.get("user_id"):
                user_hash = sanitize_user_id_for_log(api_key_data['user_id'])
                logger.info(f"✅ API key validated from cache for user {user_hash}")
                return True, api_key_data
            else:
                logger.warning(f"⚠️ Invalid cached data format - will re-validate")
    except Exception as e:
        logger.warning(f"Cache read failed, falling back to Convex: {str(e)}")
    
    # Cache miss - fetch from Convex and cache
    logger.debug(f"Cache miss - validating with Convex (prefix: {key_prefix})")
    
    async def fetch_api_key():
        """Fetch from Convex on cache miss."""
        is_valid, key_data = await validate_api_key_direct(api_key)
        return key_data if is_valid else None
    
    api_key_data = await fetch_api_key()
    
    if api_key_data:
        # Store in cache
        try:
            await context_cache_service._redis_set_json(
                cache_key,
                api_key_data,
                ttl=API_KEY_CACHE_TTL_SECONDS  # 5 minutes
            )
            logger.debug(f"Cached API key validation (prefix: {key_prefix})")
        except Exception as e:
            logger.warning(f"Failed to cache API key: {str(e)}")
        
        return True, api_key_data
    else:
        logger.warning(f"❌ API key validation failed (prefix: {key_prefix})")
        return False, None


async def validate_api_key_direct(api_key: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """Directly validates an API key hash against Convex without caching."""
    if not api_key:
        return False, None

    key_prefix = api_key[:8]

    try:
        # Hash the provided API key using the same method as when storing it
        hashed_key = hash_api_key(api_key)

        # Call the secure Convex query function with the hash
        user_id = await validate_api_key_hash_in_convex(key_hash=hashed_key)

        if user_id:
            user_hash = sanitize_user_id_for_log(user_id)
            logger.info(f"API key validated for user {user_hash}")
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

# Create security scheme for JWT
security = HTTPBearer(auto_error=False)


# --- New API Key Handling ---

async def get_api_key_from_bearer_header(request: Request) -> Optional[str]:
    """Extracts API key from 'Authorization: Bearer <key>' header."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        api_key = auth_header.split(" ", 1)[1]
        # Basic check for expected format (optional, adjust as needed)
        api_key_prefix = os.getenv("API_KEY_PREFIX", "hc_")
        if api_key.startswith(api_key_prefix):
            return api_key
        else:
            logger.debug("Bearer token does not match expected API key prefix.")
            return None  # Not our API key, don't make assumptions about type
    return None


async def validate_api_key_with_convex(key_hash: str) -> Optional[str]:
    """Uses the convex_toolkit to validate the hashed API key and returns the user ID if valid."""
    logger.debug(f"📞 Calling Convex toolkit to validate hash: {key_hash[:8]}...")
    try:
        user_id = await validate_api_key(key_hash)
        if user_id:
            user_hash = sanitize_user_id_for_log(user_id)
            logger.info(f"✅ Convex toolkit validation successful for hash {key_hash[:8]}... User ID: {user_hash}")
            return user_id
        else:
            logger.warning(f"❌ Convex toolkit validation failed for hash {key_hash[:8]}... (Returned None)")
            return None
    except Exception as e:  # Catch potential exceptions from the toolkit call itself
        logger.error(f"💥 Unexpected error calling Convex toolkit for API key validation: {e}", exc_info=True)
        return None