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
    conversation_type: Optional[str] = None,
    structured_output: Optional[Dict[str, Any]] = None
) -> str:
    """Persist messages to existing conversation. Conversation must exist."""
    
    if not session_id:
        raise ValueError("session_id is required - conversation must be created by frontend")
    
    # Only add messages to existing conversation
    user_msg = create_user_message(user_message, file_attachments)
    # Note: create_assistant_message extracts decisionId and contextDecisionId from enrichment_metadata
    # These are stored directly on the message for frontend access in the feedback loop
    # Pass structured output fields (hasQuestions, questions, responseOptions) if available
    assistant_msg = create_assistant_message(ai_response, enrichment_metadata, user_info, structured_output)
    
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
    
    # Fire-and-forget message persistence with error logging
    user_msg_result = await add_message_to_conversation(user_id, session_id, user_msg)
    if not user_msg_result.success:
        logger.error(f"[persist_conversation] Failed to add user message: {user_msg_result.error}")
    
    assistant_msg_result = await add_message_to_conversation(user_id, session_id, assistant_msg)
    if not assistant_msg_result.success:
        logger.error(f"[persist_conversation] Failed to add assistant message: {assistant_msg_result.error}")
    
    return session_id
