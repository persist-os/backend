"""
Crystal Migration System - Backend Routes

Simplified migration that fetches content directly from Convex and processes it.
No more complex Convex action chains - just direct backend to Convex calls.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import logging
import asyncio
from datetime import datetime, timedelta

from app.auth.auth_service import auth_service
from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content, add_note_content
from app.agents.persona_crystallization.formation_orchestrator import formation_orchestrator
from app.convex_toolkit.api.crystal_convex import get_unprocessed_shards

router = APIRouter()
logger = logging.getLogger(__name__)

class ContentItem(BaseModel):
    """Individual content item for migration processing."""
    content: str = Field(..., min_length=1)
    source: str = Field(..., pattern="^(conversation|note)$")  
    source_id: str = Field(..., min_length=1)
    title: Optional[str] = None
    created_at: Optional[int] = None

class BulkContentRequest(BaseModel):
    """Request for bulk content addition to crystal dam."""
    user_id: str = Field(..., min_length=1)
    content_items: List[ContentItem] = Field(..., min_items=1, max_items=100)
    force_formation: bool = Field(default=True, description="Force crystal formation after processing")

class SimpleMigrationRequest(BaseModel):
    """Simple migration request - just needs user authentication."""
    pass  # User ID comes from authentication

class MigrationResponse(BaseModel):
    """Response from migration processing."""
    success: bool
    items_added: int
    shards_created: int  # Estimated - actual creation handled by dam
    crystals_created: int
    message: str
    error: Optional[str] = None

@router.post("/api/v1/migration/run", response_model=MigrationResponse)
async def run_simple_migration(
    request: SimpleMigrationRequest,
    http_request: Request
):
    """
    Simple migration: get user content from Convex and process it directly.
    No complex Convex action chains - just backend calling Convex directly.
    """
    try:
        # Authenticate and get user ID
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        logger.info(f"🔮 [SIMPLE MIGRATION] Starting migration for user: {user_id}")

        # Get recent content directly from Convex
        from app.convex_toolkit.api.chat_convex import get_user_conversations
        from app.convex_toolkit.api.smart_note_convex import get_notes_by_user
        from app.convex_toolkit.convex_response_handler import unwrap_convex_list, unwrap_convex_response
        
        # Get content from last 14 days
        cutoff_date = int((datetime.now() - timedelta(days=14)).timestamp() * 1000)
        
        # Fetch conversations and notes using proper response handling
        conversations_response = await get_user_conversations(user_id, limit=50)
        notes_response = await get_notes_by_user(user_id, limit=50)
        
        # Use the centralized response handler to extract data cleanly
        conversations = unwrap_convex_list(conversations_response, context="conversations")
        
        # Handle notes response which has a different structure
        notes_wrapped = unwrap_convex_response(notes_response, context="notes")
        if notes_wrapped.success and isinstance(notes_wrapped.data, dict):
            notes = notes_wrapped.data.get("notes", [])
        else:
            notes = []
        
        # Filter by date and prepare content
        recent_conversations = [c for c in conversations if isinstance(c, dict) and c.get("createdAt", 0) > cutoff_date]
        recent_notes = [n for n in notes if isinstance(n, dict) and n.get("createdAt", 0) > cutoff_date]
        
        logger.info(f"🔮 [SIMPLE MIGRATION] Found {len(recent_conversations)} conversations, {len(recent_notes)} notes")
        
        total_items = len(recent_conversations) + len(recent_notes)
        if total_items == 0:
            logger.info(f"🔮 [SIMPLE MIGRATION] No recent content to migrate for user {user_id}")
            return MigrationResponse(
                success=True,
                items_added=0,
                shards_created=0,
                crystals_created=0,
                message="No recent content to migrate"
            )
        
        # Process content through crystal dam
        added_count = 0
        
        # Add conversations
        for i, conv in enumerate(recent_conversations):
            try:
                # Extract conversation data - conversations have messages arrays
                conv_id = conv.get("_id") or conv.get("id", f"conv_{i}")
                messages = conv.get("messages", [])
                
                # Build content from all messages in the conversation
                conv_content_parts = []
                for msg in messages:
                    if isinstance(msg, dict):
                        # Try different message content fields
                        msg_content = msg.get("content") or msg.get("text") or msg.get("message", "")
                        if msg_content and msg_content.strip():
                            # Add role/sender info if available
                            sender = msg.get("role") or msg.get("sender") or "user"
                            conv_content_parts.append(f"[{sender}]: {msg_content}")
                
                conv_content = "\n\n".join(conv_content_parts)
                
                if not conv_content.strip():
                    logger.debug(f"Skipping empty conversation {conv_id} (no message content)")
                    continue
                
                success = await add_chat_content(
                    user_id=user_id,
                    content=conv_content,
                    conversation_id=conv_id,
                    metadata={"migration": True, "original_created_at": conv.get("createdAt")}
                )
                if success:
                    added_count += 1
                    logger.debug(f"Added conversation {conv_id} with {len(messages)} messages")
            except Exception as e:
                logger.warning(f"Failed to add conversation {i}: {str(e)}")
        
        # Add notes  
        for i, note in enumerate(recent_notes):
            try:
                # Validate note data
                note_title = note.get("title", "") or ""
                note_content = note.get("content", "") or note.get("text", "")
                note_id = note.get("_id") or note.get("id", f"note_{i}")
                
                # Combine title and content
                full_content = f"{note_title}\n\n{note_content}".strip()
                if not full_content:
                    logger.debug(f"Skipping empty note {note_id}")
                    continue
                
                success = await add_note_content(
                    user_id=user_id,
                    content=full_content,
                    note_id=note_id,
                    metadata={"migration": True, "original_created_at": note.get("createdAt")}
                )
                if success:
                    added_count += 1
                    logger.debug(f"Added note {note_id}")
            except Exception as e:
                logger.warning(f"Failed to add note {i}: {str(e)}")

        # Initialize tracking variables
        crystals_created = 0
        shard_count = 0
        
        # Check if content was actually added before attempting crystal formation
        if added_count == 0:
            logger.info(f"🔮 [SIMPLE MIGRATION] No content was successfully added, skipping crystal formation")
        else:
            # Wait a moment for shards to be processed by the crystal dam
            logger.info(f"🔮 [SIMPLE MIGRATION] Waiting for crystal dam to process {added_count} items...")
            await asyncio.sleep(2)  # Give crystal dam time to process items into shards
            
            # Verify shards exist before triggering formation
            shards_response = await get_unprocessed_shards(user_id, limit=100)
            shard_count = len(unwrap_convex_list(shards_response, context="verification_shards"))
            
            logger.info(f"🔮 [SIMPLE MIGRATION] Found {shard_count} shards after processing")
            
            # Force crystal formation only if shards exist
            if shard_count > 0:
                try:
                    logger.info(f"🔮 [SIMPLE MIGRATION] Triggering crystal formation for user {user_id} with {shard_count} shards")
                    formation_result = await formation_orchestrator.trigger_formation_directly(user_id)
                    
                    if isinstance(formation_result, dict) and formation_result.get("triggered", False):
                        crystals_created = formation_result.get("crystals_created", 1)
                        logger.info(f"🔮 [SIMPLE MIGRATION] Crystal formation successful: {crystals_created} crystals created")
                    else:
                        logger.info(f"🔮 [SIMPLE MIGRATION] Crystal formation not triggered: {formation_result}")
                except Exception as e:
                    logger.warning(f"🔮 [SIMPLE MIGRATION] Crystal formation failed: {str(e)}")
            else:
                logger.info(f"🔮 [SIMPLE MIGRATION] No shards available for crystal formation")
        
        logger.info(f"✅ [SIMPLE MIGRATION] Completed for user {user_id}: {added_count} items processed, {shard_count} shards, {crystals_created} crystals")
        
        # Calculate actual shards created
        actual_shards = shard_count
        
        return MigrationResponse(
            success=True,
            items_added=added_count,
            shards_created=actual_shards,
            crystals_created=crystals_created,
            message=f"Migrated {added_count} items successfully, created {actual_shards} shards and {crystals_created} crystals"
        )
        
    except Exception as e:
        logger.error(f"❌ [SIMPLE MIGRATION] Failed for user: {str(e)}")
        return MigrationResponse(
            success=False,
            items_added=0,
            shards_created=0,
            crystals_created=0,
            message="Migration failed",
            error=str(e)
        )


@router.post("/api/v1/migration/bulk-add-content", response_model=MigrationResponse)
async def bulk_add_content_for_migration(
    request: BulkContentRequest,
    http_request: Request
):
    """
    Leverage existing crystal dam system for migration content processing.
    
    This endpoint:
    1. Takes recent user content (conversations, notes)
    2. Adds them to the crystal dam using existing functions
    3. The dam automatically triggers shard generation when thresholds are met
    4. Optionally forces crystal formation to bypass normal thresholds
    
    This approach is production-ready because it uses the battle-tested crystal dam
    infrastructure with its sophisticated error handling, retry logic, and formation triggers.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        authenticated_user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_id = request.user_id
        content_items = request.content_items
        force_formation = request.force_formation
        
        # Basic security check - user can only process their own content
        if user_id != authenticated_user_id:
            raise HTTPException(
                status_code=403, 
                detail="Cannot process content for different user"
            )
        
        logger.info(f"🔮 [MIGRATION] Starting bulk content processing for user {user_id} with {len(content_items)} items")

        added_count = 0
        processing_errors = []
        
        # Add all content to the crystal dam - it will automatically process when thresholds are hit!
        for i, item in enumerate(content_items):
            try:
                if item.source == "conversation":
                    # Use existing add_chat_content function - leverages all the dam logic
                    success = await add_chat_content(
                        user_id=user_id,
                        content=item.content,
                        conversation_id=item.source_id,
                        metadata={
                            "migration": True,
                            "title": item.title,
                            "original_created_at": item.created_at,
                            "migration_timestamp": int(datetime.now().timestamp() * 1000)
                        }
                    )
                elif item.source == "note":
                    # Use existing add_note_content function - leverages all the dam logic
                    success = await add_note_content(
                        user_id=user_id,
                        content=item.content,
                        note_id=item.source_id,
                        metadata={
                            "migration": True,
                            "title": item.title,
                            "original_created_at": item.created_at,
                            "migration_timestamp": int(datetime.now().timestamp() * 1000)
                        }
                    )
                else:
                    logger.warning(f"⚠️ [MIGRATION] Unknown source type: {item.source}")
                    continue
                
                if success:
                    added_count += 1
                    logger.debug(f"✅ [MIGRATION] Added item {i+1}/{len(content_items)} to dam for user {user_id}")
                else:
                    processing_errors.append(f"Item {i+1} rejected (content too short or invalid)")
                    logger.warning(f"⚠️ [MIGRATION] Item {i+1} rejected for user {user_id}")
                    
            except Exception as item_error:
                processing_errors.append(f"Item {i+1} failed: {str(item_error)}")
                logger.error(f"❌ [MIGRATION] Error processing item {i+1} for user {user_id}: {str(item_error)}")
                continue
        
        logger.info(f"📊 [MIGRATION] Added {added_count}/{len(content_items)} items to crystal dam for user {user_id}")
        
        # Force crystal formation if requested (bypass normal dam thresholds)
        crystals_created = 0
        if force_formation and added_count > 0:
            try:
                logger.info(f"🔮 [MIGRATION] Forcing crystal formation for user {user_id}")
                formation_result = await formation_orchestrator.trigger_formation_directly(user_id)
                
                if formation_result.get("triggered", False):
                    crystals_created = 1  # At least one formation was triggered
                    logger.info(f"✅ [MIGRATION] Crystal formation triggered for user {user_id}")
                else:
                    logger.info(f"ℹ️ [MIGRATION] Crystal formation not triggered for user {user_id}: {formation_result.get('reason', 'unknown')}")
                    
            except Exception as formation_error:
                logger.error(f"❌ [MIGRATION] Crystal formation failed for user {user_id}: {str(formation_error)}")
                # Don't fail the entire migration if crystal formation fails
                processing_errors.append(f"Crystal formation failed: {str(formation_error)}")
        
        # Prepare response
        message_parts = [f"Added {added_count}/{len(content_items)} items to crystal dam"]
        if crystals_created > 0:
            message_parts.append(f"{crystals_created} crystal formation(s) triggered")
        if processing_errors:
            message_parts.append(f"{len(processing_errors)} errors")
            
        response = MigrationResponse(
            success=True,
            items_added=added_count,
            shards_created=added_count,  # Estimated - dam will create these automatically
            crystals_created=crystals_created,
            message=", ".join(message_parts)
        )
        
        if processing_errors:
            logger.warning(f"⚠️ [MIGRATION] Migration completed with errors for user {user_id}: {processing_errors}")
            response.error = f"Some items failed: {'; '.join(processing_errors[:3])}{'...' if len(processing_errors) > 3 else ''}"
        
        logger.info(f"✅ [MIGRATION] Bulk content processing completed for user {user_id}: {response.message}")
        return response

    except Exception as e:
        error_msg = f"Migration processing failed: {str(e)}"
        logger.error(f"❌ [MIGRATION] {error_msg} for user {getattr(request, 'user_id', 'unknown')}")
        
        return MigrationResponse(
            success=False,
            items_added=0,
            shards_created=0,
            crystals_created=0,
            message="Migration failed",
            error=error_msg
        )

@router.get("/api/v1/migration/status")
async def get_migration_system_status(
    http_request: Request
):
    """Get migration system status for monitoring."""
    try:
        # Authenticate the request
        await auth_service.authenticate_request(http_request)
        
        # Check if crystal dam is available
        from app.agents.persona_crystallization.crystal_dam.crystal_dam_service import crystal_dam
        
        dam_stats = crystal_dam.get_system_stats()
        
        return {
            "success": True,
            "migration_system_available": True,
            "crystal_dam_active": True,
            "dam_stats": {
                "active_dams": dam_stats.get("active_dams", 0),
                "total_processed": dam_stats.get("total_processed", 0),
                "config": dam_stats.get("config", {})
            },
            "message": "Migration system operational"
        }
    except Exception as e:
        logger.error(f"❌ [MIGRATION] Status check failed: {str(e)}")
        return {
            "success": False,
            "migration_system_available": False,
            "error": str(e),
            "message": "Migration system status check failed"
        }
