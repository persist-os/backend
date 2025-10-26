"""
Smart Notes Inline API Routes.

Provides endpoints for the inline AI assistant functionality:
- Generic writing (Ask AI Anything)
- Type-specific analysis (delegates to smart-note-typed)
- Idea suggestions (delegates to smart-note-ideas)
"""
from fastapi import APIRouter, HTTPException, Request, status
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.agents.smart_notes_inline.generic_writing_agent import create_generic_writing_agent
import logging
from app.models.smart_note_models import GenericWritingRequest, GenericWritingResponse, SmartNoteAnalysisRequest, NoteIdeaSuggestionsRequest


logger = logging.getLogger("smart_notes_inline")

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
        # Use ContextEnrichmentService for proper user info and shard search
        from app.agents.shared.context_enrichment_service import context_enrichment_service
        
        # Use context enrichment service with vector search for shards
        enrichment_result = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=body.userPrompt,  # Use user's prompt for vector search
            use_vector_search=True,
            content_types=["shard"],  # Vector search specifically for shards
            vector_search_limit=15,
            include_user_info=True
        )
        
        # Extract user info from enrichment result
        user_info = enrichment_result.get("user_data_raw")
        if not user_info:
            # Fallback if enrichment fails - create minimal user info structure
            user_info = {
                "user": None,
                "crystals": {
                    "user_id": user_id,
                    "shards": [],
                    "crystals": []
                }
            }
        
        # Extract shards from vector search results
        vector_results = enrichment_result.get("vector_search_results", [])
        shard_results = [item for item in vector_results if item.get("contentType") == "shard"]
        
        # Ensure shard results from vector search are included in user_info
        if shard_results and user_info.get("crystals"):
            user_info["crystals"]["shards"] = shard_results
        
        # Log detailed enrichment results for debugging
        metadata = enrichment_result.get("enrichment_metadata", {})
        logger.info(
            f"✅ [InlineWriting] Context enrichment COMPLETE for user {user_id}: "
            f"Found {len(shard_results)} relevant shards from vector search | "
            f"Vector search: {metadata.get('vector_search_performed', False)} | "
            f"Total vector results: {len(vector_results)} | "
            f"User info: {metadata.get('user_info_fetched', False)}"
        )
        
        # Prepare notepad context for the agent
        notepad_context = {
            "content": body.noteContent,
            "title": body.title,
            "platform": body.platform,
            "tags": body.tags
        }
        
        # Create agent instance with context
        agent = create_generic_writing_agent(
            user_id=user_id,
            user_info=user_info,
            notepad_context=notepad_context
        )
        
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
        
        # Use the enriched context from the service
        enriched_context = enrichment_result.get("user_info_formatted", "")
        if enriched_context:
            user_message = f"{enriched_context}\n\n=== USER MESSAGE ===\n{user_message}"
        
        # Log context compilation for debugging
        metadata = enrichment_result.get("enrichment_metadata", {})
        logger.info(
            f"📋 [InlineWriting] Context compiled - "
            f"Shards from vector search: {len(shard_results)}, "
            f"Total vector results: {len(vector_results)}, "
            f"User info: {metadata.get('user_info_fetched', False)}, "
            f"Message length: {len(user_message)} chars"
        )
        
        # Run the generic writing agent with user message
        result = await agent.arun(
            user_message,
            user_id=user_id
        )
        
        # Extract continuation from result - now expects raw string content
        continuation = ""
        if isinstance(result, str):
            continuation = result
        elif hasattr(result, 'content'):
            # Handle RunOutput object from agno
            if isinstance(result.content, str):
                continuation = result.content
            else:
                continuation = str(result.content)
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