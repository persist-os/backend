"""
Smart Notes Typed Agent Runner.

Routes notes to the appropriate specialized agent based on the note type field.
Ensures full compliance with the schema requirements.
"""
import time
import json
import traceback
import logging
from typing import Dict, Any, Optional, Literal
from app.agents.smart_notes_typed.idea_bank_agent import idea_bank_agent
from app.agents.smart_notes_typed.content_script_agent import content_script_agent
from app.agents.smart_notes_typed.collaboration_note_agent import collaboration_note_agent
from app.agents.smart_notes_typed.analytics_insight_agent import analytics_insight_agent
from app.agents.smart_notes_typed.reflection_journal_agent import reflection_journal_agent
from app.agents.smart_notes_typed.task_checklist_agent import task_checklist_agent

# Type definitions matching the schema
NoteType = Literal[
    "idea_bank",
    "content_script", 
    "collaboration_note",
    "analytics_insight",
    "reflection_journal",
    "task_checklist",
    "email_draft"
]

# Agent mapping
AGENT_MAP = {
    "idea_bank": idea_bank_agent,
    "content_script": content_script_agent,
    "collaboration_note": collaboration_note_agent,
    "analytics_insight": analytics_insight_agent,
    "reflection_journal": reflection_journal_agent,
    "task_checklist": task_checklist_agent,
    "email_draft": content_script_agent,  # Use content script agent for emails
}

async def run_typed_smart_note_agent(note: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Run the appropriate typed smart note agent based on the note's type field.
    
    Args:
        note: Dictionary containing note content and metadata (must include 'type' field)
        user_id: Optional user ID for persona context
        
    Returns:
        Dictionary with success status, analysis content, and metadata
    """
    logger = logging.getLogger(__name__)
    
    # Validate input
    if not isinstance(note, dict):
        return {"success": False, "error": "Note must be a dictionary."}
    
    if "content" not in note or not note["content"]:
        return {"success": False, "error": "Note must have content."}
    
    if "type" not in note:
        return {"success": False, "error": "Note must have a type field."}
    
    note_type = note["type"]
    if note_type not in AGENT_MAP:
        return {
            "success": False, 
            "error": f"Unsupported note type: {note_type}. Supported types: {list(AGENT_MAP.keys())}"
        }
    
    try:
        # Get the appropriate agent
        agent = AGENT_MAP[note_type]
        
        # Prepare the message content with context
        message_content = f"""Please analyze this {note_type.replace('_', ' ')} note and provide structured feedback:

Note Content:
{note['content']}

Note Metadata:
- Type: {note_type}
- Title: {note.get('title', 'Untitled')}
- Platform: {note.get('platform', 'Not specified')}
- Tags: {note.get('tags', [])}
- Important: {note.get('important', False)}
- References: {note.get('references', [])}

Provide your analysis in well-structured markdown format."""
        
        # Run the agent
        result = agent.run(message_content, stream=False)
        
        # Extract content from result
        if hasattr(result, 'content'):
            analysis_content = result.content
        else:
            analysis_content = str(result)
            
        # Clean up markdown if needed
        if isinstance(analysis_content, str):
            markdown_start = analysis_content.find('#')
            if markdown_start > 0:
                analysis_content = analysis_content[markdown_start:]
                logger.info("Cleaned up preamble text from markdown response")
        
        # Return structured response matching schema expectations
        return {
            "success": True,
            "data": {
                "analysis": analysis_content,
                "original_note": note["content"],
                "note_type": note_type,
                "agent_used": agent.name,
                "processed_at": time.time()
            },
            "metadata": {
                "title": note.get('title'),
                "platform": note.get('platform'),
                "tags": note.get('tags', []),
                "important": note.get('important', False),
                "references": note.get('references', []),
                "type": note_type,
                "user_id": user_id
            }
        }
        
    except Exception as e:
        logger.error(f"Error in run_typed_smart_note_agent: {str(e)}\n{traceback.format_exc()}")
        return {
            "success": False,
            "error": str(e),
            "trace": traceback.format_exc(),
            "data": {
                "original_note": note["content"],
                "note_type": note.get("type")
            }
        }

def get_supported_note_types() -> list[str]:
    """Get list of supported note types."""
    return list(AGENT_MAP.keys())

def validate_note_schema(note: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate note against the expected schema.
    
    Returns:
        Dictionary with validation results
    """
    errors = []
    warnings = []
    
    # Required fields
    if "content" not in note:
        errors.append("Missing required field: content")
    elif not note["content"] or not note["content"].strip():
        errors.append("Content field cannot be empty")
        
    if "title" not in note:
        errors.append("Missing required field: title")
    elif not note["title"] or not note["title"].strip():
        errors.append("Title field cannot be empty")
        
    if "userId" not in note:
        errors.append("Missing required field: userId")
        
    if "createdAt" not in note:
        errors.append("Missing required field: createdAt")
        
    if "updatedAt" not in note:
        errors.append("Missing required field: updatedAt")
        
    # Type validation
    if "type" in note:
        if note["type"] not in AGENT_MAP:
            errors.append(f"Invalid note type: {note['type']}. Supported types: {list(AGENT_MAP.keys())}")
    else:
        warnings.append("Note type not specified - will need to be determined")
        
    # Tags validation
    if "tags" not in note:
        warnings.append("No tags specified")
    elif not isinstance(note["tags"], list):
        errors.append("Tags must be an array")
        
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    } 