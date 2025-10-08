"""
User email hooks for HeyContent.
Hooks into user creation and persona creation flows to automatically send welcome emails.
"""

import logging
from typing import Dict, Any, Optional
import asyncio

from app.utility.task_enqueue import enqueue_welcome_email_task, enqueue_persona_welcome_email_task
from app.convex_toolkit.api.users import get_user_by_id

logger = logging.getLogger(__name__)

async def trigger_welcome_email_for_new_user(user_id: str, user_name: str, user_email: str) -> Dict[str, Any]:
    """
    Trigger a welcome email for a newly created user.
    
    This function is called when a new user is created to automatically send them a welcome email.
    
    Args:
        user_id: The user's ID
        user_name: The user's name
        user_email: The user's email address
        
    Returns:
        Dict containing the result of the email task enqueuing
    """
    try:
        logger.info(f"Triggering welcome email for new user {user_id} (email length: {len(user_email)} chars)")
        
        # Validate inputs
        if not user_id or not user_name or not user_email:
            logger.error(f"Invalid user data for welcome email: user_id={user_id}, user_name_length={len(user_name) if user_name else 0}, user_email_length={len(user_email) if user_email else 0}")
            return {
                "success": False,
                "error": "Invalid user data - missing required fields"
            }
        
        # Enqueue the welcome email task
        result = enqueue_welcome_email_task(
            user_id=user_id,
            user_name=user_name,
            user_email=user_email
        )
        
        if result["success"]:
            logger.info(f"Welcome email task enqueued successfully for user {user_id}")
            return {
                "success": True,
                "message": "Welcome email task enqueued successfully",
                "task_id": result.get("task_id"),
                "user_id": user_id,
                "email_type": "welcome_email"
            }
        else:
            logger.error(f"Failed to enqueue welcome email task for user {user_id}: {result.get('error')}")
            return {
                "success": False,
                "error": result.get("error", "Failed to enqueue welcome email task"),
                "user_id": user_id
            }
            
    except Exception as e:
        logger.error(f"Error triggering welcome email for user {user_id}: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Failed to trigger welcome email: {str(e)}",
            "user_id": user_id
        }

async def trigger_persona_welcome_email(user_id: str, persona_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    ⚠️ DEPRECATED: Persona welcome email system - SCHEDULED FOR REMOVAL
    
    This function is part of the old persona system and should be replaced with 
    crystal-based welcome emails or removed entirely.
    
    TODO: Remove this function after confirming no active usage
    TODO: Replace with crystal-based welcome email system if needed
    
    @deprecated Use crystal system for user onboarding emails
    """
    try:
        logger.info(f"Triggering persona welcome email for user {user_id}")
        
        # Validate inputs
        if not user_id or not persona_data:
            logger.error(f"Invalid data for persona welcome email: user_id={user_id}, persona_data={bool(persona_data)}")
            return {
                "success": False,
                "error": "Invalid data - missing required fields"
            }
        
        # Get user information from Convex
        try:
            user_response = await get_user_by_id(user_id)
            
            if not user_response or not user_response.get("success"):
                logger.error(f"Failed to get user data for persona welcome email: {user_response}")
                return {
                    "success": False,
                    "error": "Failed to retrieve user data",
                    "user_id": user_id
                }
            
            user_data = user_response.get("data", {})
            user_name = user_data.get("name", "Creator")
            user_email = user_data.get("email")
            
            if not user_email:
                logger.error(f"No email found for user {user_id}")
                return {
                    "success": False,
                    "error": "No email found for user",
                    "user_id": user_id
                }
                    
        except Exception as e:
            logger.error(f"Error retrieving user data for persona welcome email: {e}")
            return {
                "success": False,
                "error": f"Failed to retrieve user data: {str(e)}",
                "user_id": user_id
            }
        
        # Enqueue the persona welcome email task
        result = enqueue_persona_welcome_email_task(
            user_id=user_id,
            user_name=user_name,
            user_email=user_email,
            persona_data=persona_data
        )
        
        if result["success"]:
            logger.info(f"Persona welcome email task enqueued successfully for user {user_id}")
            return {
                "success": True,
                "message": "Persona welcome email task enqueued successfully",
                "task_id": result.get("task_id"),
                "user_id": user_id,
                "email_type": "persona_welcome_email"
            }
        else:
            logger.error(f"Failed to enqueue persona welcome email task for user {user_id}: {result.get('error')}")
            return {
                "success": False,
                "error": result.get("error", "Failed to enqueue persona welcome email task"),
                "user_id": user_id
            }
            
    except Exception as e:
        logger.error(f"Error triggering persona welcome email for user {user_id}: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Failed to trigger persona welcome email: {str(e)}",
            "user_id": user_id
        }

def trigger_welcome_email_for_new_user_sync(user_id: str, user_name: str, user_email: str) -> Dict[str, Any]:
    """
    Synchronous wrapper for triggering welcome email for new user.
    
    This function can be called from synchronous contexts and will handle the async execution.
    
    Args:
        user_id: The user's ID
        user_name: The user's name
        user_email: The user's email address
        
    Returns:
        Dict containing the result of the email task enqueuing
    """
    try:
        # Get or create event loop
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        # Run the async function
        if loop.is_running():
            # If we're in an async context, create a task
            task = asyncio.create_task(trigger_welcome_email_for_new_user(user_id, user_name, user_email))
            return {"success": True, "message": "Welcome email task created", "async_task": task}
        else:
            # If we're in a sync context, run the coroutine
            return loop.run_until_complete(trigger_welcome_email_for_new_user(user_id, user_name, user_email))
            
    except Exception as e:
        logger.error(f"Error in synchronous welcome email trigger: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Failed to trigger welcome email: {str(e)}",
            "user_id": user_id
        }

def trigger_persona_welcome_email_sync(user_id: str, persona_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    ⚠️ DEPRECATED: Synchronous persona welcome email - SCHEDULED FOR REMOVAL
    
    This function is part of the old persona system and should be replaced with 
    crystal-based welcome emails or removed entirely.
    
    TODO: Remove this function after confirming no active usage
    TODO: Replace with crystal-based welcome email system if needed
    
    @deprecated Use crystal system for user onboarding emails
    """
    try:
        # Get or create event loop
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        # Run the async function
        if loop.is_running():
            # If we're in an async context, create a task
            task = asyncio.create_task(trigger_persona_welcome_email(user_id, persona_data))
            return {"success": True, "message": "Persona welcome email task created", "async_task": task}
        else:
            # If we're in a sync context, run the coroutine
            return loop.run_until_complete(trigger_persona_welcome_email(user_id, persona_data))
            
    except Exception as e:
        logger.error(f"Error in synchronous persona welcome email trigger: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Failed to trigger persona welcome email: {str(e)}",
            "user_id": user_id
        } 