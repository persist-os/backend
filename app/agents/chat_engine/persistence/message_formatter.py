"""
Message formatting utilities for chat persistence.

Handles formatting of file attachments and message objects for Convex storage.
"""

import time
import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)


def format_file_attachments(file_attachments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Format file attachments for Convex storage (metadata only).
    
    Handles both:
    - New flat camelCase structure (from upload response matching Convex files schema)
    - Legacy nested structure (for backward compatibility)
    
    Transforms to snake_case for message schema (until message schema is updated to camelCase).
    
    Args:
        file_attachments: List of file attachment dictionaries
        
    Returns:
        List of formatted file attachment metadata (snake_case for message schema)
    """
    if not file_attachments:
        return []
    
    formatted = []
    for attachment in file_attachments:
        # Handle new flat camelCase structure (from upload response)
        if 'originalFilename' in attachment or 'contentType' in attachment:
            # New flat structure - transform camelCase → snake_case for message schema
            formatted.append({
                'file_url': attachment.get('fileUrl') or attachment.get('file_url', ''),
                'original_filename': attachment.get('originalFilename', ''),
                'content_type': attachment.get('contentType', ''),
                'file_size': attachment.get('fileSize', 0),
                'gcs_url': attachment.get('gcsUrl', ''),
                'uploaded_at': attachment.get('uploadedAt', ''),
            })
        # Handle legacy nested structure (backward compatibility)
        elif 'file_metadata' in attachment:
            metadata = attachment.get('file_metadata', {})
            formatted.append({
                'file_url': attachment.get('file_url', ''),
                'original_filename': metadata.get('original_filename', ''),
                'content_type': metadata.get('content_type', ''),
                'file_size': metadata.get('file_size', 0),
                'gcs_url': metadata.get('gcs_url', ''),
                'uploaded_at': metadata.get('uploaded_at', ''),
            })
        # Handle already-formatted structure (snake_case)
        else:
            formatted.append({
                'file_url': attachment.get('file_url', ''),
                'original_filename': attachment.get('original_filename', ''),
                'content_type': attachment.get('content_type', ''),
                'file_size': attachment.get('file_size', 0),
                'gcs_url': attachment.get('gcs_url', ''),
                'uploaded_at': attachment.get('uploaded_at', ''),
            })
    return formatted


def create_user_message(
    content: str,
    file_attachments: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Create standardized user message object.
    
    Args:
        content: Message content
        file_attachments: Optional file attachments
        
    Returns:
        Formatted user message dictionary
    """
    user_msg = {
        "role": "user", 
        "content": content, 
        "timestamp": int(time.time() * 1000)
    }
    
    if file_attachments:
        user_msg["fileAttachments"] = format_file_attachments(file_attachments)
    
    return user_msg


def create_assistant_message(
    content: str,
    enrichment_metadata: Optional[Dict[str, Any]] = None,
    user_info: Optional[str] = None,
    structured_output: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create standardized assistant message with metadata.
    
    Args:
        content: Assistant response content
        enrichment_metadata: Optional enrichment metadata
        user_info: Optional user context information
        structured_output: Optional structured output fields (hasQuestions, questions, responseOptions)
        
    Returns:
        Formatted assistant message dictionary
    """
    assistant_msg = {
        "role": "assistant", 
        "content": content, 
        "timestamp": int(time.time() * 1000)
    }
    
    # Add structured output fields if available
    if structured_output:
        if structured_output.get("hasQuestions") is not None:
            assistant_msg["hasQuestions"] = structured_output["hasQuestions"]
        if structured_output.get("questions"):
            assistant_msg["questions"] = structured_output["questions"]
        if structured_output.get("awaitingUserResponse") is not None:
            assistant_msg["awaitingUserResponse"] = structured_output["awaitingUserResponse"]
        if structured_output.get("responseOptions"):
            assistant_msg["responseOptions"] = structured_output["responseOptions"]
    
    # Extract decision IDs from enrichment_metadata for feedback loop
    if enrichment_metadata:
        # Model selection decision ID (for model selection MAB feedback)
        decision_id = enrichment_metadata.get("model_selection_decision_id")
        if decision_id:
            assistant_msg["decisionId"] = decision_id
        else:
            logger.warning(
                f"[MessageFormatter] No model_selection_decision_id in enrichment_metadata. "
                f"Keys: {list(enrichment_metadata.keys())}"
            )
        
        # Context enrichment decision ID (for context enrichment MAB feedback)
        context_decision_id = enrichment_metadata.get("decision_id")
        if context_decision_id:
            assistant_msg["contextDecisionId"] = context_decision_id
        else:
            logger.debug(
                f"[MessageFormatter] No context enrichment decision_id in enrichment_metadata"
            )
    else:
        logger.warning(
            f"[MessageFormatter] No enrichment_metadata provided - decisionId/contextDecisionId will be missing"
        )
    
    # Store high-level context metadata (NOT the full 39k+ char enriched context)
    # This provides visibility into what context was available without document size issues
    if user_info and enrichment_metadata:
        context_summary = {
            "context_length_chars": len(user_info),
            "sources_used": {
                "crystals": enrichment_metadata.get("crystals", {}).get("count", 0),
                "stardust": enrichment_metadata.get("stardust", {}).get("count", 0),
                "suggestions": enrichment_metadata.get("suggestions", {}).get("count", 0)
            },
            "strategy": enrichment_metadata.get("strategy", {}).get("name", "unknown"),
            "enrichment_timestamp": enrichment_metadata.get("timestamp", int(time.time() * 1000))
        }
        assistant_msg["context_summary"] = context_summary
    
    return assistant_msg
