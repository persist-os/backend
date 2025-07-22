"""
Smart Notes Inline API Routes.

Provides endpoints for the inline AI assistant functionality:
- Generic writing (Ask AI Anything)
- Type-specific analysis (delegates to smart-note-typed)
- Idea suggestions (delegates to smart-note-ideas)
"""
from fastapi import APIRouter, HTTPException, Request, status
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.smart_notes_inline.generic_writing_agent import generic_writing_agent
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona, format_user_info
import logging

logger = logging.getLogger("smart_notes_inline")

# Pydantic models
class GenericWritingRequest(BaseModel):
    """Request model for generic writing (Ask AI Anything)."""
    noteId: Optional[str] = Field(None, description="Optional ID of the note")
    noteContent: str = Field(..., description="The current content of the note")
    userPrompt: str = Field(..., description="The user's prompt or question")
    title: Optional[str] = Field(None, description="The note title")
    platform: Optional[str] = Field(None, description="The platform context")
    tags: Optional[list[str]] = Field(default_factory=list, description="Note tags")

class GenericWritingResponse(BaseModel):
    """Response model for generic writing."""
    success: bool = Field(..., description="Whether the operation was successful")
    continuation: str = Field(..., description="The content continuation to append")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")

class SmartNoteAnalysisRequest(BaseModel):
    """Request model for type-specific analysis."""
    noteId: Optional[str] = Field(None, description="Optional ID of the note")
    noteContent: str = Field(..., description="The current content of the note")
    noteType: str = Field(..., description="The type of the note for analysis")
    title: Optional[str] = Field(None, description="The note title")
    platform: Optional[str] = Field(None, description="The platform context")
    tags: Optional[list[str]] = Field(default_factory=list, description="Note tags")

class NoteIdeaSuggestionsRequest(BaseModel):
    """Request model for note idea suggestions."""
    noteId: Optional[str] = Field(None, description="Optional ID of the note")
    noteContent: str = Field(..., description="The current content of the note")
    platform: Optional[str] = Field(None, description="Optional platform context")
    limit: int = Field(5, description="Number of ideas to generate")

