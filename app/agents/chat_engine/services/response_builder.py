"""
Response builder service for formatting chat responses with metadata.
"""
import time
from typing import Dict, Any, Optional
from app.agents.persona_crystallization.traces.token_dam_service import get_token_dam_service

async def build_chat_response(
    result: Dict[str, Any],
    user_id: str,
    user_query: str,
    grading_metadata: Optional[Dict[str, Any]] = None,
    context_was_graded: bool = False
) -> Dict[str, Any]:
    """Build final chat response with metadata and token dam accumulation."""
    
    # Ensure metadata exists and is a dictionary
    if 'metadata' not in result or not isinstance(result['metadata'], dict):
        result['metadata'] = {}
        
    # Move suggestions to root level if they exist in metadata
    if 'suggestions' in result.get('metadata', {}):
        result['suggestions'] = result['metadata']['suggestions']
        
    # Ensure we don't have a leftover onboarding flag
    if result["metadata"].get("is_onboarding"):
        result["metadata"]["is_onboarding"] = False
    
    # 🔥 TOKEN DAM: Accumulate messages for persona crystallization
    if result.get("status") == "success" and result.get("session_id"):
        try:
            # Initialize token dam service for this request
            token_dam_service = get_token_dam_service()
            
            # Create message objects for both user and assistant
            user_message = {
                "content": user_query,
                "role": "user",
                "timestamp": time.time()
            }
            
            assistant_message = {
                "content": result.get("response", ""),
                "role": "assistant", 
                "timestamp": time.time()
            }
            
            # Use session_id as conversation_id for token dam
            conversation_id = result["session_id"]
            
            # Accumulate both messages
            print(f"[TOKEN_DAM] 🪣 Accumulating messages for conversation {conversation_id}")
            await token_dam_service.accumulate_message(conversation_id, user_message, user_id)
            await token_dam_service.accumulate_message(conversation_id, assistant_message, user_id)
            
            # Get dam status for logging
            dam_status = await token_dam_service.get_dam_status(conversation_id)
            if dam_status.get("exists"):
                tokens = dam_status.get("accumulated_tokens", 0)
                progress = dam_status.get("progress_percentage", 0)
                print(f"[TOKEN_DAM] 📊 Dam status: {tokens} tokens ({progress:.1f}% full)")
            
        except Exception as dam_error:
            print(f"[TOKEN_DAM] ⚠️ Error accumulating messages: {str(dam_error)}")
            # Don't fail the chat request if dam fails
    
    # Add grading metadata to final response
    if context_was_graded and grading_metadata:
        result['metadata']['context_graded'] = True
        result['metadata']['grading_summary'] = grading_metadata
        print(f"[build_chat_response] Added grading metadata: {grading_metadata.get('relevant_items', 0)}/{grading_metadata.get('total_items', 0)} items relevant")
    else:
        result['metadata']['context_graded'] = False
    
    return result

def build_persona_response(
    result: Dict[str, Any],
    session_id: str,
    is_persona_update_trigger: bool
) -> Dict[str, Any]:
    """Build response for persona flow interactions."""
    # Ensure result is a dictionary
    if hasattr(result, 'dict'):
        result = result.dict()
    
    # Get metadata and clean it
    metadata = result.get("metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}
    
    # Ensure suggestions are only at root level
    suggestions = result.get('suggestions', [])
    if not isinstance(suggestions, list):
        suggestions = []
    
    # Build clean response - let frontend fetch persona from Convex
    response = {
        "response": result.get("agent_response", ""),
        "chat_response": result.get("agent_response", ""),  # Frontend expects this field
        "status": result.get("status", "success"),
        "session_id": session_id,
        "suggestions": suggestions,
        "metadata": {
            "is_persona_flow": True,
            "is_persona_update": is_persona_update_trigger,  # Flag to indicate this is an update flow
            # Only send completion flag - frontend will fetch persona from Convex
            "is_persona_complete": metadata.get("is_persona_complete", False),
            "persona_created": metadata.get("is_persona_complete", False)  # Additional flag for clarity
        }
    }
    
    return response

def build_error_response(error_message: str, session_id: Optional[str] = None) -> Dict[str, Any]:
    """Build standardized error response."""
    return {
        "response": error_message,
        "status": "error",
        "session_id": session_id,
        "metadata": {"error": True}
    }
