from typing import Dict, Any, Optional
import asyncio
from .base import call_convex_api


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
    # Since call_convex_api is synchronous but we're in an async context,
    # run it in a thread pool to avoid blocking
    result = await asyncio.to_thread(call_convex_api,
        path=f"api/users/{user_id}/create_conversation",
        method="POST",
        args={
            "userId": user_id,
            "title": title,
            "messages": messages
        }
    )
    print(f"Convex create_conversation response: {result!r}")
    return result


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
    # Since call_convex_api is synchronous but we're in an async context,
    # run it in a thread pool to avoid blocking
    result = await asyncio.to_thread(call_convex_api,
        path=f"api/users/{user_id}/add_message_to_conversation",
        method="POST",
        args={
            "userId": user_id,
            "conversationId": conversation_id,
            "message": message
        }
    )
    print(f"Convex add_message_to_conversation response: {result!r}")
    return result

