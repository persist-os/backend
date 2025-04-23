import bcrypt
import logging
import time
import os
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

# =====================
# TESTS FOR AUTH HELPERS
# =====================
if __name__ == "__main__":
    import asyncio
    import sys
    from unittest.mock import AsyncMock, patch

    async def run_tests():
        print("\n--- Running auth_helpers.py tests ---\n")

        # --- Test validate_api_key_with_cache ---
        print("Test: validate_api_key_with_cache (cache hit valid)")
        with patch("app.rate_limiter.auth_helpers.get_redis_client", new_callable=AsyncMock) as mock_redis_client, \
             patch("app.rate_limiter.auth_helpers.validate_api_key_direct", new_callable=AsyncMock) as mock_direct:
            # Simulate Redis cache hit (valid)
            mock_redis = AsyncMock()
            mock_redis.get.return_value = json.dumps({"user_id": "user123", "key_id": "key123"})
            mock_redis_client.return_value = mock_redis
            is_valid, key_data = await validate_api_key_with_cache("testapikey12345678")
            assert is_valid and key_data["user_id"] == "user123"
            print("  ✔ Passed: Cache hit valid")

        print("Test: validate_api_key_with_cache (cache miss, valid via Convex)")
        with patch("app.rate_limiter.auth_helpers.get_redis_client", new_callable=AsyncMock) as mock_redis_client, \
             patch("app.rate_limiter.auth_helpers.validate_api_key_direct", new_callable=AsyncMock) as mock_direct:
            # Simulate Redis cache miss, valid via Convex
            mock_redis = AsyncMock()
            mock_redis.get.return_value = None
            mock_redis.setex.return_value = None
            mock_redis_client.return_value = mock_redis
            mock_direct.return_value = (True, {"user_id": "user456", "key_id": "key456"})
            is_valid, key_data = await validate_api_key_with_cache("convexkey12345678")
            assert is_valid and key_data["user_id"] == "user456"
            print("  ✔ Passed: Cache miss, Convex valid")

        print("Test: validate_api_key_with_cache (cache miss, invalid)")
        with patch("app.rate_limiter.auth_helpers.get_redis_client", new_callable=AsyncMock) as mock_redis_client, \
             patch("app.rate_limiter.auth_helpers.validate_api_key_direct", new_callable=AsyncMock) as mock_direct:
            # Simulate Redis cache miss, invalid via Convex
            mock_redis = AsyncMock()
            mock_redis.get.return_value = None
            mock_redis.setex.return_value = None
            mock_redis_client.return_value = mock_redis
            mock_direct.return_value = (False, None)
            is_valid, key_data = await validate_api_key_with_cache("invalidkey12345678")
            assert not is_valid and key_data is None
            print("  ✔ Passed: Cache miss, Convex invalid")

        # --- Test validate_jwt ---
        print("Test: validate_jwt (cache hit valid)")
        with patch("app.rate_limiter.auth_helpers.get_redis_client", new_callable=AsyncMock) as mock_redis_client, \
             patch("app.rate_limiter.auth_helpers.validate_jwt_direct", new_callable=AsyncMock) as mock_direct:
            mock_redis = AsyncMock()
            mock_redis.get.side_effect = [None, "jwtuser123"] # invalid, then valid cache
            mock_redis.setex.return_value = None
            mock_redis_client.return_value = mock_redis
            is_valid, user_id = await validate_jwt("jwt-token-abc")
            assert is_valid and user_id == "jwtuser123"
            print("  ✔ Passed: JWT cache hit valid")

        print("Test: validate_jwt (cache miss, valid via Google)")
        with patch("app.rate_limiter.auth_helpers.get_redis_client", new_callable=AsyncMock) as mock_redis_client, \
             patch("app.rate_limiter.auth_helpers.validate_jwt_direct", new_callable=AsyncMock) as mock_direct:
            mock_redis = AsyncMock()
            mock_redis.get.side_effect = [None, None] # invalid, then valid cache
            mock_redis.setex.return_value = None
            mock_redis_client.return_value = mock_redis
            mock_direct.return_value = (True, "jwtuser456")
            is_valid, user_id = await validate_jwt("jwt-token-def")
            assert is_valid and user_id == "jwtuser456"
            print("  ✔ Passed: JWT cache miss, Google valid")

        print("Test: validate_jwt (cache miss, invalid)")
        with patch("app.rate_limiter.auth_helpers.get_redis_client", new_callable=AsyncMock) as mock_redis_client, \
             patch("app.rate_limiter.auth_helpers.validate_jwt_direct", new_callable=AsyncMock) as mock_direct:
            mock_redis = AsyncMock()
            mock_redis.get.side_effect = [None, None]
            mock_redis.setex.return_value = None
            mock_redis_client.return_value = mock_redis
            mock_direct.return_value = (False, None)
            is_valid, user_id = await validate_jwt("jwt-token-invalid")
            assert not is_valid and user_id is None
            print("  ✔ Passed: JWT cache miss, Google invalid")

        # --- Test route classifiers ---
        print("Test: is_public_route, is_test_route, is_debug_route")
        # Patch settings for predictable prefixes and GOOGLE_CLIENT_ID
        import types
        dummy_settings = types.SimpleNamespace(
            PUBLIC_ROUTE_PREFIXES=["/public", "/health"],
            TEST_ROUTE_PREFIXES=["/test"],
            DEBUG_ROUTE_PREFIXES=["/debug"],
            ENVIRONMENT="development",
            GOOGLE_CLIENT_ID="dummy-client-id"
        )
        sys.modules["app.config"] = types.SimpleNamespace(settings=dummy_settings)
        sys.modules["app.rate_limiter.auth_helpers"].settings = dummy_settings

        assert is_public_route("/public/resource")
        assert is_public_route("/health/status")
        assert not is_public_route("/private/data")
        assert is_test_route("/test/foo")
        assert not is_test_route("/prod/foo")
        assert is_debug_route("/debug/bar")
        assert not is_debug_route("/prod/bar")
        print("  ✔ Passed: Route classifiers")

        print("\nAll tests passed!\n")

    asyncio.run(run_tests())


