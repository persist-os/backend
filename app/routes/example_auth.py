from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
import jwt
import time
import os

from app.auth.dependencies import get_current_user
from app.convex_toolkit.api.api_keys import generate_api_key, get_user_keys, revoke_api_key

router = APIRouter()


class UserResponse(BaseModel):
    user_id: str
    message: str
    authenticated: bool = True
    user_info: Dict[str, Any] = {}


@router.get("/me", response_model=UserResponse)
async def get_user_info(current_user: dict = Depends(get_current_user)):
    """
    Get information about the currently authenticated user.
    This endpoint requires a valid Bearer token authentication.
    """
    return UserResponse(
        user_id=current_user.get("user_id", "unknown"),
        message="Successfully authenticated",
        authenticated=True,
        user_info=current_user
    )


@router.post("/protected-action", response_model=UserResponse)
async def perform_protected_action(
        action_type: str,
        current_user: dict = Depends(get_current_user)
):
    """
    Perform an action that requires authentication.
    This endpoint demonstrates how to use the authentication dependency.

    Args:
        action_type: The type of action to perform
        current_user: User information from the token (injected by dependency)
    """
    # The request will not reach this point without valid authentication
    # due to the get_current_user dependency

    return UserResponse(
        user_id=current_user.get("user_id", "unknown"),
        message=f"Action '{action_type}' performed successfully",
        authenticated=True,
        user_info=current_user
    )


class TestTokenResponse(BaseModel):
    token: str
    user_id: str
    expires_at: int
    instructions: str


@router.get("/debug-auth")
async def debug_auth(request: Request):
    """
    Debug endpoint to check what authentication headers are being received.
    This endpoint doesn't require authentication and will return information about your request.
    """
    # Get all headers
    headers = dict(request.headers.items())
    
    # Check for authorization header
    auth_header = headers.get("authorization", "Not present")
    api_key_header = headers.get("x-api-key", headers.get("X-API-Key", "Not present"))
    
    # Return debug information
    return {
        "auth_header": auth_header,
        "api_key_header": api_key_header,
        "all_headers": headers,
        "client_host": request.client.host if request.client else "Unknown",
        "url_path": request.url.path
    }


@router.get("/test-token/{user_id}", response_model=TestTokenResponse)
async def get_test_token(user_id: str):
    """
    Generate a test JWT token for the specified user ID.
    This endpoint is for development testing only, but is accessible without authentication.
    
    IMPORTANT: This is the entry point to get your first token. After using this endpoint 
    to get a token, use that token to authenticate to other endpoints including API key generation.
    
    Usage:
    1. Call this endpoint with your user ID
    2. Use the returned token as a Bearer token in the Authorization header
    3. Once authenticated, use the /api/v1/auth/users/{user_id}/api-key endpoint to generate an API key
    
    Args:
        user_id: The user ID to include in the token
        
    Returns:
        A JWT token for testing API endpoints that require authentication
    """
    # Check if we're in development mode
    if os.getenv("ENVIRONMENT", "development").lower() != "development":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only available in development mode"
        )
    
    # Create a simple JWT token
    expiration = int(time.time()) + 3600  # 1 hour expiration
    payload = {
        "sub": user_id,
        "name": f"Test User {user_id[:6]}",
        "email": f"test-{user_id[:6]}@example.com",
        "iat": int(time.time()),
        "exp": expiration
    }
    
    # Create token without signature for testing only
    token = jwt.encode(payload, "development-secret-key", algorithm="HS256")
    
    return TestTokenResponse(
        token=token,
        user_id=user_id,
        expires_at=expiration,
        instructions="Use this token in Swagger UI by clicking 'Authorize' and entering 'Bearer ' + token"
    )


class ApiKeyRequest(BaseModel):
    scopes: Optional[List[str]] = None
    rate_tier: Optional[str] = None


class ApiKeyResponse(BaseModel):
    success: bool
    data: Dict[str, Any] = {}
    error: Optional[str] = None


@router.get("/users/{user_id}/api-key", response_model=ApiKeyResponse)
async def get_user_api_key(
    user_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Get API key for a specified user.
    
    Args:
        user_id: The ID of the user to get API keys for
        current_user: User information from the token (injected by dependency)
    """
    # Use the new dedicated function for fetching user keys
    user_keys = await get_user_keys(user_id)
    
    return ApiKeyResponse(
        success=True,
        data={"keys": user_keys}
    )


@router.post("/users/{user_id}/api-key", response_model=ApiKeyResponse)
async def create_api_key_for_user(
    user_id: str,
    request: ApiKeyRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Generate a new API key for the specified user.
    
    Args:
        user_id: The ID of the user to create the API key for
        request: Contains optional scopes and rate tier for the API key
        current_user: User information from the token (injected by dependency)
    """
    result = await generate_api_key(
        user_id=user_id, 
        scopes=request.scopes, 
        rate_tier=request.rate_tier
    )
    
    if "error" in result:
        return ApiKeyResponse(
            success=False,
            error=result.get("error"),
            data=result
        )
    
    return ApiKeyResponse(
        success=True,
        data=result
    )


@router.delete("/api-keys/{key_id}", response_model=ApiKeyResponse)
async def delete_api_key(
    key_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Revoke an API key by its ID.
    
    Args:
        key_id: The ID of the API key to revoke
        current_user: User information from the token (injected by dependency)
    """
    result = await revoke_api_key(key_id)
    
    if "error" in result:
        return ApiKeyResponse(
            success=False,
            error=result.get("error"),
            data=result
        )
    
    return ApiKeyResponse(
        success=True,
        data=result
    )


@router.get("/test-generate-api-key/{user_id}")
async def generate_test_api_key(user_id: str):
    """
    Generate a test API key for development purposes.
    This endpoint is for development testing only.
    
    IMPORTANT: This endpoint should never be enabled in production.
    
    Args:
        user_id: The user ID to generate the key for
        
    Returns:
        The generated API key details
    """
    # Check if we're in development mode
    if os.getenv("ENVIRONMENT", "development").lower() != "development":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only available in development mode"
        )
    
    # Generate API key for testing
    result = await generate_api_key(
        user_id=user_id, 
        scopes=["all"], 
        rate_tier="unlimited"
    )
    
    if "error" in result:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate API key: {result.get('error')}"
        )
    
    return result