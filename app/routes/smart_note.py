import logging
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from typing import List, Optional
from app.models.smart_note_models import NoteMetadataRequest, NoteMetadataResponse, NoteMetadata
from app.agents.smart_notes.metadata_agent import NoteMetadataAgent
from app.convex_toolkit.api.smart_note_convex import update_note, get_notes_by_user, get_note_by_id, get_recent_notes
from enum import Enum

# Configure logging
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/smart-notes",
    tags=["Smart Notes"]
)

@router.post("/generate-metadata", 
             response_model=NoteMetadataResponse,
             status_code=status.HTTP_200_OK,
             summary="Generate and Save Note Metadata",
             description="Analyzes note content to generate a title, tags, and type, then saves it to Convex.")
async def generate_and_save_note_metadata(
    request: Request,
    request_data: NoteMetadataRequest,
):
    """
    This endpoint orchestrates the process of enriching a smart note.
    
    - It authenticates the user via the `user_id` attached to the request state.
    - It invokes the `NoteMetadataAgent` to generate a title, tags, and type from the note's content.
    - It calls the `updateNote` mutation in Convex to persist the new metadata.
    """
    # The user_id is attached to the request state by the auth middleware
    user_id = request.state.user_id
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )
    
    logger.info(f"Generating metadata for note {request_data.note_id} for user {user_id}")
    
    try:
        # Initialize and run the agent
        agent = NoteMetadataAgent()
        run_response = await agent.generate_metadata(request_data.note_content)
        
        # The parsed Pydantic model is in the 'content' attribute of the RunResponse.
        # Add a fallback to ensure the response is in the expected format.
        if not isinstance(run_response.content, NoteMetadata):
            error_msg = f"Agent returned unexpected content type: {type(run_response.content).__name__}"
            logger.error(error_msg)
            raise ValueError(error_msg)

        metadata = run_response.content

        # Get the string value from the note_type enum, whether it's an enum member or a raw string.
        note_type_value = metadata.note_type.value if isinstance(metadata.note_type, Enum) else metadata.note_type

        # Prepare the updates for the Convex function
        updates_payload = {
            "title": metadata.title,
            "tags": metadata.tags,
            "type": note_type_value,
            "titleGenerated": True,
            "typeGenerated": True,
            "content": request_data.note_content,
        }
        
        logger.debug(f"Calling 'update_note' toolkit function with payload: {updates_payload}")
        
        # Call the Convex toolkit function (upsert logic)
        result = await update_note(
            note_id=request_data.note_id if request_data.note_id else None,
            user_id=user_id,
            updates=updates_payload
        )
        
        logger.debug(f"Convex update_note result: {result}")
        
        if not result.get("success"):
            error_msg = result.get("error", "Failed to update or create note in database.")
            logger.error(f"Failed to update or create note {request_data.note_id} in Convex: {error_msg}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error_msg)

        # Use the noteId returned from Convex (handles both update and create)
        returned_note_id = result.get("noteId") or result.get("note_id")
        
        # Ensure we have a valid note_id
        if not returned_note_id:
            error_msg = f"Note operation succeeded but no note ID returned. Result: {result}"
            logger.error(error_msg)
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Note created but ID not returned")
        
        # Log the success
        logger.info(f"Successfully processed note {returned_note_id} for user {user_id}")
        
        return NoteMetadataResponse(
            success=True,
            note_id=returned_note_id,
            title=metadata.title,
            tags=metadata.tags,
            note_type=note_type_value,
        )
        
    except Exception as e:
        logger.error(f"Error generating metadata for note {request_data.note_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate metadata: {str(e)}"
        )

@router.get("/recent")
async def get_recent_notes_endpoint(
    request: Request,
    limit: int = Query(default=10, ge=1, le=50, description="Number of recent notes to retrieve")
):
    """
    Get recent notes for the authenticated user.
    
    This endpoint retrieves the most recent notes for the user, formatted for the Chrome extension.
    """
    # Get user_id from request state (set by auth middleware)
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )
    
    try:
        logger.info(f"Fetching {limit} recent notes for user {user_id}")
        
        # Get recent notes from Convex (already sorted by creation time, most recent first)
        result = await get_recent_notes(user_id, limit)
        
        if not result.get("success"):
            logger.error(f"Failed to fetch notes for user {user_id}: {result.get('error')}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to fetch notes: {result.get('error', 'Unknown error')}"
            )
        
        # Get the notes from the nested data structure (Convex response is wrapped in "data")
        convex_data = result.get("data", {})
        notes = convex_data.get("notes", [])
        limited_notes = notes  # Already limited by the function
        
        # Format notes for the extension
        formatted_notes = []
        for note in limited_notes:
            formatted_note = {
                "note_id": note.get("_id"),
                "title": note.get("title", "Untitled Note"),
                "content": note.get("content", ""),
                "note_type": note.get("type", "general"),
                "tags": note.get("tags", []),
                "_creationTime": note.get("_creationTime", 0),
                "platform": note.get("platform", "web"),
                "userId": note.get("userId", user_id)
            }
            formatted_notes.append(formatted_note)
        
        logger.info(f"Successfully retrieved {len(formatted_notes)} notes for user {user_id}")
        
        return {
            "success": True,
            "notes": formatted_notes,
            "total": len(formatted_notes),
            "limit": limit
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching recent notes for user {user_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch notes: {str(e)}"
        )

@router.get("/{note_id}")
async def get_note_by_id_endpoint(
    request: Request,
    note_id: str
):
    """
    Get a specific note by ID for the authenticated user.
    """
    # Get user_id from request state (set by auth middleware)
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )
    
    try:
        logger.info(f"Fetching note {note_id} for user {user_id}")
        
        # Get note from Convex
        result = await get_note_by_id(note_id, user_id)
        
        if not result.get("success"):
            if "not found" in result.get("error", "").lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Note not found"
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to fetch note: {result.get('error', 'Unknown error')}"
                )
        
        # Get the note from the nested data structure (Convex response is wrapped in "data")
        convex_data = result.get("data", {})
        note = convex_data.get("note")
        if not note:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Note not found"
            )
        
        # Format note for the extension
        formatted_note = {
            "note_id": note.get("_id"),
            "title": note.get("title", "Untitled Note"),
            "content": note.get("content", ""),
            "note_type": note.get("type", "general"),
            "tags": note.get("tags", []),
            "_creationTime": note.get("_creationTime", 0),
            "platform": note.get("platform", "web"),
            "userId": note.get("userId", user_id)
        }
        
        logger.info(f"Successfully retrieved note {note_id} for user {user_id}")
        
        return {
            "success": True,
            "note": formatted_note
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching note {note_id} for user {user_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch note: {str(e)}"
        )