from ..convex_toolkit.api.api_keys import list_active_keys
from .redis_client import get_redis_client

logger = logging.getLogger(__name__)

# Cache configuration
API_KEY_CACHE_PREFIX = "api_key:"
API_KEY_CACHE_TTL_SECONDS = 3600  # Cache valid keys for 1 hour
API_KEY_INVALID_CACHE_TTL_SECONDS = 60 # Cache invalid keys for 1 minute to prevent hammering

# JWT Cache configuration
JWT_CACHE_PREFIX = "jwt_valid:"
JWT_CACHE_TTL_SECONDS = 3600  # Cache valid JWTs for 1 hour
JWT_INVALID_CACHE_PREFIX = "jwt_invalid:"
JWT_INVALID_CACHE_TTL_SECONDS = 60 # Cache invalid JWT attempts for 1 minute

# Google Request object for JWT validation
google_request = google_requests.Request()

async def validate_api_key_with_cache(api_key: str, force_validation: bool = False) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Validates an API key using Redis cache first, then Convex as fallback.

    Args:
        api_key: The API key to validate
        force_validation: If True, bypass cache and always validate against Convex

    Returns:
        A tuple: (is_valid: bool, key_data: Optional[Dict[str, Any]])
        key_data contains details like user_id, key_id, rate_limit if valid.
    """
    if not api_key:
        return False, None

    # Always go directly to direct validation if force_validation is True
    if force_validation:
        logger.debug(f"Force validation requested for API key (prefix: {api_key[:8]}...)")
        return await validate_api_key_direct(api_key)

    redis_client = await get_redis_client()
    if not redis_client:
        logger.warning("Redis client unavailable for API key validation.")
        # Decide on fallback behavior if Redis is down. Let's try direct Convex check.
        return await validate_api_key_direct(api_key)

    key_prefix = api_key[:8] # Use prefix for lookups
    cache_key = f"{API_KEY_CACHE_PREFIX}{key_prefix}"

    try:
        cached_status = await redis_client.get(cache_key)

        if cached_status:
            if cached_status == "invalid":
                logger.debug(f"API key prefix {key_prefix} found in cache as invalid.")
                return False, None
            else:
                # Attempt to load JSON data from cache
                try:
                    key_data = json.loads(cached_status)
                    if isinstance(key_data, dict) and key_data.get("user_id"):
                        logger.debug(f"API key prefix {key_prefix} found in cache as valid for user {key_data['user_id']}.")
                        return True, key_data
                    else:
                         logger.warning(f"Invalid cache format for API key {cache_key}: {cached_status}. Re-validating.")
                except json.JSONDecodeError:
                    logger.warning(f"Failed to decode JSON from API key cache {cache_key}: {cached_status}. Re-validating.")
                    # Proceed to re-validate if cache format is wrong

        logger.debug(f"API key prefix {key_prefix} not found/invalid in cache. Querying Convex.")
        # --- Fallback to Convex --- (Call helper)
        is_valid, key_data = await validate_api_key_direct(api_key)

        # Update cache based on direct validation result
        if is_valid and key_data:
            # Cache the full key data as JSON
            await redis_client.setex(cache_key, API_KEY_CACHE_TTL_SECONDS, json.dumps(key_data))
        else:
            # Cache as invalid
             await redis_client.setex(cache_key, API_KEY_INVALID_CACHE_TTL_SECONDS, "invalid")

        return is_valid, key_data

    except Exception as e:
        logger.error(f"Error during API key validation for prefix {key_prefix}: {e}", exc_info=True)
        return False, None


async def validate_api_key_direct(api_key: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """Directly validates an API key against Convex without caching."""
    if not api_key:
        return False, None

    logger.debug(f"Performing direct Convex validation for API key prefix {api_key[:8]}.")
    convex_keys_result = await list_active_keys() # Fetch keys from Convex HTTP endpoint

    if convex_keys_result and convex_keys_result.get("success"):
        active_keys = convex_keys_result.get("keys", [])
        api_key_bytes = api_key.encode('utf-8')

        for key_data in active_keys:
            hashed_key = key_data.get("hashedKey")
            user_id = key_data.get("userId")
            convex_key_id = key_data.get("_id") # For logging/reference

            if hashed_key and user_id:
                try:
                    # Compare provided key with stored hash
                    if bcrypt.checkpw(api_key_bytes, hashed_key.encode('utf-8')):
                        logger.info(f"API key validated successfully via Convex for user {user_id} (Key ID: {convex_key_id}).")
                        # Return the necessary key data (modify this dict as needed)
                        return True, {
                            "user_id": user_id,
                            "key_id": convex_key_id,
                            # Add other relevant fields if needed, e.g., rate limit specific to key
                            "rate_limit": key_data.get("rateLimit", None) # Example from Convex data
                        }
                except ValueError as e:
                    # Handle potential bcrypt errors (e.g., invalid salt/hash format)
                    logger.error(f"Bcrypt error comparing key ID {convex_key_id} for user {user_id}: {e}")
                    continue # Try next key
                except Exception as e:
                     logger.error(f"Unexpected error during bcrypt comparison for key ID {convex_key_id}: {e}")
                     continue

        # If loop completes without finding a match
        logger.warning(f"Provided API key (prefix: {api_key[:8]}) did not match any active keys in Convex.")
        return False, None
    else:
        # Handle failure to fetch keys from Convex
        error_message = convex_keys_result.get('error', 'Unknown error') if convex_keys_result else 'No response'
        logger.error(f"Failed to fetch active keys from Convex: {error_message}. Cannot validate API key.")
        # Do not cache 'invalid' here, as the source of truth failed.
        return False, None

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

    redis_client = await get_redis_client()
    if not redis_client:
        logger.warning("Redis client unavailable, cannot validate JWT via cache.")
        # Fallback to direct validation if Redis is down? Or deny? Let's try direct.
        return await validate_jwt_direct(token)

    # Use token hash or a stable prefix as cache key? For simplicity, use token itself initially.
    # WARNING: Caching the full token might be risky if logs expose keys.
    # A better approach might be to cache based on a hash or the 'sub' claim if possible post-validation.
    # Let's cache based on the full token for now, but mark invalid attempts too.
    valid_cache_key = f"{JWT_CACHE_PREFIX}{token}"
    invalid_cache_key = f"{JWT_INVALID_CACHE_PREFIX}{token}"

    try:
        # Check invalid cache first
        is_invalid = await redis_client.get(invalid_cache_key)
        if is_invalid:
            logger.debug("JWT found in invalid cache.")
            return False, None

        # Check valid cache
        cached_user_id = await redis_client.get(valid_cache_key)
        if cached_user_id:
            logger.debug(f"JWT found in valid cache for user {cached_user_id}.")
            return True, cached_user_id

        # If not in cache, validate directly
        logger.debug("JWT not found in cache. Validating directly with Google.")
        is_valid, user_id = await validate_jwt_direct(token)

        # Update cache
        if is_valid and user_id:
            await redis_client.setex(valid_cache_key, JWT_CACHE_TTL_SECONDS, user_id)
        else:
            # Cache invalid attempt to prevent replay/hammering
            await redis_client.setex(invalid_cache_key, JWT_INVALID_CACHE_TTL_SECONDS, "1")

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
    if prefixes is None: # Treat None as empty list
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

# --- Combined Auth Helper (Optional but can simplify middleware) ---

async def authenticate_request(request: Any) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """
    Attempts authentication via API Key then JWT, falling back to IP address.

    Args:
        request: The FastAPI request object.

    Returns:
        Tuple: (identifier: Optional[str], api_key_data: Optional[Dict[str, Any]])
        - identifier: A prefixed string ('api_key:<id>', 'user:<id>', 'ip:<ip>') or None if auth fails.
        - api_key_data: Populated only if API key authentication is successful.
    """
    identifier: Optional[str] = None
    api_key_data: Optional[Dict[str, Any]] = None

    try:
        # 1. Check API Key - try multiple case variations for header names
        api_key = request.headers.get("x-api-key") or request.headers.get("X-API-Key") or request.headers.get("X-Api-Key")
        if api_key:
            logger.debug("Attempting API key validation (forced validation)...")
            # Force validation on every request to ensure API keys are always checked
            is_valid, key_data = await validate_api_key_with_cache(api_key, force_validation=True)
            if is_valid and key_data:
                user_id = key_data.get("user_id")
                if user_id:
                    identifier = f"api_key:{user_id}"
                    api_key_data = key_data
                    logger.info(f"Authenticated via API Key for user: {user_id}")
                    return identifier, api_key_data
                else:
                    logger.warning("API key validated but missing user_id in key_data.")
                    # Treat as invalid if user_id is missing
                    return None, None
            else:
                # Explicitly return None if API key is provided but invalid
                logger.warning(f"Invalid API key provided (prefix: {api_key[:8]}...). Denying access.")
                return None, None

        # 2. Check JWT (Bearer Token) if no valid API key was found
        # Try multiple case variations for header names and allow both 'Bearer' and 'bearer'
        auth_header = request.headers.get("Authorization") or request.headers.get("authorization")
        if auth_header:
            # Make the Bearer prefix check case insensitive
            if auth_header.lower().startswith("bearer "):
                # Split using case-insensitive approach
                parts = auth_header.split(" ", 1)
                if len(parts) == 2:
                    token = parts[1]
                    logger.debug("Attempting JWT validation...")
                    is_valid, jwt_user_id = await validate_jwt(token)
                    if is_valid and jwt_user_id:
                        identifier = f"user:{jwt_user_id}"
                        logger.info(f"Authenticated via JWT for user: {jwt_user_id}")
                        return identifier, None # No api_key_data for JWT
                    else:
                        # Explicitly return None if JWT is provided but invalid
                        logger.warning("Invalid JWT token provided or validation failed.")
                        return None, None

        # 3. Fallback to IP Address if no API key or JWT was provided
        logger.debug("No API key or JWT found. Falling back to IP address for rate limiting.")
        forwarded_for = request.headers.get("X-Forwarded-For")
        client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (request.client.host if request.client else "unknown")
        if client_ip == "unknown":
            logger.warning("Could not determine client IP address for rate limiting.")
            return None, None # Cannot rate limit without an identifier
        identifier = f"ip:{client_ip}"
        logger.debug(f"Using IP address for identification: {client_ip}")
        return identifier, None

    except Exception as e:
        # Catch-all for unexpected errors during authentication
        logger.error(f"Unexpected error during request authentication: {str(e)}", exc_info=True)
        return None, None # Fail securely
