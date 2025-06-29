import logging
from fastapi import APIRouter, Depends, HTTPException, Request, status
from app.models.smart_note_models import NoteMetadataRequest, NoteMetadataResponse, NoteMetadata
from app.agents.smart_notes.metadata_agent import NoteMetadataAgent
from app.convex_toolkit.api.smart_note_convex import update_note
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
        
        if not result.get("success"):
            error_msg = result.get("error", "Failed to update or create note in database.")
            logger.error(f"Failed to update or create note {request_data.note_id} in Convex: {error_msg}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error_msg)

        # Use the noteId returned from Convex (handles both update and create)
        returned_note_id = None
        if result.get("note") and result["note"].get("_id"):
            returned_note_id = result["note"]["_id"]
        elif result.get("data") and result["data"].get("note") and result["data"]["note"].get("_id"):
            returned_note_id = result["data"]["note"]["_id"]
        elif result.get("noteId"):
            returned_note_id = result["noteId"]
        elif request_data.note_id:
            returned_note_id = request_data.note_id
        else:
            logger.error(f"No note_id found in Convex response: {result}")

        logger.info(f"Successfully upserted note {returned_note_id} with new metadata.")

        return NoteMetadataResponse(
            note_id=returned_note_id,
            title=metadata.title,
            tags=metadata.tags,
            note_type=note_type_value
        )

    except ValueError as e:
        logger.error(f"Error generating metadata for note {request_data.note_id}: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except Exception as e:
        logger.error(f"An unexpected error occurred while processing note {request_data.note_id}: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="An internal error occurred.")
