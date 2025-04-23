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


# JWT Cache configuration
JWT_CACHE_PREFIX = "jwt_valid:"
JWT_CACHE_TTL_SECONDS = 3600  # Cache valid JWTs for 1 hour
JWT_INVALID_CACHE_PREFIX = "jwt_invalid:"
JWT_INVALID_CACHE_TTL_SECONDS = 60 # Cache invalid JWT attempts for 1 minute

# Google Request object for JWT validation
google_request = google_requests.Request()


# --- JWT Validation ---

async def validate_jwt(token: str) -> Tuple[bool, Optional[str]]:
    """
    Validates a Google ID token using Google's library and Redis caching.

    Args:
        token: The JWT (Google ID token) string.

    Returns:
        A tuple: (is_valid: bool, user_id: Optional[str])
    """
    if not token:
        return False, None

    # Use token hash as identifier - don't use full token for security
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    # Check if this token has had too many failures
    if await track_auth_failure(f"jwt:{token_hash[:16]}"):
        logger.warning(f"Blocking JWT validation due to excessive failures: {token_hash[:16]}")
        return False, None

    # Cache keys using the hash
    valid_cache_key = f"{JWT_CACHE_PREFIX}{token_hash}"
    invalid_cache_key = f"{JWT_INVALID_CACHE_PREFIX}{token_hash}"

    # Function to check cache
    async def _check_cache(redis_client):
        # Check invalid cache first
        is_invalid = await redis_client.get(invalid_cache_key)
        if is_invalid:
            logger.debug("JWT found in invalid cache.")
            return (False, None)

        # Check valid cache
        cached_user_id = await redis_client.get(valid_cache_key)
        if cached_user_id:
            logger.debug(f"JWT found in valid cache for user {cached_user_id}.")
            return (True, cached_user_id)

        # Cache miss, return None to indicate direct validation needed
        return None

    # Function to update cache
    async def _update_cache(redis_client, is_valid, user_id):
        if is_valid and user_id:
            await redis_client.setex(valid_cache_key, JWT_CACHE_TTL_SECONDS, user_id)
        else:
            # Cache invalid attempt to prevent replay/hammering
            await redis_client.setex(invalid_cache_key, JWT_INVALID_CACHE_TTL_SECONDS, "1")

        return is_valid, user_id

    try:
        # Try to get result from cache
        redis_client = await get_redis_client()
        if redis_client:
            cache_result = await _check_cache(redis_client)
            if cache_result is not None:
                return cache_result

        # If not in cache, validate directly
        logger.debug("JWT not found in cache. Validating directly with Google.")
        is_valid, user_id = await validate_jwt_direct(token)

        # Update cache
        if redis_client:
            await _update_cache(redis_client, is_valid, user_id)

        # Track failures
        if not is_valid:
            await track_auth_failure(f"jwt:{token_hash[:16]}")

        return is_valid, user_id

    except Exception as e:
        logger.error(f"Error during JWT validation: {e}", exc_info=True)
        return False, None


async def validate_jwt_direct(token: str) -> Tuple[bool, Optional[str]]:
    """Directly validates a Google ID token using the google-auth library or falls back to development token validation."""
    if not token:
        return False, None

    # First try to validate as a Google ID token
    try:
        # Verify the token against the Google Auth library
        idinfo = id_token.verify_oauth2_token(
            token,
            google_request,
            GOOGLE_CLIENT_ID
        )

        # ID token is valid. Get the user's Google Account ID from the decoded token.
        user_id = idinfo['sub']
        logger.info(f"JWT validated successfully as Google token for user ID: {user_id}")
        return True, user_id

    except ValueError as e:
        # If Google token validation fails, try as a development token
        logger.debug(f"Google token validation failed, trying as development token: {e}")

        try:
            # Import jwt here to avoid circular imports
            import jwt
            from jwt.exceptions import PyJWTError

            # Check if in development environment
            if os.getenv("ENVIRONMENT", "development").lower() == "development":
                # Try to decode as a development token
                decoded = jwt.decode(
                    token,
                    "development-secret-key",  # Use the same key as in test-token generation
                    algorithms=["HS256"]
                )

                if "sub" in decoded:
                    user_id = decoded["sub"]
                    logger.info(f"JWT validated successfully as development token for user ID: {user_id}")
                    return True, user_id

            # Not in development or token invalid
            logger.warning("Development token validation failed or not in development mode")
            return False, None

        except PyJWTError as e:
            logger.warning(f"Development JWT validation failed: {e}")
            return False, None

    except Exception as e:
        # Other exceptions during validation
        logger.error(f"Unexpected error during JWT validation: {e}", exc_info=True)
        return False, None


# --- Route Classification Helpers ---

def _check_path_prefixes(path: str, prefixes: Optional[List[str]]) -> bool:
    """Helper to check if a path starts with any of the given prefixes."""
    if prefixes is None:  # Treat None as empty list
        return False
    return any(path.startswith(prefix) for prefix in prefixes)


def is_public_route(path: str) -> bool:
    """Checks if the route is public based on PUBLIC_ROUTE_PREFIXES."""
    return _check_path_prefixes(path, PUBLIC_ROUTE_PREFIXES)


def is_test_route(path: str) -> bool:
    """Checks if the route is a test route based on TEST_ROUTE_PREFIXES."""
    # Only allow in non-production environments
    return False


def is_debug_route(path: str) -> bool:
    """Checks if the route is a debug route based on DEBUG_ROUTE_PREFIXES."""
    return False
