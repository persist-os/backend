import logging
from fastapi import APIRouter, HTTPException, Request, status, Query
from app.models.smart_note_models import NoteMetadataRequest, NoteMetadataResponse
from app.agents.smart_notes.note_processor import smart_note_processor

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
    Generate and save note metadata.
    
    This endpoint orchestrates the process of enriching a smart note by generating
    metadata and persisting it to the database.
    """
    # Get user_id from request state (set by auth middleware)
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )
    
    return await smart_note_processor.generate_and_save_metadata(user_id, request_data)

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
    
    return await smart_note_processor.get_recent_notes(user_id, limit)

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
    
    return await smart_note_processor.get_note_by_id(user_id, note_id)
