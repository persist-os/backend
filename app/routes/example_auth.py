from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import Dict, Any

from app.auth.dependencies import get_current_user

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
