import logging
from typing import Optional, Dict, Any, Tuple
from fastapi import Request, Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from jwt.exceptions import PyJWTError
import os

# Import the authentication helpers
from app.rate_limiter.api_utility import validate_api_key_with_cache
from app.rate_limiter.jwt_utility import validate_jwt

# Configure logger
logger = logging.getLogger("auth")
logger.setLevel(logging.DEBUG)  # Ensure debug logs are enabled

# Create security scheme
security = HTTPBearer(auto_error=False)

# API Key security scheme
class APIKeyHeader:
    def __init__(self, name: str = "x-api-key"):
        self.name = name
        self.possible_header_names = [
            "x-api-key", "X-API-Key", "x-api-key",
            "api-key", "Api-Key", "API-Key",
            "apikey", "ApiKey", "APIKey"
        ]

    async def __call__(self, request: Request) -> Optional[str]:
        logger.debug(f"🔍 Checking for API key in headers: {dict(request.headers)}")
        
        # First try exact header name matches
        for header_name in self.possible_header_names:
            api_key = request.headers.get(header_name)
            if api_key:
                logger.info(f"✅ Found API key in header '{header_name}' (prefix: {api_key[:8]}...)")
                return api_key
        
        # Then try case-insensitive matching for all headers
        for header_name, value in request.headers.items():
            header_lower = header_name.lower()
            if header_lower in ["x-api-key", "api-key", "apikey"]:
                logger.info(f"✅ Found API key in case-insensitive header '{header_name}' (prefix: {value[:8]}...)")
                return value
        
        logger.warning("❌ No API key found in any known header variations")
        return None

api_key_header = APIKeyHeader()


async def get_authenticated_user_id(
        request: Request,
        api_key: Optional[str] = Depends(api_key_header),
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> str:
    """
    Universal authentication dependency that checks both API key and JWT token.
    This should be used in all API routes to ensure proper authentication.
    
    Args:
        request: FastAPI request object
        api_key: API key from the x-api-key header
        credentials: Bearer token from the Authorization header
    
    Returns:
        str: Authenticated user ID
    
    Raises:
        HTTPException: If no valid authentication credentials are provided
    """
    user_id = None
    auth_method = None
    
    logger.debug(f"🔐 Starting authentication for request to {request.url.path}")
    logger.debug(f"📨 Headers received: {dict(request.headers)}")
    
    # First check API Key (preferred method)
    if api_key:
        try:
            # Import here to avoid circular imports
            from app.rate_limiter.api_utility import validate_api_key_with_cache
            
            logger.info(f"🔑 Attempting to validate API key (prefix: {api_key[:8]}...)")
            # Always force validation for route-level auth
            is_valid, key_data = await validate_api_key_with_cache(api_key, force_validation=True)
            
            if is_valid and key_data and "user_id" in key_data:
                user_id = key_data["user_id"]
                auth_method = "api_key"
                logger.info(f"✅ User authenticated via API key: {user_id}")
            else:
                logger.warning(f"❌ API key validation failed. Valid: {is_valid}, Data: {key_data}")
        except Exception as e:
            logger.error(f"💥 API key validation error: {str(e)}", exc_info=True)
    else:
        logger.debug("ℹ️ No API key found in request")
    
    # If API key didn't work, check JWT token
    if not user_id and credentials:
        try:
            token = credentials.credentials
            logger.info(f"🎟️ Found bearer token (prefix: {token[:8]}...)")
            
            # Import here to avoid circular imports
            from app.rate_limiter.jwt_utility import validate_jwt
            
            is_valid, jwt_user_id = await validate_jwt(token)
            if is_valid and jwt_user_id:
                user_id = jwt_user_id
                auth_method = "jwt"
                logger.info(f"✅ User authenticated via JWT: {user_id}")
            else:
                logger.warning(f"❌ JWT validation failed. Valid: {is_valid}, User ID: {jwt_user_id}")
        except Exception as e:
            logger.error(f"💥 JWT validation error: {str(e)}", exc_info=True)
    elif not credentials:
        logger.debug("ℹ️ No bearer token found in request")
    
    # If no valid authentication found, raise 401 Unauthorized
    if not user_id:
        logger.warning("❌ Authentication failed - no valid credentials found")
        logger.debug(f"📨 Final headers state: {dict(request.headers)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials or missing authentication",
            headers={"WWW-Authenticate": "Bearer, ApiKey"},
        )
    
    # Store auth info in request state for potential use in endpoints
    request.state.user_id = user_id
    request.state.auth_method = auth_method
    
    logger.info(f"✅ Authentication successful - User: {user_id}, Method: {auth_method}")
    return user_id


async def get_current_user(
        request: Request,
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> dict:
    """
    FastAPI dependency that extracts and validates the JWT token from the request.
    Can be used in route handlers to ensure the request has a valid user ID.

    Args:
        request: FastAPI request object
        credentials: Authorization credentials

    Returns:
        dict: User information extracted from the token

    Raises:
        HTTPException: If no valid token is provided or token is invalid
    """

    # Skip auth checks for test routes in development
    if _is_test_route(request.url.path):
        test_user_id = request.headers.get("user_id")
        if test_user_id:
            return {"user_id": test_user_id, "is_test_user": True}

    if not credentials:
        # Check for API key as fallback
        api_key = request.headers.get("X-API-Key") or request.headers.get("Api-Key")
        if api_key:
            # Validate API key against allowed keys
            valid_api_keys = os.getenv("VALID_API_KEYS", "").split(',')
            if api_key in valid_api_keys:
                # API keys should be mapped to service accounts in production
                return {"user_id": f"apikey_{api_key[:8]}", "is_service": True}

        # No valid authentication found
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        # Decode token without verification for development
        # In production, you would properly verify the signature
        # You would use proper key validation against Google Cloud pubkeys
        decoded_token = jwt.decode(
            token,
            options={"verify_signature": False},  # For development - REMOVE IN PRODUCTION
            algorithms=["RS256", "HS256"]  # Support both RS256 (Google) and HS256 (test tokens)
        )

        # Extract and format user information
        user_info = {}

        if "sub" in decoded_token:
            user_info["user_id"] = decoded_token["sub"]
        elif "user_id" in decoded_token:
            user_info["user_id"] = decoded_token["user_id"]
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: Missing user identifier",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Add other useful information from token
        if "email" in decoded_token:
            user_info["email"] = decoded_token["email"]
        if "name" in decoded_token:
            user_info["name"] = decoded_token["name"]

        return user_info

    except PyJWTError as e:
        logger.warning(f"Invalid JWT token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _is_test_route(path: str) -> bool:
    """Check if the path is a test/development route that allows alternative auth methods"""
    test_routes = [
        "/api/v1/test/",
        "/api/v1/debug/"
    ]
    return any(path.startswith(route) for route in test_routes)