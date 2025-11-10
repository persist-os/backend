"""
Formation Utilities - Clean helpers for layer input formatting and data extraction.

Keeps the executor focused on orchestration, not data wrangling.

ENHANCED: When shards are empty, fetches messages, A2A notes, and assignment fingerprint.
"""

import logging
from typing import Dict, List, Any, Optional
import json

logger = logging.getLogger(__name__)


def format_shards_text(shards: List[Dict], limit: int = 50) -> str:
    """Format shards as numbered text blocks."""
    formatted = []
    for i, shard in enumerate(shards[:limit], 1):
        content = shard.get("content") or shard.get("text", "")
        shard_id = shard.get("_id", f"shard_{i}")
        formatted.append(f"[SHARD {i} - {shard_id}]\n{content}\n")
    return "\n".join(formatted)


def format_stardust_summary(stardust: List[Dict], limit: int = 10) -> str:
    """Format stardust as simple list."""
    if not stardust:
        return "No stardust available"
    
    formatted = []
    for i, star in enumerate(stardust[:limit], 1):
        title = star.get("title") or star.get("name", "Untitled")
        formatted.append(f"{i}. {title}")
    return "\n".join(formatted)


def extract_shard_metadata(shards: List[Dict]) -> List[Dict]:
    """Extract minimal metadata for traceability."""
    return [{
        "shard_id": s.get("_id"),
        "created_at": s.get("_creationTime") or s.get("createdAt"),
        "content_type": s.get("contentType") or s.get("sourceType"),
        "word_count": len((s.get("content") or "").split())
    } for s in shards]


def extract_stardust_metadata(stardust: List[Dict]) -> List[Dict]:
    """Extract minimal metadata for traceability."""
    return [{
        "stardust_id": s.get("_id"),
        "title": s.get("title") or s.get("name"),
        "created_at": s.get("_creationTime") or s.get("createdAt")
    } for s in stardust]


def model_to_dict(output: Any) -> Dict:
    """Safely convert Pydantic model to dict."""
    if not output:
        return {}
    if hasattr(output, 'model_dump'):
        return output.model_dump()
    if isinstance(output, dict):
        return output
    return {}


async def build_layer_context(
    layer_number: int,
    shards: List[Dict],
    stardust: List[Dict],
    layer_outputs: Dict[int, Any],
    user_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    project_id: Optional[str] = None
) -> str:
    """
    Build context string for any layer intelligently.
    
    Each layer gets what it needs, nothing more.
    Failed previous layers are gracefully excluded.
    
    ENHANCED: When shards are empty, fetches:
    - User messages from conversation
    - A2A notes
    - Assignment fingerprint
    
    Args:
        layer_number: Layer number (1-5)
        shards: List of shard dicts
        stardust: List of stardust dicts
        layer_outputs: Dict of previous layer outputs
        user_id: User ID (for fetching messages/fingerprint)
        conversation_id: Conversation ID (for fetching messages/A2A notes)
        project_id: Project ID (for fetching fingerprint)
    """
    
    if layer_number == 1:
        # Layer 1: Raw content from shards, OR messages + A2A notes + fingerprint if no shards
        if shards:
            return format_shards_text(shards)
        else:
            # No shards - fetch messages, A2A notes, and fingerprint
            alt_context = await _build_alternative_context(user_id, conversation_id, project_id)
            if alt_context:
                return alt_context
            else:
                logger.warning("[build_layer_context] No shards and no alternative data sources available")
                return "No content available for cognitive field formation."
    
    elif layer_number == 2:
        # Layer 2: Layer 1 output + reference to sources
        context_parts = []
        
        if 1 in layer_outputs:
            context_parts.append(f"LAYER 1 OUTPUT:\n{json.dumps(model_to_dict(layer_outputs[1]), indent=2)}")
        
        # Include shards if available, otherwise include alternative sources
        if shards:
            context_parts.append(f"\nALL SHARDS (for reference):\n{format_shards_text(shards)}")
        else:
            # Include messages/A2A/fingerprint as reference
            alt_context = await _build_alternative_context(user_id, conversation_id, project_id)
            if alt_context:
                context_parts.append(f"\nSOURCE DATA (messages/A2A/fingerprint):\n{alt_context}")
        
        context_parts.append(f"\nSTARDUST CONTEXT:\n{format_stardust_summary(stardust)}")
        
        return "\n".join(context_parts)
    
    elif layer_number == 3:
        # Layer 3: Layers 1+2 + metadata
        context_parts = []
        
        for layer_num in [1, 2]:
            if layer_num in layer_outputs:
                context_parts.append(f"LAYER {layer_num} OUTPUT:\n{json.dumps(model_to_dict(layer_outputs[layer_num]), indent=2)}")
        
        # Include metadata from shards if available, otherwise from alternative sources
        if shards:
            context_parts.append(f"\nSHARD METADATA:\n{json.dumps(extract_shard_metadata(shards), indent=2)}")
        else:
            # Include metadata from alternative sources
            alt_context = await _build_alternative_context(user_id, conversation_id, project_id)
            if alt_context:
                context_parts.append(f"\nSOURCE METADATA:\n{alt_context}")
        
        context_parts.append(f"\nSTARDUST METADATA:\n{json.dumps(extract_stardust_metadata(stardust), indent=2)}")
        
        return "\n".join(context_parts)
    
    elif layer_number == 4:
        # Layer 4: Complete field from all previous layers
        complete_field = {
            f"layer_{num}": model_to_dict(layer_outputs[num])
            for num in [1, 2, 3]
            if num in layer_outputs
        }
        
        return f"COMPLETE COGNITIVE FIELD:\n{json.dumps(complete_field, indent=2)}"
    
    return ""


