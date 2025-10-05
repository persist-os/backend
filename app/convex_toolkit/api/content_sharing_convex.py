"""
Content Sharing Convex Toolkit
Universal sharing system for notes, projects, widgets, and conversations
"""

from typing import Dict, Any, List, Optional, Literal
from .base import call_convex_api, format_api_response
from app.convex_toolkit.convex_response_handler import unwrap_convex_response


ContentType = Literal["note", "project", "widget", "conversation"]
Permission = Literal["read", "edit"]


# ====================
# QUERY FUNCTIONS
# ====================

async def get_shared_with_me(
    user_id: str,
    content_type: Optional[ContentType] = None
) -> Dict[str, Any]:
    """
    Get all content shared with a user.
    
    Args:
        user_id: User ID to get shared content for
        content_type: Optional filter by content type
        
    Returns:
        Response with list of shared content items
    """
    try:
        args = {
            "userId": user_id,
        }
        
        if content_type:
            args["contentType"] = content_type
        
        response = await call_convex_api(
            path="api/contentSharing/getSharedWithMe",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="get_shared_with_me")
    except Exception as e:
        return format_api_response(False, error=f"Failed to get shared content: {str(e)}")


async def get_content_shared_users(
    user_id: str,
    content_type: ContentType,
    content_id: str
) -> Dict[str, Any]:
    """
    Get all users who have access to specific content.
    
    Args:
        user_id: User ID making the request
        content_type: Type of content
        content_id: Content ID
        
    Returns:
        Response with list of users who have access
    """
    try:
        response = await call_convex_api(
            path="api/contentSharing/getContentSharedUsers",
            method="POST",
            args={
                "userId": user_id,
                "contentType": content_type,
                "contentId": content_id,
            }
        )
        
        return unwrap_convex_response(response, context="get_content_shared_users")
    except Exception as e:
        return format_api_response(False, error=f"Failed to get shared users: {str(e)}")


async def get_my_shared_content(
    user_id: str,
    content_type: Optional[ContentType] = None
) -> Dict[str, Any]:
    """
    Get all content that a user has shared with others.
    
    Args:
        user_id: User ID to get shared content for
        content_type: Optional filter by content type
        
    Returns:
        Response with list of content items shared by user
    """
    try:
        args = {
            "userId": user_id,
        }
        
        if content_type:
            args["contentType"] = content_type
        
        response = await call_convex_api(
            path="api/contentSharing/getMySharedContent",
            method="POST",
            args=args
        )
        
        return unwrap_convex_response(response, context="get_my_shared_content")
    except Exception as e:
        return format_api_response(False, error=f"Failed to get my shared content: {str(e)}")


async def check_content_access(
    user_id: str,
    content_type: ContentType,
    content_id: str
) -> Dict[str, Any]:
    """
    Check if a user has access to specific content.
    
    Args:
        user_id: User ID to check access for
        content_type: Type of content
        content_id: Content ID
        
    Returns:
        Response with access information (hasAccess, permission, isOwner)
    """
    try:
        response = await call_convex_api(
            path="api/contentSharing/checkContentAccess",
            method="POST",
            args={
                "userId": user_id,
                "contentType": content_type,
                "contentId": content_id,
            }
        )
        
        return unwrap_convex_response(response, context="check_content_access")
    except Exception as e:
        return format_api_response(False, error=f"Failed to check content access: {str(e)}")


# ====================
# MUTATION FUNCTIONS
# ====================

async def share_content(
    user_id: str,
    content_type: ContentType,
    content_id: str,
    friend_user_id: str,
    permission: Permission
) -> Dict[str, Any]:
    """
    Share content with another user.
    
    Args:
        user_id: User ID sharing the content
        content_type: Type of content
        content_id: Content ID
        friend_user_id: User ID to share with
        permission: Permission level (read or edit)
        
    Returns:
        Response with success status and message
    """
    try:
        response = await call_convex_api(
            path="api/contentSharing/share",
            method="POST",
            args={
                "userId": user_id,
                "contentType": content_type,
                "contentId": content_id,
                "friendUserId": friend_user_id,
                "permission": permission,
            }
        )
        
        return unwrap_convex_response(response, context="share_content")
    except Exception as e:
        return format_api_response(False, error=f"Failed to share content: {str(e)}")


