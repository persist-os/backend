"""
Content Sharing Routes
Universal sharing endpoints for notes, projects, widgets, and conversations
"""

from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional, Literal
from app.convex_toolkit.api.content_sharing_convex import (
    get_shared_with_me,
    get_content_shared_users,
    get_my_shared_content,
    check_content_access,
    share_content,
    update_content_permission,
    revoke_content_access,
)
from app.auth.auth_service import auth_service

router = APIRouter()

# Type definitions
ContentType = Literal["note", "project", "widget", "conversation"]
Permission = Literal["read", "edit"]


# ====================
# REQUEST MODELS
# ====================

class ShareContentRequest(BaseModel):
    """Request model for sharing content."""
    content_type: ContentType = Field(..., description="Type of content to share")
    content_id: str = Field(..., description="ID of content to share")
    friend_user_id: str = Field(..., description="User ID to share with")
    permission: Permission = Field(default="read", description="Permission level")


class UpdatePermissionRequest(BaseModel):
    """Request model for updating permissions."""
    content_type: ContentType = Field(..., description="Type of content")
    content_id: str = Field(..., description="ID of content")
    target_user_id: str = Field(..., description="User ID whose permission to update")
    new_permission: Permission = Field(..., description="New permission level")


class RevokeAccessRequest(BaseModel):
    """Request model for revoking access."""
    content_type: ContentType = Field(..., description="Type of content")
    content_id: str = Field(..., description="ID of content")
    target_user_id: str = Field(..., description="User ID whose access to revoke")


class CheckAccessRequest(BaseModel):
    """Request model for checking access."""
    content_type: ContentType = Field(..., description="Type of content")
    content_id: str = Field(..., description="ID of content")


class GetSharedUsersRequest(BaseModel):
    """Request model for getting shared users."""
    content_type: ContentType = Field(..., description="Type of content")
    content_id: str = Field(..., description="ID of content")


# ====================
# QUERY ENDPOINTS
# ====================

@router.get("/shared-with-me")
async def get_shared_with_me_endpoint(
    request: Request,
    content_type: Optional[ContentType] = None
):
    """
    Get all content shared with the current user.
    
    Query Parameters:
        - content_type: Optional filter by content type
    """
    # Authenticate request
    auth_result = await auth_service.authenticate_request(request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    result = await get_shared_with_me(user_id, content_type)
    
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to get shared content")
        )
    
    return {
        "success": True,
        "data": result.get("data", [])
    }


@router.get("/my-shared-content")
async def get_my_shared_content_endpoint(
    request: Request,
    content_type: Optional[ContentType] = None
):
    """
    Get all content that the current user has shared with others.
    
    Query Parameters:
        - content_type: Optional filter by content type
    """
    # Authenticate request
    auth_result = await auth_service.authenticate_request(request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    result = await get_my_shared_content(user_id, content_type)
    
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to get shared content")
        )
    
    return {
        "success": True,
        "data": result.get("data", [])
    }


@router.post("/check-access")
async def check_access_endpoint(
    request: Request,
    body: CheckAccessRequest
):
    """
    Check if the current user has access to specific content.
    """
    # Authenticate request
    auth_result = await auth_service.authenticate_request(request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    result = await check_content_access(
        user_id,
        body.content_type,
        body.content_id
    )
    
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to check access")
        )
    
    return {
        "success": True,
        "data": result.get("data", {})
    }


@router.post("/get-shared-users")
async def get_shared_users_endpoint(
    request: Request,
    body: GetSharedUsersRequest
):
    """
    Get all users who have access to specific content.
    """
    # Authenticate request
    auth_result = await auth_service.authenticate_request(request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    result = await get_content_shared_users(
        user_id,
        body.content_type,
        body.content_id
    )
    
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to get shared users")
        )
    
    return {
        "success": True,
        "data": result.get("data", [])
    }


# ====================
# MUTATION ENDPOINTS
# ====================

@router.post("/share")
async def share_content_endpoint(
    request: Request,
    body: ShareContentRequest
):
    """
    Share content with another user.
    """
    # Authenticate request
    auth_result = await auth_service.authenticate_request(request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    result = await share_content(
        user_id,
        body.content_type,
        body.content_id,
        body.friend_user_id,
        body.permission
    )
    
    # Share function returns direct success/message structure
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to share content")
        )
    
    return result


@router.post("/update-permission")
async def update_permission_endpoint(
    request: Request,
    body: UpdatePermissionRequest
):
    """
    Update permission for shared content.
    """
    # Authenticate request
    auth_result = await auth_service.authenticate_request(request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    result = await update_content_permission(
        user_id,
        body.content_type,
        body.content_id,
        body.target_user_id,
        body.new_permission
    )
    
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to update permission")
        )
    
    return result


@router.post("/revoke")
async def revoke_access_endpoint(
    request: Request,
    body: RevokeAccessRequest
):
    """
    Revoke access to shared content.
    """
    # Authenticate request
    auth_result = await auth_service.authenticate_request(request)
    user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    result = await revoke_content_access(
        user_id,
        body.content_type,
        body.content_id,
        body.target_user_id
    )
    
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to revoke access")
        )
    
    return result


# ====================
# CONVENIENCE ENDPOINTS
# ====================

@router.get("/shared-notes")
async def get_shared_notes_endpoint(request: Request):
    """Get all notes shared with the current user."""
    return await get_shared_with_me_endpoint(request, "note")


@router.get("/shared-projects")
async def get_shared_projects_endpoint(request: Request):
    """Get all projects shared with the current user."""
    return await get_shared_with_me_endpoint(request, "project")


@router.get("/shared-widgets")
async def get_shared_widgets_endpoint(request: Request):
    """Get all widgets shared with the current user."""
    return await get_shared_with_me_endpoint(request, "widget")


@router.get("/shared-conversations")
async def get_shared_conversations_endpoint(request: Request):
    """Get all conversations shared with the current user."""
    return await get_shared_with_me_endpoint(request, "conversation")

