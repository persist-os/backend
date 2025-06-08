from typing import Dict, Any, Optional, List
import asyncio
import logging
from .base import call_convex_api

logger = logging.getLogger(__name__)


async def create_conversation(user_id: str, title: str, messages: list) -> Dict[str, Any]:
    """
    Create a new conversation in Convex.
    
    Args:
        user_id (str): The ID of the user creating the conversation
        title (str): The title of the conversation
        messages (list): List of messages to initialize the conversation with
        
    Returns:
        Dict[str, Any]: The created conversation data
    """
    try:
        logger.info(f"[create_conversation] Creating conversation for user {user_id} with title: {title}")
        logger.info(f"[create_conversation] Messages to create: {len(messages)} messages")
        
        # Call the Convex API asynchronously
        result = await call_convex_api(
            path=f"api/users/{user_id}/create_conversation",
            method="POST",
            args={
                "userId": user_id,
                "title": title,
                "messages": messages
            }
        )
        
        logger.info(f"[create_conversation] Convex response: {result!r}")
        
        if not result:
            logger.error(f"[create_conversation] Empty response from Convex API")
            return {"success": False, "error": "Empty response from Convex"}
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[create_conversation] Convex API error: {result.get('error')}")
            
        return result
        
    except Exception as e:
        logger.error(f"[create_conversation] Exception during conversation creation: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}


async def add_message_to_conversation(
    user_id: str, 
    conversation_id: str, 
    message: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Add a message to an existing conversation in Convex.
    
    Args:
        user_id (str): The ID of the user adding the message
        conversation_id (str): The ID of the conversation to add the message to
        message (Dict[str, Any]): The message to add
        
    Returns:
        Dict[str, Any]: The updated conversation data
    """
    try:
        logger.info(f"[add_message_to_conversation] Adding message to conversation {conversation_id} for user {user_id}")
        logger.info(f"[add_message_to_conversation] Message: {message}")
        
        # Call the Convex API asynchronously
        result = await call_convex_api(
            path=f"api/users/{user_id}/add_message_to_conversation",
            method="POST",
            args={
                "userId": user_id,
                "conversationId": conversation_id,
                "message": message
            }
        )
        
        logger.info(f"[add_message_to_conversation] Convex response: {result!r}")
        
        if not result:
            logger.error(f"[add_message_to_conversation] Empty response from Convex API")
            return {"success": False, "error": "Empty response from Convex"}
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[add_message_to_conversation] Convex API error: {result.get('error')}")
            
        return result
        
    except Exception as e:
        logger.error(f"[add_message_to_conversation] Exception during message addition: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}


async def get_user_conversations(user_id: str, limit: Optional[int] = None) -> Dict[str, Any]:
    """
    Fetch conversations for a specific user from Convex.
    
    Args:
        user_id (str): The ID of the user to fetch conversations for
        limit (Optional[int]): Maximum number of conversations to return. If None, returns all.
        
    Returns:
        Dict[str, Any]: A dictionary containing the conversation history or an error message
    """
    try:
        logger.info(f"[get_user_conversations] Fetching conversations for user {user_id} with limit={limit}")
        
        # Prepare query parameters
        path = f"api/users/{user_id}/conversations"
        if limit is not None:
            path += f"?limit={limit}"
        
        # Call the Convex API asynchronously
        result = await call_convex_api(
            path=path,
            method="GET"
        )
        
        logger.info(f"[get_user_conversations] Successfully fetched {len(result) if isinstance(result, list) else 0} conversations")
        
        if not result:
            logger.warning(f"[get_user_conversations] No conversations found for user {user_id}")
            return {"success": True, "conversations": []}
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[get_user_conversations] Convex API error: {result.get('error')}")
            return result
            
        return {"success": True, "conversations": result}
        
    except Exception as e:
        error_msg = f"[get_user_conversations] Exception while fetching conversations: {str(e)}"
        logger.error(error_msg)
        import traceback
        traceback.print_exc()
        return {"success": False, "error": error_msg}