async def update_content_permission(
    user_id: str,
    content_type: ContentType,
    content_id: str,
    target_user_id: str,
    new_permission: Permission
) -> Dict[str, Any]:
    """
    Update permission for shared content.
    
    Args:
        user_id: User ID making the change (must be owner)
        content_type: Type of content
        content_id: Content ID
        target_user_id: User ID whose permission to update
        new_permission: New permission level (read or edit)
        
    Returns:
        Response with success status and message
    """
    try:
        response = await call_convex_api(
            path="api/contentSharing/updatePermission",
            method="POST",
            args={
                "userId": user_id,
                "contentType": content_type,
                "contentId": content_id,
                "targetUserId": target_user_id,
                "newPermission": new_permission,
            }
        )
        
        return unwrap_convex_response(response, context="update_content_permission")
    except Exception as e:
        return format_api_response(False, error=f"Failed to update permission: {str(e)}")


async def revoke_content_access(
    user_id: str,
    content_type: ContentType,
    content_id: str,
    target_user_id: str
) -> Dict[str, Any]:
    """
    Revoke access to shared content.
    
    Args:
        user_id: User ID making the change (must be owner)
        content_type: Type of content
        content_id: Content ID
        target_user_id: User ID whose access to revoke
        
    Returns:
        Response with success status and message
    """
    try:
        response = await call_convex_api(
            path="api/contentSharing/revoke",
            method="POST",
            args={
                "userId": user_id,
                "contentType": content_type,
                "contentId": content_id,
                "targetUserId": target_user_id,
            }
        )
        
        return unwrap_convex_response(response, context="revoke_content_access")
    except Exception as e:
        return format_api_response(False, error=f"Failed to revoke access: {str(e)}")


# ====================
# CONVENIENCE FUNCTIONS
# ====================

async def share_note(
    user_id: str,
    note_id: str,
    friend_user_id: str,
    permission: Permission = "read"
) -> Dict[str, Any]:
    """Convenience function to share a note."""
    return await share_content(user_id, "note", note_id, friend_user_id, permission)


async def share_project(
    user_id: str,
    project_id: str,
    friend_user_id: str,
    permission: Permission = "read"
) -> Dict[str, Any]:
    """Convenience function to share a project."""
    return await share_content(user_id, "project", project_id, friend_user_id, permission)


async def share_widget(
    user_id: str,
    widget_id: str,
    friend_user_id: str,
    permission: Permission = "read"
) -> Dict[str, Any]:
    """Convenience function to share a widget."""
    return await share_content(user_id, "widget", widget_id, friend_user_id, permission)


async def share_conversation(
    user_id: str,
    conversation_id: str,
    friend_user_id: str,
    permission: Permission = "read"
) -> Dict[str, Any]:
    """Convenience function to share a conversation."""
    return await share_content(user_id, "conversation", conversation_id, friend_user_id, permission)


async def get_shared_notes(user_id: str) -> Dict[str, Any]:
    """Get all notes shared with user."""
    return await get_shared_with_me(user_id, "note")


async def get_shared_projects(user_id: str) -> Dict[str, Any]:
    """Get all projects shared with user."""
    return await get_shared_with_me(user_id, "project")


async def get_shared_widgets(user_id: str) -> Dict[str, Any]:
    """Get all widgets shared with user."""
    return await get_shared_with_me(user_id, "widget")


async def get_shared_conversations(user_id: str) -> Dict[str, Any]:
    """Get all conversations shared with user."""
    return await get_shared_with_me(user_id, "conversation")

