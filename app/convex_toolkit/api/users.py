from typing import Dict, Any, Optional, List
from .base import call_convex_api
import logging
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)
import asyncio


async def list_users() -> Dict[str, Any]:
    """
    List all users from the Convex backend.
    """
    return await call_convex_api("api/users", method="GET")


async def get_user_by_id(user_id: str) -> Dict[str, Any]:
    """
    Get a user by their ID from the Convex backend.
    """
    path = f"api/users/{user_id}"
    logger.debug(f"Fetching user data from Convex for user_id: {sanitize_user_id_for_log(user_id)}")
    return await call_convex_api(path, method="GET")


async def get_user_by_email(email: str) -> Dict[str, Any]:
    """
    Get a user by their email from the Convex backend.
    """
    path = f"api/users/email/{email}"
    return await call_convex_api(path, method="GET")


async def create_user(name: str, email: str, image: Optional[str] = None, user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Create a new user in the Convex backend.
    """
    args = {"name": name, "email": email}
    if image is not None:
        args["image"] = image
    if user_id is not None:
        args["userId"] = user_id
    
    result = await call_convex_api("api/users", method="POST", args=args)
    
    # Trigger welcome email for new user if creation was successful
    if result.get("success") and not result.get("alreadyExisted"):
        try:
            from app.routes.user_email_hooks import trigger_welcome_email_for_new_user_sync
            actual_user_id = user_id or result.get("userId", "")
            email_result = trigger_welcome_email_for_new_user_sync(
                user_id=actual_user_id,
                user_name=name,
                user_email=email
            )
            logger.info(f"Welcome email triggered for new user {actual_user_id}: {email_result}")
        except Exception as email_error:
            actual_user_id = user_id or result.get("userId", "")
            logger.error(f"Failed to trigger welcome email for new user {actual_user_id}: {email_error}")
            # Don't fail the user creation if email fails
    
    return result


async def update_user(user_id: str, name: Optional[str] = None, email: Optional[str] = None, image: Optional[str] = None) -> Dict[str, Any]:
    """
    Update a user's information in the Convex backend.
    """
    args = {"userId": user_id}
    if name is not None:
        args["name"] = name
    if email is not None:
        args["email"] = email
    if image is not None:
        args["image"] = image
    path = f"api/users/{user_id}"
    return await call_convex_api(path, method="PATCH", args=args)

async def save_insights(user_id: str, insights: List[Dict[str, str]], greetings: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Save ambient insights for a user in the Convex backend.
    
    Args:
        user_id: The ID of the user
        insights: List of insight objects containing:
            - title: str
            - content: str
            - category: str
            - recommendation: str
        greetings: Optional list of 3 sophisticated greetings
    
    Returns:
        Dictionary containing the result of the operation
    """
    path = f"api/users/{user_id}/save_insights"
    args = {"insights": insights}
    if greetings:
        args["greetings"] = greetings
    return await call_convex_api(path, method="POST", args=args)

async def get_ambient_data_bundle(user_id: str) -> Dict[str, Any]:
    """
    Fetch the ambient data bundle for a user from the Convex backend.
    This includes conversations, notes, YouTube analyses, persona, and ambient insights.
    """
    path = f"api/users/{user_id}/ambient-data-bundle"
    return await call_convex_api(path, method="GET")


# Gmail quota optimization functions

async def get_last_gmail_fetch(user_id: str) -> Dict[str, Any]:
    """
    Get the last Gmail fetch timestamp for a user from Convex.
    
    Args:
        user_id: The user's ID in our system
        
    Returns:
        Dict containing the timestamp or None if not set
    """
    return await call_convex_api(f"api/query/getLastGmailFetch", method="POST", args={"userId": user_id})


async def update_last_gmail_fetch(user_id: str, timestamp: Optional[int] = None) -> Dict[str, Any]:
    """
    Update the last Gmail fetch timestamp for a user in Convex.
    
    Args:
        user_id: The user's ID in our system
        timestamp: Unix timestamp of last fetch (defaults to current time)
        
    Returns:
        Dict containing the operation result
    """
    args = {"userId": user_id}
    if timestamp is not None:
        args["timestamp"] = timestamp
        
    return await call_convex_api(f"api/mutation/updateLastGmailFetch", method="POST", args=args)


