"""
Smart Notes Typed API Routes.

Provides endpoints for the typed smart notes system with specialized agents
for different note types (idea_bank, content_script, etc.).
"""
from fastapi import APIRouter, HTTPException, Request, status, Depends
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field, validator
from app.agents.smart_notes_typed.runner import (
    run_typed_smart_note_agent,
    get_supported_note_types,
    validate_note_schema
)
import logging

logger = logging.getLogger("smart_note_typed")

# Pydantic models
class TypedSmartNoteRequest(BaseModel):
    content: str = Field(..., description="The content of the note")
    title: str = Field(..., description="The title of the note")
    type: str = Field(..., description="The type of the note")
    platform: Optional[str] = Field(None, description="The platform this note is for")
    tags: Optional[list[str]] = Field(default_factory=list, description="Tags for the note")
    important: Optional[bool] = Field(False, description="Whether the note is marked as important")
    references: Optional[list[str]] = Field(default_factory=list, description="References for the note")
    
    @validator('type')
    def validate_note_type(cls, v):
        supported_types = get_supported_note_types()
        if v not in supported_types:
            raise ValueError(f'Note type must be one of: {", ".join(supported_types)}')
        return v

class TypedSmartNoteAnalyzeRequest(BaseModel):
    noteId: Optional[str] = Field(None, description="Optional ID of the note")
    content: str = Field(..., description="The content to analyze")
    title: str = Field(..., description="The title of the note")
    type: str = Field(..., description="The type of the note")
    platform: Optional[str] = Field(None, description="The platform this note is for")
    tags: Optional[list[str]] = Field(default_factory=list, description="Tags for the note")
    important: Optional[bool] = Field(False, description="Whether the note is marked as important")
    references: Optional[list[str]] = Field(default_factory=list, description="References for the note")
    
    @validator('type')
    def validate_note_type(cls, v):
        supported_types = get_supported_note_types()
        if v not in supported_types:
            raise ValueError(f'Note type must be one of: {", ".join(supported_types)}')
        return v

# Router setup
router = APIRouter(
    prefix="/smart-note-typed",
    tags=["Smart Notes Typed"],
    responses={404: {"description": "Not found"}},
)

def get_user_id(request: Request) -> str:
    """Extract user ID from request state."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="User ID not found in request state (authentication failed)"
        )
    return user_id

@router.get("/supported-types")
async def get_supported_note_types_endpoint() -> Dict[str, Any]:
    """Get list of supported note types."""
    return {
        "success": True,
        "data": {
            "supported_types": get_supported_note_types(),
            "total_types": len(get_supported_note_types())
        }
    }

@router.post("/analyze")
async def analyze_typed_note(
    request: Request, 
    body: TypedSmartNoteAnalyzeRequest
) -> Dict[str, Any]:
    """
    Analyze a note using the appropriate typed agent based on the note's type.
    """
    user_id = get_user_id(request)
    
    try:
        # Convert request to note format
        note = {
            "content": body.content,
            "title": body.title,
            "type": body.type,
            "platform": body.platform,
            "tags": body.tags or [],
            "important": body.important or False,
            "references": body.references or [],
            "userId": user_id,
            "createdAt": 0,  # Will be set by the system if needed
            "updatedAt": 0   # Will be set by the system if needed
        }
        
        # Validate the note schema
        validation = validate_note_schema(note)
        if not validation['valid']:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Note schema validation failed",
                    "errors": validation['errors'],
                    "warnings": validation['warnings']
                }
            )
        
        # Run the appropriate typed agent
        result = await run_typed_smart_note_agent(note, user_id)
        
        if result['success']:
            logger.info(f"Successfully analyzed {body.type} note for user {user_id}")
            return result
        else:
            logger.error(f"Failed to analyze {body.type} note: {result.get('error')}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Analysis failed: {result.get('error', 'Unknown error')}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error analyzing typed note: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error: {str(e)}"
        )

@router.post("/validate")
async def validate_note(
    body: TypedSmartNoteRequest
) -> Dict[str, Any]:
    """
    Validate a note against the schema without running analysis.
    """
    try:
        note = {
            "content": body.content,
            "title": body.title,
            "type": body.type,
            "platform": body.platform,
            "tags": body.tags or [],
            "important": body.important or False,
            "references": body.references or [],
            "userId": "validation_user",  # Placeholder for validation
            "createdAt": 0,
            "updatedAt": 0
        }
        
        validation = validate_note_schema(note)
        
        return {
            "success": True,
            "data": {
                "valid": validation['valid'],
                "errors": validation['errors'],
                "warnings": validation['warnings'],
                "note_type": body.type,
                "agent_available": body.type in get_supported_note_types()
            }
        }
        
    except Exception as e:
        logger.error(f"Error validating note: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Validation failed: {str(e)}"
        )

@router.get("/agent-info/{note_type}")
async def get_agent_info(note_type: str) -> Dict[str, Any]:
    """
    Get information about a specific typed agent.
    """
    supported_types = get_supported_note_types()
    
    if note_type not in supported_types:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Note type '{note_type}' not supported. Available types: {', '.join(supported_types)}"
        )
    
    # Map note types to their descriptions
    agent_descriptions = {
        "idea_bank": "Analyzes creative concepts, brainstorming content, and innovative opportunities",
        "content_script": "Optimizes structured content plans, video scripts, and social media copy",
        "collaboration_note": "Processes team communications, meeting notes, and project discussions",
        "analytics_insight": "Interprets data analysis, performance metrics, and analytics insights",
        "reflection_journal": "Analyzes personal reflections, learning insights, and retrospectives",
        "task_checklist": "Optimizes to-do lists, project tasks, and workflow management"
    }
    
    return {
        "success": True,
        "data": {
            "note_type": note_type,
            "agent_name": f"{note_type.replace('_', ' ').title()} Agent",
            "description": agent_descriptions.get(note_type, "Specialized agent"),
            "supported": True,
            "analysis_framework": f"Specialized framework for {note_type.replace('_', ' ')} analysis"
        }
    }

@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """
    Health check endpoint for the typed smart notes system.
    """
    try:
        supported_types = get_supported_note_types()
        return {
            "success": True,
            "data": {
                "status": "healthy",
                "agents_available": len(supported_types),
                "supported_types": supported_types,
                "system": "smart_notes_typed"
            }
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Health check failed: {str(e)}"
        ) 