# Router setup
router = APIRouter(
    prefix="/smart-notes-inline",
    tags=["Smart Notes Inline"],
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

@router.post("/generic-writing", response_model=GenericWritingResponse)
async def ask_ai_anything(
    request: Request,
    body: GenericWritingRequest
) -> GenericWritingResponse:
    """
    Generic writing agent endpoint for "Ask AI Anything" functionality.
    
    Takes the current note context and user prompt, returns content continuation
    that can be appended directly to the note body.
    """
    user_id = get_user_id(request)
    
    try:
        # Fetch user info for context
        user_info = await get_user_info_and_persona(user_id)
        
        # Prepare the user message for the agent
        context_parts = []
        
        # Add note context
        if body.title:
            context_parts.append(f"Note Title: {body.title}")
        
        if body.platform:
            context_parts.append(f"Platform: {body.platform}")
            
        if body.tags:
            context_parts.append(f"Tags: {', '.join(body.tags)}")
        
        context_parts.append(f"Current Note Content:\n{body.noteContent}")
        context_parts.append(f"User Request: {body.userPrompt}")
        
        # Combine context into user message
        user_message = "\n\n".join(context_parts)
        
        # Add user context if available
        if user_info:
            user_message = format_user_info(user_message, user_info)
        
        # Run the generic writing agent with user message
        result = await generic_writing_agent.arun(
            user_message,
            user_id=user_id
        )
        
        # Extract continuation from result
        continuation = ""
        if hasattr(result, 'continuation'):
            continuation = result.continuation
        elif hasattr(result, 'content') and hasattr(result.content, 'continuation'):
            continuation = result.content.continuation
        elif isinstance(result, str):
            continuation = result
        else:
            continuation = str(result)
        
        if not continuation or not continuation.strip():
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Agent returned empty continuation"
            )
        
        logger.info(f"Successfully generated continuation for user {user_id}")
        
        return GenericWritingResponse(
            success=True,
            continuation=continuation,
            metadata={
                "user_id": user_id,
                "note_id": body.noteId,
                "platform": body.platform,
                "prompt_length": len(body.userPrompt),
                "note_length": len(body.noteContent)
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in generic writing: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate continuation: {str(e)}"
        )

@router.post("/smart-note-analysis")
async def request_type_specific_analysis(
    request: Request,
    body: SmartNoteAnalysisRequest
) -> Dict[str, Any]:
    """
    Delegate to the smart-note-typed analysis system.
    
    This endpoint acts as a proxy to the existing typed analysis system
    but formatted for inline usage.
    """
    user_id = get_user_id(request)
    
    try:
        # Import the typed analysis function
        from app.agents.smart_notes_typed.runner import run_typed_smart_note_agent
        
        # Prepare note data for typed analysis
        note_data = {
            "content": body.noteContent,
            "title": body.title or "Untitled Note",
            "type": body.noteType,
            "platform": body.platform,
            "tags": body.tags or [],
            "userId": user_id
        }
        
        # Run typed analysis
        result = await run_typed_smart_note_agent(note_data, user_id)
        
        if result.get("success"):
            logger.info(f"Successfully analyzed {body.noteType} note for user {user_id}")
            return {
                "success": True,
                "analysis": result["data"]["analysis"],
                "type": body.noteType,
                "metadata": {
                    "user_id": user_id,
                    "note_id": body.noteId,
                    "agent_used": result["data"].get("agent_used"),
                    "processed_at": result["data"].get("processed_at")
                }
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Analysis failed: {result.get('error', 'Unknown error')}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in type-specific analysis: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to analyze note: {str(e)}"
        )

@router.post("/note-idea-suggestions")
async def request_idea_suggestions(
    request: Request,
    body: NoteIdeaSuggestionsRequest
) -> Dict[str, Any]:
    """
    Delegate to the smart-note-ideas system but with note context.
    
    This endpoint ensures the ideas agent always gets the current note context
    for more relevant suggestions.
    """
    user_id = get_user_id(request)
    
    try:
        # Import the ideas agent
        from app.agents.smart_notes.smart_notes_ideas.agent import idea_agent
        from app.utility.smart_note_utils import extract_ideas_from_result
        
        # Prepare user message with note content and context
        platform_context = body.platform if body.platform else "general"
        
        # Create the user message with the note content and context
        user_message = f"Platform: {platform_context}\n\nCurrent Note Content:\n{body.noteContent}\n\nPlease generate content ideas based on this note."
        
        # Fetch user info for additional context  
        user_info = await get_user_info_and_persona(user_id)
        if user_info:
            user_message = format_user_info(user_message, user_info)
        
        logger.debug(f"User message prepared for agent: {user_message[:200]}...")
        
        # Run the ideas agent with the user message
        result = await idea_agent.arun(
            user_message,
            user_id=user_id
        )
        
        # Extract ideas using the existing utility function
        ideas = extract_ideas_from_result(result)
        
        # Limit the number of ideas
        if len(ideas) > body.limit:
            ideas = ideas[:body.limit]
        
        logger.info(f"Successfully generated {len(ideas)} ideas for user {user_id}")
        
        metadata = {
            "user_id": user_id,
            "note_id": body.noteId,
            "note_length": len(body.noteContent),
            "ideas_count": len(ideas)
        }
        
        # Add platform to metadata if provided
        if body.platform:
            metadata["platform"] = body.platform
        
        return {
            "success": True,
            "ideas": ideas,
            "metadata": metadata
        }
        
    except Exception as e:
        logger.error(f"Error generating idea suggestions: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate ideas: {str(e)}"
        )

@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """Health check endpoint for smart notes inline system."""
    return {
        "success": True,
        "data": {
            "status": "healthy",
            "system": "smart_notes_inline",
            "endpoints": [
                "/generic-writing",
                "/smart-note-analysis", 
                "/note-idea-suggestions"
            ]
        }
    } 