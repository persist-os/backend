import logging
import os
from typing import Optional, Tuple, Dict, Any

# Add imports for JWT validation and settings

# Add json import
import json

# Add import for hash_api_key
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
    try:
        if await track_auth_failure(f"api_key:{key_prefix}"):
            logger.warning(f"🚫 Blocking API key validation due to excessive failures: {key_prefix}")
            return False, None
    except Exception as e:
        logger.warning(f"⚠️ Error checking auth failures, continuing: {str(e)}")

    redis_cache_checked = False
    
    try:
        # Try to get result from Redis cache first
        redis_client = await get_redis_client()
        if redis_client and not force_validation:
            try:
                cache_key = f"{API_KEY_CACHE_PREFIX}{key_prefix}"
                logger.debug(f"🔍 Checking Redis cache for key: {cache_key}")
                
                cached_status = await redis_client.get(cache_key)
                redis_cache_checked = True
                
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
            except Exception as redis_error:
                logger.error(f"💥 Redis cache check failed: {str(redis_error)}")
                # Continue to Convex validation as fallback
    except Exception as e:
        logger.error(f"💥 Error getting Redis client: {str(e)}")
        # Will continue to Convex validation as fallback

    # If not in cache, cache check failed, or force validation, check with Convex
    if not redis_cache_checked or force_validation:
        logger.info(f"🔄 Validating API key with Convex (prefix: {key_prefix})")
        try:
            is_valid, key_data = await validate_api_key_direct(api_key)
            
            # If successful, try to update Redis cache (don't block on errors)
            if is_valid and key_data and redis_client:
                try:
                    cache_key = f"{API_KEY_CACHE_PREFIX}{key_prefix}"
                    await redis_client.set(
                        cache_key,
                        json.dumps(key_data),
                        ex=API_KEY_CACHE_TTL_SECONDS
                    )
                    logger.debug(f"📝 Updated Redis cache for API key (prefix: {key_prefix})")
                except Exception as cache_error:
                    logger.warning(f"⚠️ Failed to update Redis cache: {str(cache_error)}")
            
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
            logger.debug("Bearer token does not match expected API key prefix 'heycontent_'. Treating as JWT.")
            return None  # Indicate it's likely a JWT, not our API key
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


# --- Universal Authentication Dependency ---

async def get_authenticated_user_id(
        request: Request,
        # Try getting API key from Bearer header first
        api_key: Optional[str] = Depends(get_api_key_from_bearer_header),
        # Fallback to standard Bearer credentials for JWT
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> str:
    """
    Universal authentication dependency that checks API key (via Convex) first, then JWT token.
    This should be used in all API routes requiring authentication.

    Authentication Methods Priority:
    1. API Key (from Authorization: Bearer heycontent_... header, validated via Convex)
    2. JWT (from Authorization: Bearer <jwt_token> header)

    Args:
        request: FastAPI request object
        api_key: API key extracted from Bearer header (if format matches)
        credentials: Bearer token credentials (used if api_key is None or invalid)

    Returns:
        str: Authenticated user ID

    Raises:
        HTTPException: If no valid authentication credentials are provided or validation fails.
    """
    user_id = None
    auth_method = None

    logger.debug(f"🔐 Starting authentication for request to {request.url.path}")
    logger.debug(f"📨 Headers received: {dict(request.headers)}")

    # 1. Try API Key validation via Convex
    if api_key:
        logger.info(f"🔑 Attempting API key validation via Convex (prefix: {api_key[:8]}...)")
        key_hash = hash_api_key(api_key)
        validated_user_id = await validate_api_key_with_convex(key_hash)
        if validated_user_id:
            user_id = validated_user_id
            auth_method = "api_key_convex"
            logger.info(f"✅ User authenticated via Convex API key: {user_id}")
        else:
            logger.warning(f"❌ Convex API key validation failed for key prefix {api_key[:8]}...")
            # Don't immediately fail, allow fallback to JWT if applicable
            # A failed API key check *could* mean it was actually a JWT in the Bearer header

    # 2. If API key didn't work or wasn't provided in correct format, check JWT token
    # We rely on `credentials` being populated only if `get_api_key_from_bearer_header` returned None
    # OR if the Bearer token was present but didn't look like an API key.
    # However, the Depends logic might provide credentials even if api_key was found.
    # Let's refine: only check JWT if user_id is *not* set yet.
    if not user_id and credentials:
        try:
            token = credentials.credentials
            # Check if the token we are trying as JWT is the same one we tried as API key
            if token == api_key:
                logger.debug(
                    "ℹ️ Token previously failed Convex API key validation, skipping JWT attempt for the same token.")
            else:
                logger.info(f"🎟️ Attempting JWT validation (prefix: {token[:8]}...)")

                # Import the new validation function
                from app.auth.api_keys.jwt_utils import validate_firebase_jwt

                # Call the new function (it's async)
                is_valid, jwt_user_id = await validate_firebase_jwt(token)

                if is_valid and jwt_user_id:
                    user_id = jwt_user_id
                    auth_method = "jwt"
                    logger.info(f"✅ User authenticated via JWT: {user_id}")
                else:
                    logger.warning(f"❌ JWT validation failed. Valid: {is_valid}, User ID: {jwt_user_id}")
        except ImportError:
            logger.error("💥 Failed to import jwt_utility for JWT validation.")
            # Fail gracefully if JWT utility isn't available? Or raise 500?
        except Exception as e:
            logger.error(f"💥 JWT validation error: {str(e)}", exc_info=True)

    # If no valid authentication found after checking both methods, raise 401
    if not user_id:
        logger.warning("❌ Authentication failed - no valid API key (via Convex) or JWT found")
        logger.debug(f"📨 Final headers state: {dict(request.headers)}")
        # Include ApiKey in WWW-Authenticate if we expect API keys via Bearer
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},  # Primarily Bearer, covers both key and JWT
        )

    # Store auth info in request state for potential use in endpoints
    request.state.user_id = user_id
    request.state.auth_method = auth_method

    logger.info(f"✅ Authentication successful - User: {user_id}, Method: {auth_method}")
    return user_id
