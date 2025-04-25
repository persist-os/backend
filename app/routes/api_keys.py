import logging
from fastapi import APIRouter, Request, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List

from app.auth.auth_service import auth_service
from app.auth.api_keys.jwt_utils import validate_firebase_jwt, FIREBASE_INITIALIZED

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api-keys", tags=["API Keys"])

# Response Models
class ApiKeyResponse(BaseModel):
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class ApiKeyRequest(BaseModel):
    scopes: List[str] = Field(
        default=["all"],
        description="Permission scopes for this API key"
    )
    rate_tier: str = Field(
        default="standard",
        description="Rate limiting tier (standard, premium, unlimited)"
    )

# Routes
@router.post("/", response_model=ApiKeyResponse)
async def create_api_key(
    request: ApiKeyRequest,
    http_request: Request
):
    """
    Generate a new API key for the authenticated user.
    The raw API key is only returned once at creation time.
    
    Note: When Firebase is configured, this endpoint requires JWT authentication.
    If Firebase is not configured or JWT validation fails, the request will be rejected.
    """
    user_id = None
    
    # Extract token from Authorization header
    auth_header = http_request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Bearer token required."
        )
        
    token = auth_header.split(" ", 1)[1]
    
    # Try JWT validation if Firebase is initialized
    if FIREBASE_INITIALIZED:
        logger.debug("Attempting JWT validation for API key creation")
        is_valid, jwt_user_id = await validate_firebase_jwt(token)
        if is_valid and jwt_user_id:
            user_id = jwt_user_id
            logger.info(f"JWT validation successful for user {user_id}")
        else:
            # JWT validation failed
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid JWT token. Authentication failed."
            )
    else:
        # Firebase not initialized, try API key authentication as fallback
        try:
            logger.debug("Firebase not initialized, falling back to API key authentication")
            user_id = await auth_service.authenticate_request(http_request)
            logger.info(f"API key authentication successful for user {user_id}")
        except HTTPException as e:
            # If API key validation fails, raise a more detailed error
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed. Firebase is not configured and API key validation failed."
            )
    
    # Generate API key with authenticated user_id
    result = await auth_service.generate_key(
        user_id=user_id,
        scopes=request.scopes,
        rate_tier=request.rate_tier
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error", "Failed to generate API key")
        )
    
    return ApiKeyResponse(
        success=True,
        data={
            "key": result["key"],  # Raw key - only available at creation
            "key_id": result["key_id"],
            "scopes": result["scopes"],
            "rate_tier": result["rate_tier"]
        }
    )

@router.get("/", response_model=ApiKeyResponse)
async def list_api_keys(
    request: Request
):
    """
    List all API keys belonging to the authenticated user.
    Does not include raw key values, only metadata.
    """
    # Authenticate the request directly
    authenticated_user_id = await auth_service.authenticate_request(request)
    
    result = await auth_service.get_keys(user_id=authenticated_user_id)
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error", "Failed to retrieve API keys")
        )
    
    return ApiKeyResponse(
        success=True,
        data={"keys": result["keys"]}
    )

@router.delete("/{key_id}", response_model=ApiKeyResponse)
async def delete_api_key(
    key_id: str,
    request: Request
):
    """
    Revoke an API key by its ID.
    Verifies the key belongs to the authenticated user before deletion.
    """
    # Authenticate the request directly
    authenticated_user_id = await auth_service.authenticate_request(request)
    
    result = await auth_service.revoke_key(
        user_id=authenticated_user_id,
        key_id=key_id
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error", "Failed to revoke API key")
        )
    
    return ApiKeyResponse(
        success=True,
        data={"message": result["message"]}
    )

# Optional: Health/validation endpoint
@router.get("/validate", response_model=ApiKeyResponse)
async def validate_current_key(
    request: Request
):
    """
    Validate the current API key or authentication method.
    Useful for clients to verify their credentials.
    """
    # Authenticate the request directly
    authenticated_user_id = await auth_service.authenticate_request(request)
    
    return ApiKeyResponse(
        success=True,
        data={
            "user_id": authenticated_user_id,
            "valid": True
        }
    ) 