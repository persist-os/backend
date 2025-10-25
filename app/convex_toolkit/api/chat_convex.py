from typing import Dict, Any, Optional, List
import asyncio
import logging
from .base import call_convex_api
from app.services.context_cache_service import context_cache_service
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_list

logger = logging.getLogger(__name__)


async def create_conversation(
    user_id: str, 
    title: str, 
    messages: list,
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    widget_output_id: Optional[str] = None,
    conversation_type: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new conversation in Convex.
    
    Args:
        user_id (str): The ID of the user creating the conversation
        title (str): The title of the conversation
        messages (list): List of messages to initialize the conversation with
        project_id (Optional[str]): Project this conversation belongs to
        widget_id (Optional[str]): Widget this conversation originated from
        widget_output_id (Optional[str]): Widget output that prompted this conversation
        conversation_type (Optional[str]): Type of conversation (general, widget_prompt, project_scoped, discovery)
        
    Returns:
        Dict[str, Any]: The created conversation data
    """
    try:
        # Build args with optional context fields
        args = {
            "userId": user_id,
            "title": title,
            "messages": messages
        }
        
        # Add optional context fields if provided
        if project_id:
            args["projectId"] = project_id
        if widget_id:
            args["widgetId"] = widget_id
        if widget_output_id:
            args["widgetOutputId"] = widget_output_id
        if conversation_type:
            args["conversationType"] = conversation_type
        
        # Call the Convex API asynchronously
        result = await call_convex_api(
            path=f"api/users/{user_id}/create_conversation",
            method="POST",
            args=args
        )
    
        if not result:
            logger.error(f"[create_conversation] Empty response from Convex API")
            return {"success": False, "error": "Empty response from Convex"}
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[create_conversation] Convex API error: {result.get('error')}")
            return result
        
        # Write-through caching: Cache the new conversation after successful creation
        unwrapped = unwrap_convex_response(result, context="create_conversation")
        if unwrapped.success:
            try:
                conversation_id = unwrapped.data
                if conversation_id:
                    # Cache the new conversation data
                    await context_cache_service.cache_conversation(
                        conversation_id, 
                        result.get("conversation", result),
                        ttl=context_cache_service.CONVERSATION_TTL
                    )
                    logger.debug(f"[create_conversation] Cached new conversation {conversation_id}")
            except Exception as cache_error:
                logger.warning(f"[create_conversation] Failed to cache new conversation: {str(cache_error)}")
                # Don't fail the operation if caching fails
            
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
    Add a message to an existing conversation in Convex with write-through caching.
    
    Args:
        user_id (str): The ID of the user adding the message
        conversation_id (str): The ID of the conversation to add the message to
        message (Dict[str, Any]): The message to add
        
    Returns:
        Dict[str, Any]: The updated conversation data
    """
    try:
        logger.info(f"[add_message_to_conversation] Adding message to conversation {conversation_id} for user {user_id}")
        logger.info(f"[add_message_to_conversation] Message type: {message.get('role', 'unknown')}, length: {len(message.get('content', ''))} chars")
        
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
    
        if not result:
            logger.error(f"[add_message_to_conversation] Empty response from Convex API")
            return {"success": False, "error": "Empty response from Convex"}
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[add_message_to_conversation] Convex API error: {result.get('error')}")
            return result
        
        # Write-through caching: Update cache with new message after successful Convex save
        unwrapped = unwrap_convex_response(result, context="add_message_to_conversation")
        if unwrapped.success:
            try:
                # Try to get cached conversation and append new message
                cached_conversation = await context_cache_service.get_conversation_cached(conversation_id)
                if cached_conversation:
                    # Incremental update: append new message to cached conversation
                    messages = cached_conversation.get("messages", [])
                    messages.append(message)
                    cached_conversation["messages"] = messages
                    cached_conversation["messageCount"] = len(messages)
                    cached_conversation["lastMessageAt"] = message.get("timestamp")
                    cached_conversation["updatedAt"] = message.get("timestamp")
                    
                    # Update cache with modified conversation
                    await context_cache_service.cache_conversation(
                        conversation_id,
                        cached_conversation,
                        ttl=context_cache_service.CONVERSATION_TTL
                    )
                    logger.debug(f"[add_message_to_conversation] Incrementally updated cache for conversation {conversation_id}")
                else:
                    # No cached conversation, invalidate to force fresh load
                    await context_cache_service.invalidate_conversation_cache(conversation_id)
                    logger.debug(f"[add_message_to_conversation] No cached conversation found, invalidated cache for {conversation_id}")
            except Exception as cache_error:
                logger.warning(f"[add_message_to_conversation] Failed to update cache: {str(cache_error)}")
                # Don't fail the operation if cache update fails
            
        return result
        
    except Exception as e:
        logger.error(f"[add_message_to_conversation] Exception during message addition: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}


async def update_conversation_title(
    user_id: str,
    conversation_id: str,
    title: str
) -> Dict[str, Any]:
    """
    Update the title of an existing conversation in Convex.
    
    Args:
        user_id (str): The ID of the user who owns the conversation
        conversation_id (str): The ID of the conversation to update
        title (str): The new title for the conversation
        
    Returns:
        Dict[str, Any]: The result of the update operation
    """
    try:
        logger.debug(f"[update_conversation_title] Updating conversation {conversation_id} title for user {user_id}")
        
        result = await call_convex_api(
            path=f"api/users/{user_id}/update_conversation_title",
            method="POST",
            args={
                "userId": user_id,
                "conversationId": conversation_id,
                "title": title
            }
        )
        
        if not result:
            logger.error(f"[update_conversation_title] Empty response from Convex API")
            return {"success": False, "error": "Empty response from Convex"}
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[update_conversation_title] Convex API error: {result.get('error')}")
            
        return result
        
    except Exception as e:
        logger.error(f"[update_conversation_title] Exception during title update: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}


async def get_conversation_by_id(user_id: str, conversation_id: str) -> Dict[str, Any]:
    """
    Get a specific conversation by ID from Convex.
    
    Args:
        user_id (str): The ID of the user who owns the conversation
        conversation_id (str): The ID of the conversation to retrieve
        
    Returns:
        Dict[str, Any]: The conversation data with all messages or an error message
    """
    try:
        logger.info(f"[get_conversation_by_id] Fetching conversation {conversation_id} for user {user_id}")
        
        # PRIMARY APPROACH: Get user conversations and find the specific one
        # This is more reliable than assuming a direct endpoint exists
        logger.info(f"[get_conversation_by_id] Fetching user conversations to find conversation {conversation_id}")
        conversations_result = await get_user_conversations(user_id)
        
        conversations_unwrapped = unwrap_convex_response(conversations_result, context="get_user_conversations")
        if not conversations_unwrapped.success:
            logger.error(f"[get_conversation_by_id] Failed to fetch user conversations: {conversations_unwrapped.error}")
            return {"success": False, "error": f"Failed to fetch user conversations: {conversations_unwrapped.error}"}
        
        conversations = conversations_unwrapped.data or []
        
        # Ensure conversations is a list
        if not isinstance(conversations, list):
            logger.warning(f"[get_conversation_by_id] Conversations data is not a list: {type(conversations)}")
            conversations = []
        
        logger.info(f"[get_conversation_by_id] Found {len(conversations)} conversations for user {user_id}")
        
        if not conversations:
            logger.warning(f"[get_conversation_by_id] No conversations found for user {user_id}")
            return {"success": False, "error": f"No conversations found for user {user_id}"}
        
        # Debug: Check the type of conversations data
        logger.info(f"[get_conversation_by_id] Type of first conversation: {type(conversations[0]) if conversations else 'No conversations'}")
        if conversations:
            logger.info(f"[get_conversation_by_id] First conversation type: {type(conversations[0])}, size: {len(str(conversations[0]))} chars")
        
        # Handle different response formats from Convex
        target_conversation = None
        
        # Case 1: conversations is a list of conversation objects
        for conv in conversations:
            if isinstance(conv, dict):
                if conv.get("_id") == conversation_id:
                    messages = conv.get("messages", [])
                    logger.info(f"[get_conversation_by_id] Found conversation {conversation_id} with {len(messages)} messages")
                    return {"success": True, "conversation": conv}
            elif isinstance(conv, str):
                # Case 2: conversations is a list of conversation IDs (strings)
                if conv == conversation_id:
                    logger.info(f"[get_conversation_by_id] Found conversation ID {conversation_id}, but need to fetch full conversation data")
                    target_conversation = conv
                    break
            else:
                logger.warning(f"[get_conversation_by_id] Unexpected conversation type: {type(conv)}")
        
        # If we found a conversation ID but not the full data, try direct API call
        if target_conversation:
            logger.info(f"[get_conversation_by_id] Attempting direct API call for conversation {target_conversation}")
            try:
                result = await call_convex_api(
                    path=f"api/users/{user_id}/conversations/{target_conversation}",
                    method="GET"
                )
                
                # Handle various response formats
                if result and isinstance(result, dict):
                    # Direct conversation object
                    if "messages" in result:
                        logger.info(f"[get_conversation_by_id] Direct API returned conversation with {len(result.get('messages', []))} messages")
                        return {"success": True, "conversation": result}
                    
                    # Wrapped response
                    result_unwrapped = unwrap_convex_response(result, context="get_conversation_direct")
                    if result_unwrapped.success:
                        conversation = result_unwrapped.data
                        if conversation:
                            logger.info(f"[get_conversation_by_id] Direct API returned wrapped conversation with {len(conversation.get('messages', []))} messages")
                            return {"success": True, "conversation": conversation}
                    
                    # Error response
                    if result.get("error"):
                        logger.warning(f"[get_conversation_by_id] Direct API returned error: {result.get('error')}")
            
            except Exception as direct_api_error:
                logger.warning(f"[get_conversation_by_id] Direct API call failed: {str(direct_api_error)}")
        
        # If we still haven't found it, try alternative approaches
        logger.warning(f"[get_conversation_by_id] Conversation {conversation_id} not found in standard approaches")
        
        # Try alternative endpoint patterns
        alternative_endpoints = [
            f"api/conversations/{conversation_id}",
            f"api/chat/conversations/{conversation_id}",
            f"api/users/{user_id}/chat/conversations/{conversation_id}"
        ]
        
        for endpoint in alternative_endpoints:
            try:
                logger.info(f"[get_conversation_by_id] Trying alternative endpoint: {endpoint}")
                result = await call_convex_api(path=endpoint, method="GET")
                
                if result and isinstance(result, dict):
                    if "messages" in result:
                        logger.info(f"[get_conversation_by_id] Alternative endpoint returned conversation with {len(result.get('messages', []))} messages")
                        return {"success": True, "conversation": result}
                    
                    if result.get("success"):
                        conversation = result.get("data") or result.get("conversation")
                        if conversation:
                            logger.info(f"[get_conversation_by_id] Alternative endpoint returned wrapped conversation")
                            return {"success": True, "conversation": conversation}
            
            except Exception as alt_error:
                logger.debug(f"[get_conversation_by_id] Alternative endpoint {endpoint} failed: {str(alt_error)}")
                continue
        
        # Conversation not found
        logger.error(f"[get_conversation_by_id] Conversation {conversation_id} not found for user {user_id}")
        return {"success": False, "error": f"Conversation {conversation_id} not found"}
        
    except Exception as e:
        error_msg = f"[get_conversation_by_id] Exception while fetching conversation: {str(e)}"
        logger.error(error_msg)
        import traceback
        traceback.print_exc()
        return {"success": False, "error": error_msg}


async def test_get_conversation_by_id(user_id: str, conversation_id: str) -> Dict[str, Any]:
    """
    Test function to debug conversation loading issues.
    
    Args:
        user_id (str): The ID of the user who owns the conversation
        conversation_id (str): The ID of the conversation to retrieve
        
    Returns:
        Dict[str, Any]: Debug information about the conversation fetching process
    """
    debug_info = {
        "user_id": user_id,
        "conversation_id": conversation_id,
        "steps": []
    }
    
    try:
        # Step 1: Try to get user conversations
        debug_info["steps"].append("Fetching user conversations...")
        conversations_result = await get_user_conversations(user_id)
        
        if not conversations_result.get("success"):
            debug_info["steps"].append(f"ERROR: Failed to fetch user conversations: {conversations_result.get('error')}")
            debug_info["success"] = False
            return debug_info
        
        conversations = conversations_result.get("conversations", [])
        debug_info["steps"].append(f"Found {len(conversations)} conversations for user")
        
        # Step 2: Analyze the conversation data structure
        debug_info["conversation_count"] = len(conversations)
        debug_info["conversation_types"] = []
        debug_info["conversation_data_samples"] = []
        
        for i, conv in enumerate(conversations[:3]):  # Only sample first 3
            conv_type = type(conv).__name__
            debug_info["conversation_types"].append(conv_type)
            
            if isinstance(conv, dict):
                debug_info["conversation_data_samples"].append({
                    "index": i,
                    "type": conv_type,
                    "keys": list(conv.keys()),
                    "_id": conv.get("_id", "NO_ID"),
                    "message_count": len(conv.get("messages", [])),
                    "sample": str(conv)[:200]
                })
            elif isinstance(conv, str):
                debug_info["conversation_data_samples"].append({
                    "index": i,
                    "type": conv_type,
                    "value": conv,
                    "is_target": conv == conversation_id
                })
            else:
                debug_info["conversation_data_samples"].append({
                    "index": i,
                    "type": conv_type,
                    "value": str(conv)[:200]
                })
        
        # Step 3: Look for the specific conversation
        if isinstance(conversations[0], dict) if conversations else False:
            # Conversations are objects
            debug_info["conversation_ids"] = [conv.get("_id") for conv in conversations if isinstance(conv, dict)]
            debug_info["steps"].append(f"Available conversation IDs: {debug_info['conversation_ids']}")
            
            for conv in conversations:
                if isinstance(conv, dict) and conv.get("_id") == conversation_id:
                    messages = conv.get("messages", [])
                    debug_info["steps"].append(f"Found target conversation with {len(messages)} messages")
                    debug_info["conversation_structure"] = {
                        "keys": list(conv.keys()),
                        "message_count": len(messages),
                        "first_message": messages[0] if messages else None,
                        "last_message": messages[-1] if messages else None
                    }
                    debug_info["success"] = True
                    return debug_info
        
        elif isinstance(conversations[0], str) if conversations else False:
            # Conversations are IDs
            debug_info["conversation_ids"] = conversations
            debug_info["steps"].append(f"Available conversation IDs (strings): {debug_info['conversation_ids']}")
            
            if conversation_id in conversations:
                debug_info["steps"].append(f"Found target conversation ID {conversation_id} in list, but full data not available")
                debug_info["steps"].append("Need to fetch full conversation data from direct API call")
                debug_info["conversation_id_found"] = True
                debug_info["success"] = False  # Still not successful since we don't have the full data
                return debug_info
        
        debug_info["steps"].append("Target conversation not found in user conversations")
        debug_info["success"] = False
        return debug_info
        
    except Exception as e:
        debug_info["steps"].append(f"Exception: {str(e)}")
        debug_info["exception_type"] = type(e).__name__
        debug_info["success"] = False
        import traceback
        debug_info["traceback"] = traceback.format_exc()
        return debug_info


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
        
        logger.info(f"[get_user_conversations] Raw Convex response type: {type(result)}, size: {len(str(result))} chars")
        
        if not result:
            logger.warning(f"[get_user_conversations] No conversations found for user {user_id}")
            return {"success": True, "conversations": []}
            
        # Handle different response formats
        conversations = []
        
        # Case 1: Direct list response
        if isinstance(result, list):
            conversations = result
            logger.info(f"[get_user_conversations] Direct list response with {len(conversations)} conversations")
        
        # Case 2: Wrapped response with success/data structure
        elif isinstance(result, dict):
            if result.get("error"):
                logger.error(f"[get_user_conversations] Convex API error: {result.get('error')}")
                return result
            
            # Try different data extraction patterns
            if "conversations" in result:
                conversations = result["conversations"]
                logger.info(f"[get_user_conversations] Found conversations in 'conversations' field: {len(conversations)} items")
            elif "data" in result:
                data = result["data"]
                if isinstance(data, list):
                    conversations = data
                    logger.info(f"[get_user_conversations] Found conversations in 'data' field: {len(conversations)} items")
                elif isinstance(data, dict) and "conversations" in data:
                    conversations = data["conversations"]
                    logger.info(f"[get_user_conversations] Found conversations in 'data.conversations' field: {len(conversations)} items")
                else:
                    logger.warning(f"[get_user_conversations] Unexpected data structure in 'data' field: {type(data)}")
                    logger.info(f"[get_user_conversations] Data type: {type(data)}, size: {len(str(data))} chars")
            elif result.get("success") and not result.get("conversations") and not result.get("data"):
                # Empty successful response
                conversations = []
                logger.info(f"[get_user_conversations] Empty successful response")
            else:
                # Treat the entire result as conversations if it doesn't match known patterns
                logger.warning(f"[get_user_conversations] Unknown response format, treating as conversations list")
                logger.info(f"[get_user_conversations] Response keys: {list(result.keys())}")
                conversations = [result]  # Wrap single conversation
        
        else:
            logger.error(f"[get_user_conversations] Unexpected response type: {type(result)}")
            return {"success": False, "error": f"Unexpected response type: {type(result)}"}
        
        # Ensure conversations is a list
        if not isinstance(conversations, list):
            logger.warning(f"[get_user_conversations] Converting conversations to list, was: {type(conversations)}")
            conversations = [conversations] if conversations else []
        
        logger.info(f"[get_user_conversations] Successfully processed {len(conversations)} conversations")
        
        # Debug: Log types of conversation items
        if conversations:
            conv_types = [type(conv).__name__ for conv in conversations[:3]]
            logger.info(f"[get_user_conversations] Conversation types (first 3): {conv_types}")
        
        return {"success": True, "conversations": conversations}
        
    except Exception as e:
        error_msg = f"[get_user_conversations] Exception while fetching conversations: {str(e)}"
        logger.error(error_msg)
        import traceback
        traceback.print_exc()
        return {"success": False, "error": error_msg}

async def get_multiple_conversations(conversation_ids: list, user_id: str) -> Dict[str, Any]:
    """
    Batch fetch multiple conversations by their IDs.
    
    Args:
        conversation_ids: List of conversation IDs to fetch
        user_id: User ID for authorization
    
    Returns:
        Dict containing success status and list of conversations
    """
    from ..convex_response_handler import unwrap_convex_response
    
    try:
        logger.info(f"[get_multiple_conversations] Fetching {len(conversation_ids)} conversations for user {user_id}")
        
        if not conversation_ids or not isinstance(conversation_ids, list):
            return {"success": False, "error": "conversation_ids must be a non-empty list"}
        
        # Call the Convex API asynchronously
        raw_response = await call_convex_api(
            path="api/chat/getMultiple",
            method="POST",
            args={"conversationIds": conversation_ids, "userId": user_id}
        )
        
        # Use response handler to unwrap the response
        wrapped = unwrap_convex_response(raw_response, context="get_multiple_conversations")
        
        if wrapped.success:
            conversations = wrapped.data if isinstance(wrapped.data, list) else []
            logger.info(f"[get_multiple_conversations] Successfully fetched {len(conversations)} conversations")
            return {
                "success": True,
                "conversations": conversations
            }
        else:
            error_msg = wrapped.error or "Failed to fetch multiple conversations"
            logger.error(f"[get_multiple_conversations] Error: {error_msg}")
            return {"success": False, "error": error_msg}
            
    except Exception as e:
        error_msg = f"[get_multiple_conversations] Exception: {str(e)}"
        logger.error(error_msg)
        import traceback
        traceback.print_exc()
        return {"success": False, "error": error_msg}


async def update_message_suggestions(
    user_id: str,
    message_id: str,
    suggestions: list
) -> Dict[str, Any]:
    """
    Update message suggestions in Convex.
    
    Args:
        user_id (str): The ID of the user who owns the message
        message_id (str): The ID of the message to update
        suggestions (list): List of suggestions to save
        
    Returns:
        Dict[str, Any]: The result of the update operation
    """
    try:
        logger.info(f"[update_message_suggestions] Updating suggestions for message {message_id} for user {user_id}")
        
        result = await call_convex_api(
            path=f"api/users/{user_id}/update_message_suggestions",
            method="POST",
            args={
                "userId": user_id,
                "messageId": message_id,
                "suggestions": suggestions
            }
        )
        
        if not result:
            logger.error(f"[update_message_suggestions] Empty response from Convex API")
            return {"success": False, "error": "Empty response from Convex"}
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[update_message_suggestions] Convex API error: {result.get('error')}")
            return result
            
        logger.info(f"[update_message_suggestions] Successfully updated suggestions for message {message_id}")
        return result
        
    except Exception as e:
        logger.error(f"[update_message_suggestions] Exception during suggestion update: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}
