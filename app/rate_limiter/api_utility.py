import bcrypt
import logging
import time
import os
import hmac  # Added for constant-time comparison
import hashlib  # Added for key hashing
from typing import Optional, Tuple, Dict, Any, List

# Add imports for JWT validation and settings
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from app.config import (
    PUBLIC_ROUTE_PREFIXES,
    TEST_ROUTE_PREFIXES,
    DEBUG_ROUTE_PREFIXES,
    GOOGLE_CLIENT_ID
)

# Add json import
import json

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Ensure debug logs are enabled

try:
    # When imported as part of the package
    from ..convex_toolkit.api.api_keys import list_active_keys
except ImportError:
    # When run directly
    from app.convex_toolkit.api.api_keys import list_active_keys

try:
    # When imported as part of the package
    from .redis_client import get_redis_client, execute_with_retry
    from .auth_helpers import track_auth_failure
except ImportError:
    # When run directly
    from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
    from app.rate_limiter.auth_helpers import track_auth_failure


# Cache configuration
API_KEY_CACHE_PREFIX = "api_key:"
API_KEY_CACHE_TTL_SECONDS = 3600  # Cache valid keys for 1 hour
API_KEY_INVALID_CACHE_TTL_SECONDS = 60 # Cache invalid keys for 1 minute to prevent hammering


async def validate_api_key_with_cache(api_key: str, force_validation: bool = False) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Validates an API key using Redis cache first, then Convex as fallback.
    """
    if not api_key:
        logger.warning("❌ Empty API key provided")
        return False, None

    logger.debug(f"🔑 Starting API key validation (prefix: {api_key[:8]}...)")

    # For development/testing, accept hardcoded test keys
    if os.getenv("ENVIRONMENT", "development").lower() == "development":
        test_keys = {
            "c56c37cd-b99d-48da-7ea7-e6e8ea85b9e3-fd5dc890-7c20-4edf-77aa-7c4d6475839b": {
                "user_id": "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1",
                "key_id": "test_key_1",
                "rate_limit": "unlimited"
            }
        }
        if api_key in test_keys:
            logger.info(f"✅ Using test API key for user {test_keys[api_key]['user_id']}")
            return True, test_keys[api_key]
        else:
            logger.debug(f"ℹ️ API key not found in test keys (prefix: {api_key[:8]}...)")

    # Use prefix for lookups and tracking
    key_prefix = api_key[:8]

    # Check if this prefix has had too many failures
    if await track_auth_failure(f"api_key:{key_prefix}"):
        logger.warning(f"🚫 Blocking API key validation due to excessive failures: {key_prefix}")
        return False, None

    try:
        # Try to get result from Redis cache first
        redis_client = await get_redis_client()
        if redis_client and not force_validation:
            cache_key = f"{API_KEY_CACHE_PREFIX}{key_prefix}"
            logger.debug(f"🔍 Checking Redis cache for key: {cache_key}")
            
            cached_status = await redis_client.get(cache_key)
            if cached_status:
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
                except json.JSONDecodeError:
                    logger.warning(f"⚠️ Failed to decode JSON from Redis cache: {cached_status}")
            else:
                logger.debug("ℹ️ Key not found in Redis cache")

        # If not in cache or force validation, check with Convex
        logger.info(f"🔄 Validating API key with Convex (prefix: {key_prefix})")
        is_valid, key_data = await validate_api_key_direct(api_key)

        # Update Redis cache with the result
        if redis_client:
            cache_key = f"{API_KEY_CACHE_PREFIX}{key_prefix}"
            if is_valid and key_data:
                logger.debug(f"💾 Caching valid API key in Redis (prefix: {key_prefix})")
                await redis_client.setex(cache_key, API_KEY_CACHE_TTL_SECONDS, json.dumps(key_data))
            else:
                logger.debug(f"💾 Caching invalid API key in Redis (prefix: {key_prefix})")
                await redis_client.setex(cache_key, API_KEY_INVALID_CACHE_TTL_SECONDS, "invalid")

        # Track failures
        if not is_valid:
            logger.warning(f"❌ API key validation failed (prefix: {key_prefix})")
            await track_auth_failure(f"api_key:{key_prefix}")
        else:
            logger.info(f"✅ API key validated successfully for user {key_data.get('user_id')}")

        return is_valid, key_data

    except Exception as e:
        logger.error(f"💥 Error during API key validation: {str(e)}", exc_info=True)
        return False, None


async def validate_api_key_direct(api_key: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """Directly validates an API key against Convex without caching."""
    if not api_key:
        return False, None

    logger.debug(f"🔍 Starting direct Convex validation for API key (prefix: {api_key[:8]})")
    try:
        # For development/testing, accept hardcoded test keys
        if os.getenv("ENVIRONMENT", "development").lower() == "development":
            test_keys = {
                "c56c37cd-b99d-48da-7ea7-e6e8ea85b9e3-fd5dc890-7c20-4edf-77aa-7c4d6475839b": {
                    "user_id": "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1",
                    "key_id": "test_key_1",
                    "rate_limit": "unlimited"
                }
            }
            if api_key in test_keys:
                logger.info(f"✅ Using test API key for user {test_keys[api_key]['user_id']}")
                return True, test_keys[api_key]
            else:
                logger.debug(f"ℹ️ API key not found in test keys")

        # Get active keys from Convex
        logger.debug("📡 Fetching active keys from Convex")
        convex_keys_result = await list_active_keys()

        if not convex_keys_result:
            logger.error("❌ Empty or null response from Convex list_active_keys()")
            return False, None

        if not convex_keys_result.get("success"):
            error_message = convex_keys_result.get('error', 'Unknown error')
            logger.error(f"❌ Error response from Convex: {error_message}")
            return False, None

        active_keys = convex_keys_result.get("keys", [])
        if not active_keys:
            logger.warning("⚠️ No active keys found in Convex response")
            return False, None

        logger.debug(f"📝 Checking API key against {len(active_keys)} active keys")

        # Check if the API key matches any active keys
        for key_data in active_keys:
            stored_key = key_data.get("key")
            user_id = key_data.get("userId")
            key_id = key_data.get("_id")

            if stored_key and user_id and stored_key == api_key:
                logger.info(f"✅ API key matched successfully for user {user_id}")
                return True, {
                    "user_id": user_id,
                    "key_id": key_id,
                    "rate_limit": key_data.get("rateLimit", "standard")
                }

        logger.warning(f"❌ API key not found in active keys (prefix: {api_key[:8]})")
        return False, None

    except Exception as e:
        logger.error(f"💥 Failed to validate API key with Convex: {str(e)}", exc_info=True)
        return False, None


def constant_time_compare(val1: bytes, val2: bytes) -> bool:
    """
    Perform constant-time comparison of a key against a hash to prevent timing attacks.
    This is a wrapper around bcrypt.checkpw that handles exceptions consistently.

    Args:
        val1: The raw API key as bytes
        val2: The hashed key as bytes

    Returns:
        bool: True if the values match, False otherwise
    """
    try:
        return bcrypt.checkpw(val1, val2)
    except Exception as e:
        logger.error(f"Error in constant time comparison: {e}")
        return False
