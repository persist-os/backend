import asyncio
import logging
from typing import List, Optional, Dict, Any
from enum import Enum
from fastapi import HTTPException, status

from app.models.smart_note_models import NoteMetadataRequest, NoteMetadataResponse, NoteMetadata
from app.agents.smart_notes.metadata_agent import NoteMetadataAgent
from app.convex_toolkit.api.smart_note_convex import update_note, get_notes_by_user, get_note_by_id, get_recent_notes
from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_note_content
from app.utility.log_sanitizer import sanitize_user_id_for_log

# Configure logging
logger = logging.getLogger(__name__)


class SmartNoteProcessor:
    """
    Business logic processor for smart note operations.
    Handles all the complex logic for note metadata generation, retrieval, and management.
    """

    def __init__(self):
        """Initialize the SmartNoteProcessor."""
        self.metadata_agent = NoteMetadataAgent()

    async def generate_and_save_metadata(self, user_id: str, request_data: NoteMetadataRequest) -> NoteMetadataResponse:
        """
        Generate metadata for a note and save it to the database.
        
        Args:
            user_id: The authenticated user's ID
            request_data: The note metadata request containing note content and optional note_id
            
        Returns:
            NoteMetadataResponse: The generated metadata and note information
            
        Raises:
            HTTPException: If there's an error during processing
        """
        try:
            # Generate metadata using the AI agent (with user context)
            metadata = await self.metadata_agent.generate_metadata(request_data.note_content, user_id)
            
            # Validate the response format
            if not isinstance(metadata, NoteMetadata):
                error_msg = f"Agent returned unexpected content type: {type(metadata).__name__}"
                logger.error(error_msg)
                raise ValueError(error_msg)

            # Extract note type value (handle both enum and string)
            note_type_value = metadata.note_type.value if isinstance(metadata.note_type, Enum) else metadata.note_type

            # Prepare updates for Convex
            updates_payload = {
                "title": metadata.title,
                "tags": metadata.tags,
                "type": note_type_value,
                "titleGenerated": True,
                "typeGenerated": True,
                "content": request_data.note_content,
            }
            
            logger.debug(f"Calling 'update_note' toolkit function with payload: {updates_payload}")
            
            # Update/create note in Convex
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

            # Extract note ID from result
            returned_note_id = result.get("noteId") or result.get("note_id")
            
            if not returned_note_id:
                error_msg = f"Note operation succeeded but no note ID returned. Result: {result}"
                logger.error(error_msg)
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Note created but ID not returned")
            
            logger.info(f"Successfully processed note {returned_note_id} for user {sanitize_user_id_for_log(user_id)}")
            
            # Activity tracking is handled by Convex incrementActivity mutation
            # MAB-based triggering happens after crystal formation (not here)
            # This keeps the note processor fast and focused on its core task
            
            # Extract context from the note for crystal dam
            project_id = None
            widget_id = None
            if result.get("note"):
                note_data = result["note"]
                project_id = note_data.get("projectId")
                widget_id = note_data.get("widgetId")
                logger.debug(f"Note context extracted: projectId={project_id}, widgetId={widget_id}")
            
            # Add the note content to the crystal dam with context (fire-and-forget to avoid blocking)
            try:
                async def _add_to_crystal_dam():
                    """Background task to add note to crystal dam without blocking response."""
                    try:
                        await add_note_content(
                            user_id, 
                            request_data.note_content, 
                            returned_note_id,
                            project_id=project_id,
                            widget_id=widget_id
                        )
                        logger.info(f"✅ [NOTE PROCESSOR] Crystal dam task completed for note {returned_note_id}")
                    except Exception as dam_error:
                        logger.warning(f"⚠️ [NOTE PROCESSOR] Crystal dam task failed for note {returned_note_id}: {dam_error}")
                
                from app.utility.async_task_manager import safe_create_task
                safe_create_task(
                    _add_to_crystal_dam(),
                    task_name="crystal_dam_add",
                    logger_instance=logger
                )
                logger.info(f"🚀 [NOTE PROCESSOR] Crystal dam task created (non-blocking) for note {returned_note_id}")
            except Exception as e:
                logger.warning(f"⚠️ [NOTE PROCESSOR] Failed to create crystal dam task for note {returned_note_id}: {e}")
                # Don't fail the request if crystal dam task creation fails
            
            # Generate embedding for the note (fire-and-forget to avoid blocking)
            try:
                from app.agents.shared_services.embedding_service import generate_content_embedding
                
                logger.info(f"🚀 [NOTE PROCESSOR] Triggering embedding generation for note {returned_note_id}")
                logger.info(f"   📄 Title: {metadata.title}")
                logger.info(f"   📝 Content length: {len(request_data.note_content)} chars")
                logger.info(f"   👤 User: {sanitize_user_id_for_log(user_id)}")
                
                # Ensure title is not empty for embedding validation
                embedding_title = metadata.title if metadata.title and metadata.title.strip() else f"Note: {returned_note_id[:8]}"
                
                safe_create_task(
                    generate_content_embedding(
                        user_id=user_id,
                        content_id=returned_note_id,  # Use raw Convex ID without prefix
                        content_type="note",
                        title=embedding_title,
                        content=request_data.note_content,
                        store_in_db=True
                    ),
                    task_name="embedding_generation_note",
                    logger_instance=logger
                )
                logger.info(f"✅ [NOTE PROCESSOR] Successfully triggered embedding task for note {returned_note_id}")
            except Exception as embed_error:
                logger.warning(f"⚠️  [NOTE PROCESSOR] Failed to trigger embedding generation for note {returned_note_id}: {embed_error}")
                # Don't fail the request if embedding fails
            
            return NoteMetadataResponse(
                success=True,
                note_id=returned_note_id,
                title=metadata.title,
                tags=metadata.tags,
                note_type=note_type_value,
            )
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error generating metadata for note {request_data.note_id}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to generate metadata: {str(e)}"
            )

    async def get_recent_notes(self, user_id: str, limit: int = 10) -> Dict[str, Any]:
        """
        Retrieve recent notes for a user.
        
        Args:
            user_id: The authenticated user's ID
            limit: Maximum number of notes to retrieve (1-50)
            
        Returns:
            Dict containing the formatted notes and metadata
            
        Raises:
            HTTPException: If there's an error during retrieval
        """
        try:
            logger.info(f"Fetching {limit} recent notes for user {sanitize_user_id_for_log(user_id)}")
            
            # Get recent notes from Convex
            result = await get_recent_notes(user_id, limit)
            
            if not result.get("success"):
                logger.error(f"Failed to fetch notes for user {sanitize_user_id_for_log(user_id)}: {result.get('error')}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to fetch notes: {result.get('error', 'Unknown error')}"
                )
            
            # Extract notes from Convex response
            convex_data = result.get("data", {})
            notes = convex_data.get("notes", [])
            
            # Format notes for the extension
            formatted_notes = []
            for note in notes:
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
            
            logger.info(f"Successfully retrieved {len(formatted_notes)} notes for user {sanitize_user_id_for_log(user_id)}")
            
            return {
                "success": True,
                "notes": formatted_notes,
                "total": len(formatted_notes),
                "limit": limit
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error fetching recent notes for user {sanitize_user_id_for_log(user_id)}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to fetch notes: {str(e)}"
            )

    async def get_note_by_id(self, user_id: str, note_id: str) -> Dict[str, Any]:
        """
        Retrieve a specific note by ID for a user.
        
        Args:
            user_id: The authenticated user's ID
            note_id: The ID of the note to retrieve
            
        Returns:
            Dict containing the formatted note
            
        Raises:
            HTTPException: If there's an error during retrieval or note not found
        """
        try:
            logger.info(f"Fetching note {note_id} for user {sanitize_user_id_for_log(user_id)}")
            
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
            
            # Extract note from Convex response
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
            
            logger.info(f"Successfully retrieved note {note_id} for user {sanitize_user_id_for_log(user_id)}")
            
            return {
                "success": True,
                "note": formatted_note
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error fetching note {note_id} for user {sanitize_user_id_for_log(user_id)}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to fetch note: {str(e)}"
            )


# Create a singleton instance for use across the application
smart_note_processor = SmartNoteProcessor()
