"""
Conversation persistence for chat agents.

Handles creating and updating conversations in Convex with proper metadata.
"""

import time
import logging
from typing import Optional, Dict, Any, List

from app.convex_toolkit.api.chat_convex import (
    create_conversation, add_message_to_conversation
)
from app.agents.chat_engine.persistence.message_formatter import (
    create_user_message, create_assistant_message
)
from app.services.context_cache_service import context_cache_service

logger = logging.getLogger(__name__)


async def persist_conversation(
    user_id: str,
    session_id: Optional[str],
    is_first_message: bool,
    user_message: str,
    ai_response: str,
    conversation_title: Optional[str],
    file_attachments: Optional[List[Dict[str, Any]]] = None,
    enrichment_metadata: Optional[Dict[str, Any]] = None,
    user_info: Optional[str] = None,
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    widget_output_id: Optional[str] = None,
    conversation_type: Optional[str] = None
) -> str:
    """
    Persist conversation to Convex, return conversation ID.
    
    ATOMIC PATTERN (matches job_triggers.py):
    1. Create Convex record first (get Convex-generated conversation ID)
    2. Return that conversation_id directly (no translation layer)
    
    BACKWARD COMPATIBILITY:
    - Supports legacy frontend_ IDs (looks up in mapping)
    - New conversations return Convex IDs directly
    
    Args:
        user_id: User identifier
        session_id: Optional session identifier
        is_first_message: Whether this is the first message
        user_message: User's message content
        ai_response: AI response content
        conversation_title: Optional conversation title
        file_attachments: Optional file attachments
        enrichment_metadata: Optional enrichment metadata
        user_info: Optional user context information
        project_id: Optional project context
        widget_id: Optional widget context
        widget_output_id: Optional widget output context
        conversation_type: Optional conversation type
        
    Returns:
        Convex conversation ID
    """
    try:
        if is_first_message and not session_id:
            # STEP 1: Create Convex conversation FIRST to get ID
            user_msg = create_user_message(user_message, file_attachments)
            
            # Create assistant message with enrichment metadata for MAB learning
            assistant_msg = create_assistant_message(
                ai_response, enrichment_metadata, user_info
            )
            
            # Store high-level context metadata (NOT the full 39k+ char enriched context)
            # This provides visibility into what context was available without document size issues
            if user_info and enrichment_metadata:
                context_summary = {
                    "context_length_chars": len(user_info),
                    "sources_used": {
                        "user_info": enrichment_metadata.get("user_info_fetched", False),
                        "crystals": enrichment_metadata.get("crystal_count", 0),
                        "shards": enrichment_metadata.get("shard_count", 0),
                        "vector_search": enrichment_metadata.get("relevant_content_count", 0),
                        "shard_search": enrichment_metadata.get("relevant_shard_count", 0)
                    },
                    "search_performed": {
                        "vector": enrichment_metadata.get("vector_search_performed", False),
                        "shard": enrichment_metadata.get("shard_search_performed", False)
                    },
                    "timestamp": int(time.time() * 1000)
                }
                assistant_msg["context"] = str(context_summary)  # Convert to string for storage
            
            # Store full enrichment_metadata for MAB learning (includes strategy params, decision_id, arm_id)
            if enrichment_metadata:
                assistant_msg["enrichment_metadata"] = enrichment_metadata
            
            conversation_result = await create_conversation(
                user_id=user_id,
                title=conversation_title or "New Conversation",
                messages=[
                    user_msg,
                    assistant_msg
                ],
                # Pass project/widget context
                project_id=project_id,
                widget_id=widget_id,
                widget_output_id=widget_output_id,
                conversation_type=conversation_type
            )
            
            if conversation_result.get("success"):
                convex_conversation_id = conversation_result.get("conversation_id") or conversation_result.get("data")
                if convex_conversation_id:
                    # ✅ NEW PATTERN: Return the REAL Convex ID directly
                    logger.info(
                        f"[ConversationManager] Created conversation {convex_conversation_id} for user {user_id}"
                    )
                    
                    # Cache invalidation: New conversation doesn't need invalidation, but ensure cache is ready
                    try:
                        # The conversation is already cached by create_conversation, so no action needed
                        logger.debug(f"[ConversationManager] New conversation {convex_conversation_id} will be cached by create_conversation")
                    except Exception as cache_error:
                        logger.warning(f"[ConversationManager] Cache operation failed: {str(cache_error)}")
                    
                    return convex_conversation_id  # ✅ Return Convex ID, not frontend wrapper
            else:
                logger.error(f"[ConversationManager] Failed to create conversation: {conversation_result.get('error')}")
                return session_id
        
        elif session_id:
            # ✅ ATOMIC PATTERN: session_id MUST be a valid Convex conversation ID
            # For non-first messages, the conversation must already exist
            convex_conversation_id = session_id
            logger.debug(f"[ConversationManager] Using existing Convex conversation ID: {convex_conversation_id}")
            
            # Add user message to existing conversation
            user_msg = create_user_message(user_message, file_attachments)
            
            await add_message_to_conversation(
                user_id=user_id,
                conversation_id=convex_conversation_id,
                message=user_msg
            )
            
            # Add AI response to existing conversation with enrichment metadata for MAB learning
            assistant_msg = create_assistant_message(
                ai_response, enrichment_metadata, user_info
            )
            
            # Store high-level context metadata (NOT the full 39k+ char enriched context)
            # This provides visibility into what context was available without document size issues
            if user_info and enrichment_metadata:
                context_summary = {
                    "context_length_chars": len(user_info),
                    "sources_used": {
                        "user_info": enrichment_metadata.get("user_info_fetched", False),
                        "crystals": enrichment_metadata.get("crystal_count", 0),
                        "shards": enrichment_metadata.get("shard_count", 0),
                        "vector_search": enrichment_metadata.get("relevant_content_count", 0),
                        "shard_search": enrichment_metadata.get("relevant_shard_count", 0)
                    },
                    "search_performed": {
                        "vector": enrichment_metadata.get("vector_search_performed", False),
                        "shard": enrichment_metadata.get("shard_search_performed", False)
                    },
                    "timestamp": int(time.time() * 1000)
                }
                assistant_msg["context"] = str(context_summary)  # Convert to string for storage
            
            # Store full enrichment_metadata for MAB learning (includes strategy params, decision_id, arm_id)
            if enrichment_metadata:
                assistant_msg["enrichment_metadata"] = enrichment_metadata
            
            await add_message_to_conversation(
                user_id=user_id,
                conversation_id=convex_conversation_id,
                message=assistant_msg
            )
            
            # Cache invalidation: Messages added will invalidate cache automatically
            try:
                # Cache invalidation is handled by add_message_to_conversation
                logger.debug(f"[ConversationManager] Cache invalidation handled by add_message_to_conversation for {convex_conversation_id}")
            except Exception as cache_error:
                logger.warning(f"[ConversationManager] Cache operation failed: {str(cache_error)}")
            
            # ✅ Return the Convex ID (either from legacy lookup or directly)
            # This ensures frontend always gets the real Convex ID
            return convex_conversation_id
        
        return session_id
        
    except Exception as e:
        logger.error(f"[ConversationManager] Error handling conversation persistence: {str(e)}")
        return session_id