async def _build_alternative_context(
    user_id: Optional[str],
    conversation_id: Optional[str],
    project_id: Optional[str]
) -> str:
    """
    Build context from messages, A2A notes, and fingerprint when shards are unavailable.
    
    Helper function to avoid code duplication.
    """
    context_parts = []
    
    # Fetch messages if conversation_id available
    if conversation_id and user_id:
        try:
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            conv_response = await get_conversation_by_id(user_id, conversation_id)
            if conv_response.success and conv_response.data:
                messages = conv_response.data.get("messages", [])
                if messages:
                    context_parts.append("=== CONVERSATION MESSAGES ===\n")
                    for msg in messages[-50:]:  # Last 50 messages
                        role = msg.get("role", "unknown")
                        content = msg.get("content", "")
                        timestamp = msg.get("timestamp", 0)
                        context_parts.append(f"[{role}] ({timestamp}): {content}\n")
        except Exception as e:
            logger.warning(f"[_build_alternative_context] Failed to fetch messages: {e}")
    
    # Fetch A2A notes if conversation_id or project_id available
    if (conversation_id or project_id) and user_id:
        try:
            from app.convex_toolkit.api.a2a_notes_convex import get_latest_a2a_notes
            a2a_response = await get_latest_a2a_notes(
                conversation_id=conversation_id,
                project_id=project_id,
                limit=10
            )
            if a2a_response.success and a2a_response.data:
                notes = a2a_response.data if isinstance(a2a_response.data, list) else []
                if notes:
                    context_parts.append("\n=== A2A NOTES (Agent-to-Agent Communication) ===\n")
                    for note in notes:
                        agent_id = note.get("agentId", "unknown")
                        report = note.get("report", {})
                        summary = report.get("summary", "") or report.get("content", "")
                        context_parts.append(f"[{agent_id}]: {summary}\n")
        except Exception as e:
            logger.warning(f"[_build_alternative_context] Failed to fetch A2A notes: {e}")
    
    # Fetch assignment fingerprint if project_id available
    if project_id and user_id:
        try:
            from app.convex_toolkit.api.assignment_fingerprint import get_assignment_fingerprint
            fp_response = await get_assignment_fingerprint(project_id, user_id)
            if fp_response.success and fp_response.data:
                fingerprint = fp_response.data
                context_parts.append("\n=== ASSIGNMENT FINGERPRINT ===\n")
                # Include key fingerprint fields
                goals = fingerprint.get("currentGoals", [])
                constraints = fingerprint.get("currentConstraints", [])
                if goals:
                    context_parts.append(f"Goals: {', '.join(goals)}\n")
                if constraints:
                    context_parts.append(f"Constraints: {', '.join(constraints)}\n")
                # Include widget preferences if available
                widget_prefs = fingerprint.get("widgetPreferences")
                if widget_prefs:
                    context_parts.append(f"Widget Preferences: {json.dumps(widget_prefs, indent=2)}\n")
        except Exception as e:
            logger.warning(f"[_build_alternative_context] Failed to fetch fingerprint: {e}")
    
    return "\n".join(context_parts) if context_parts else ""

