from typing import Dict, Any, Optional, List
import asyncio
import logging
from .base import call_convex_api
from app.services.context_cache_service import context_cache_service
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_list
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


async def create_conversation(
    user_id: str, 
    title: str, 
    messages: list,
    widget_id: Optional[str] = None,
    widget_output_id: Optional[str] = None,
    # DEPRECATED: project_id and conversation_type are ignored
    project_id: Optional[str] = None,
    conversation_type: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new conversation in Convex.
    
    🎯 ATOMIC INITIALIZATION: This ALWAYS creates all 4 entities:
    - Project
    - Assignment Fingerprint
    - Conversation
    - ONE Cognitive Field (shared by project & conversation)
    
    Args:
        user_id (str): The ID of the user creating the conversation
        title (str): The title of the conversation
        messages (list): List of messages to initialize the conversation with
        widget_id (Optional[str]): Widget this conversation originated from
        widget_output_id (Optional[str]): Widget output that prompted this conversation
        project_id (Optional[str]): DEPRECATED - ignored, always creates new project
        conversation_type (Optional[str]): DEPRECATED - ignored, all conversations are assignments
        
    Returns:
        Dict[str, Any]: The created conversation data
    """
    try:
        # Build args - only include supported fields
        args = {
            "userId": user_id,
            "title": title,
            "messages": messages
        }
        
        # Add optional widget context
        if widget_id:
            args["widgetId"] = widget_id
        if widget_output_id:
            args["widgetOutputId"] = widget_output_id
        
        # Call the NEW atomic initialization endpoint
        result = await call_convex_api(
            path=f"api/users/{user_id}/initialize_conversation",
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
                # unwrapped.data is now { conversationId, projectId, fingerprintId, cognitiveFieldId }
                data = unwrapped.data
                conversation_id = data.get("conversationId") if isinstance(data, dict) else data
                project_id = data.get("projectId") if isinstance(data, dict) else None
                
                if conversation_id:
                    # Cache the new conversation data
                    await context_cache_service.cache_conversation(
                        conversation_id, 
                        result.get("conversation", result),
                        ttl=context_cache_service.CONVERSATION_TTL
                    )
                    logger.debug(f"[create_conversation] Cached new conversation {conversation_id}")
                
                # PHASE 2: Generate artifact templates during project creation
                if project_id:
                    try:
                        from app.agents.widget_agents.artifact_first_generator import generate_project_artifacts
                        from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
                        from app.services.prompt_query_service import PromptQueryService
                        
                        # Fetch project fingerprint using PromptQueryService
                        prompt_query_service = PromptQueryService()
                        fingerprint = await prompt_query_service.fetch_project_fingerprint(project_id)
                        
                        if fingerprint:
                            # Generate artifact templates
                            artifact_ids = await generate_project_artifacts(
                                project_fingerprint=fingerprint,
                                project_id=project_id,
                                user_id=user_id,
                                project_name=title,
                                project_description=""
                            )
                            logger.info(
                                f"[create_conversation] ✅ Generated {len(artifact_ids)} artifact templates "
                                f"for project {project_id}"
                            )
                        else:
                            logger.warning(
                                f"[create_conversation] No fingerprint found for project {project_id}, "
                                f"skipping artifact generation"
                            )
                    except Exception as artifact_error:
                        # Don't fail project creation if artifact generation fails
                        logger.warning(
                            f"[create_conversation] Failed to generate artifact templates: {artifact_error}",
                            exc_info=True
                        )
                        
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
) -> ConvexResponse[str]:
    """
    Add a message to an existing conversation in Convex with write-through caching.
    
    Args:
        user_id (str): The ID of the user adding the message
        conversation_id (str): The ID of the conversation to add the message to
        message (Dict[str, Any]): The message to add
        
    Returns:
        ConvexResponse[str]: The conversation ID on success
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
            return ConvexResponse(success=False, error="Empty response from Convex")
            
        if isinstance(result, dict) and result.get("error"):
            logger.error(f"[add_message_to_conversation] Convex API error: {result.get('error')}")
            return ConvexResponse(success=False, error=result.get('error', 'Unknown error'))
        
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
            
            # Extract conversationId from unwrapped.data (mutation returns conversationId string)
            conversation_id_result = unwrapped.data if isinstance(unwrapped.data, str) else conversation_id
            # Convert StandardConvexResponse to ConvexResponse (Gold Standard pattern)
            return ConvexResponse(
                success=True,
                data=conversation_id_result,
                message=unwrapped.message
            )
        else:
            # Convert StandardConvexResponse to ConvexResponse on error
            return ConvexResponse(
                success=False,
                error=unwrapped.error or "Failed to add message",
                message=unwrapped.message
            )
        
    except Exception as e:
        logger.error(f"[add_message_to_conversation] Exception during message addition: {str(e)}")
        import traceback
        traceback.print_exc()
        return ConvexResponse(success=False, error=str(e))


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
    Get a specific conversation with messages from Convex.
    Uses getConversation query which properly joins the messages table.
    
    Args:
        user_id (str): The ID of the user who owns the conversation
        conversation_id (str): The ID of the conversation to retrieve
        
    Returns:
        Dict[str, Any]: The conversation data with all messages or an error message
    """
    try:
        logger.info(f"[get_conversation_by_id] Fetching conversation {conversation_id} for user {user_id}")
        
        # Call the new endpoint that properly fetches messages from separate table
        result = await call_convex_api(
            path="api/chat/conversation/get",
            method="POST",
            args={"userId": user_id, "conversationId": conversation_id}
        )
        
        # Handle null response (conversation not found or unauthorized)
        if result is None:
            logger.warning(f"[get_conversation_by_id] Conversation {conversation_id} not found or unauthorized")
            return {"success": False, "error": "Conversation not found or unauthorized"}
        
        # Convex getConversation returns conversation object directly (not wrapped)
        if isinstance(result, dict) and "messages" in result:
            message_count = len(result.get("messages", []))
            logger.info(f"[get_conversation_by_id] Successfully fetched conversation with {message_count} messages")
            return {"success": True, "conversation": result}
        
        # Fallback: handle wrapped response
        unwrapped = unwrap_convex_response(result, context="get_conversation_by_id")
        if unwrapped.success and unwrapped.data:
            message_count = len(unwrapped.data.get("messages", []))
            logger.info(f"[get_conversation_by_id] Successfully fetched wrapped conversation with {message_count} messages")
            return {"success": True, "conversation": unwrapped.data}
        
        logger.error(f"[get_conversation_by_id] Failed to fetch conversation: {unwrapped.error}")
        return {"success": False, "error": unwrapped.error or "Failed to fetch conversation"}
        
    except Exception as e:
        logger.error(f"[get_conversation_by_id] Exception: {str(e)}", exc_info=True)
        return {"success": False, "error": str(e)}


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


async def get_or_create_project_conversation(
    project_id: str,
    user_id: str
) -> Dict[str, Any]:
    """
    Get existing conversation for a project, or create one if missing (legacy fallback).
    
    ⚠️ NOTE: Projects SHOULD be created with conversations atomically via initializeConversation.
    However, legacy projects or partial failures may exist without conversations.
    This function provides graceful fallback to ensure the system never fails.
    
    Args:
        project_id: Project ID
        user_id: User ID
    
    Returns:
        Dict with conversation_id on success (never fails - always creates if missing)
    """
    try:
        # Get the project to find its conversation
        from .projects import get_project_by_id
        project = await get_project_by_id(project_id, user_id)
        
        if not project:
            logger.error(f"[get_or_create_project_conversation] Project not found: {project_id}")
            return {"success": False, "error": "Project not found"}
        
        conversation_id = project.get("conversationId")
        
        if conversation_id:
            logger.info(f"[get_or_create_project_conversation] Found existing conversation {conversation_id} for project {project_id}")
            return {"success": True, "data": conversation_id}
        
        # Project exists but has no conversation - create one gracefully (legacy fallback)
        logger.warning(
            f"[get_or_create_project_conversation] ⚠️ Project {project_id} has no conversation - "
            f"creating conversation as fallback (legacy project or partial initialization failure)"
        )
        
        # Create conversation linked to existing project
        project_name = project.get("name", "Untitled Project")
        
        # Call Convex mutation to create conversation for existing project
        result = await call_convex_api(
            path="api/chat/createConversationForProject",
            method="POST",
            args={
                "userId": user_id,
                "projectId": project_id,
                "title": project_name,
                "messages": []
            }
        )
        
        unwrapped = unwrap_convex_response(result, context="get_or_create_project_conversation")
        
        if unwrapped.success:
            data = unwrapped.data or {}
            created_conversation_id = data.get("conversationId") if isinstance(data, dict) else data
            
            if created_conversation_id:
                logger.info(
                    f"[get_or_create_project_conversation] ✅ Created conversation {created_conversation_id} "
                    f"for legacy project {project_id}"
                )
                return {"success": True, "data": created_conversation_id}
            else:
                logger.error(f"[get_or_create_project_conversation] Created conversation but no ID in response: {data}")
                # Fallback: Try to get conversation from project again (might have been set)
                project_retry = await get_project_by_id(project_id, user_id)
                if project_retry and project_retry.get("conversationId"):
                    logger.info(f"[get_or_create_project_conversation] Found conversation after retry: {project_retry.get('conversationId')}")
                    return {"success": True, "data": project_retry.get("conversationId")}
                return {"success": False, "error": "Failed to get conversation ID from creation response"}
        else:
            logger.error(
                f"[get_or_create_project_conversation] Failed to create conversation: {unwrapped.error}"
            )
            # Last resort: Try direct Convex call as fallback
            try:
                from .chat_convex import create_conversation
                fallback_result = await create_conversation(
                    user_id=user_id,
                    title=project_name,
                    messages=[],
                    project_id=project_id  # This will be ignored but try anyway
                )
                # Extract conversation ID from fallback result
                if fallback_result.get("success"):
                    fallback_data = fallback_result.get("data") or {}
                    fallback_conv_id = fallback_data.get("conversationId") if isinstance(fallback_data, dict) else fallback_data
                    if fallback_conv_id:
                        logger.warning(f"[get_or_create_project_conversation] Used fallback create_conversation, got: {fallback_conv_id}")
                        return {"success": True, "data": fallback_conv_id}
            except Exception as fallback_error:
                logger.error(f"[get_or_create_project_conversation] Fallback also failed: {fallback_error}")
            
            return {"success": False, "error": f"Failed to create conversation: {unwrapped.error}"}
        
    except Exception as e:
        logger.error(f"[get_or_create_project_conversation] Exception: {str(e)}")
        import traceback
        traceback.print_exc()
        # Last resort: Return error but log it clearly
        return {"success": False, "error": f"Unexpected error: {str(e)}"}



async def get_recent_messages(
    conversation_id: str,
    limit: int = 10
) -> Dict[str, Any]:
    """
    Get recent messages from conversation (for PostAction).
    
    Args:
        conversation_id: Convex conversation _id
        limit: Max messages to return
        
    Returns:
        Dict with message list
    """
    try:
        response = await call_convex_api(
            path="api/chat/getRecentMessages",
            method="POST",
            args={
                "conversationId": conversation_id,
                "limit": limit
            }
        )
        unwrapped = unwrap_convex_response(response, context="get_recent_messages")
        
        if unwrapped.success:
            return {"success": True, "data": unwrapped.data}
        else:
            logger.error(f"[get_recent_messages] Failed: {unwrapped.error}")
            return {"success": False, "error": unwrapped.error}
            
    except Exception as e:
        logger.error(f"[get_recent_messages] Exception: {str(e)}", exc_info=True)
        return {"success": False, "error": f"Failed: {str(e)}"}
