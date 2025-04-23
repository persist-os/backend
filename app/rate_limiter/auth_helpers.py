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

try:
    # When imported as part of the package
    from ..convex_toolkit.api.api_keys import list_active_keys
except ImportError:
    # When run directly
    from app.convex_toolkit.api.api_keys import list_active_keys

try:
    # When imported as part of the package
    from .redis_client import get_redis_client, execute_with_retry
except ImportError:
    # When run directly
    from app.rate_limiter.redis_client import get_redis_client, execute_with_retry

logger = logging.getLogger(__name__)

# Failed authentication attempt tracking
AUTH_FAILURE_PREFIX = "auth_failure:"
AUTH_FAILURE_TTL_SECONDS = 3600  # Track failures for 1 hour
AUTH_FAILURE_MAX_ATTEMPTS = 10  # Block after this many failures


async def track_auth_failure(identifier: str) -> bool:
    """
    Track authentication failures for rate limiting purposes.
    Returns True if the identifier should be blocked.
    
    Args:
        identifier: A string identifier (IP address, partial API key, etc.)
    
    Returns:
        bool: True if the identifier has exceeded failure threshold
    """
    redis_client = await get_redis_client()
    if not redis_client:
        logger.warning("Redis unavailable for auth failure tracking")
        return False  # Can't track, so don't block
    
    key = f"{AUTH_FAILURE_PREFIX}{identifier}"
    
    try:
        # Increment failure counter and set expiry
        current_failures = await redis_client.incr(key)
        await redis_client.expire(key, AUTH_FAILURE_TTL_SECONDS)
        
        if current_failures >= AUTH_FAILURE_MAX_ATTEMPTS:
            logger.warning(f"Auth failure threshold exceeded for {identifier}")
            return True
            
        return False
    except Exception as e:
        logger.error(f"Error tracking auth failure: {e}")
        return False  # Don't block on errors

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
        # Check for IP rate limiting blocks first
        client_ip = _get_client_ip(request)
        if client_ip and await track_auth_failure(f"ip:{client_ip}"):
            logger.warning(f"Blocking request due to excessive auth failures from IP: {client_ip}")
            return None, None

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
                    # Track failure
                    if client_ip:
                        await track_auth_failure(f"ip:{client_ip}")
                    # Treat as invalid if user_id is missing
                    return None, None
            else:
                # Explicitly return None if API key is provided but invalid
                logger.warning(f"Invalid API key provided (prefix: {api_key[:8]}...). Denying access.")
                # Track failure
                if client_ip:
                    await track_auth_failure(f"ip:{client_ip}")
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
                        # Track failure
                        if client_ip:
                            await track_auth_failure(f"ip:{client_ip}")
                        return None, None

        # 3. Fallback to IP Address if no API key or JWT was provided
        logger.debug("No API key or JWT found. Falling back to IP address for rate limiting.")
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

def _get_client_ip(request: Any) -> Optional[str]:
    """
    Extract client IP address from request with various header checks
    
    Args:
        request: The FastAPI request object
        
    Returns:
        Optional[str]: The client IP address or None
    """
    try:
        # Try common proxy headers in order of preference
        headers_to_check = [
            "X-Forwarded-For",
            "CF-Connecting-IP",  # Cloudflare
            "X-Real-IP",
            "True-Client-IP"
        ]
        
        for header in headers_to_check:
            value = request.headers.get(header)
            if value:
                # For X-Forwarded-For, take the first IP in the list
                if header == "X-Forwarded-For":
                    return value.split(",")[0].strip()
                return value.strip()
        
        # Fall back to direct client IP
        if request.client and hasattr(request.client, "host"):
            return request.client.host
        
        return "unknown"
    except Exception as e:
        logger.error(f"Error extracting client IP: {e}")
        return "unknown"


