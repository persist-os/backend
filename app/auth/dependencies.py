import logging
from typing import Optional
from fastapi import Request, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from jwt.exceptions import PyJWTError
import os

# Configure logger
logger = logging.getLogger("auth")

# Create security scheme
security = HTTPBearer(auto_error=False)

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
            algorithms=["RS256"]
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
