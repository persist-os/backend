"""
Crystal Migration System - Backend Routes

Ultra-simplified migration: just add content to the crystal dam and let it handle everything.
The dam will automatically:
1. Process content into shards when thresholds are met
2. Trigger crystal formation when enough shards exist
3. Create crystals from detected patterns

No manual formation triggers - prevents race conditions and duplicate crystals.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime, timedelta

from app.auth.auth_service import auth_service
from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content, add_note_content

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
    Ultra-simple migration: fetch recent user content and add it to the crystal dam.
    
    The crystal dam will automatically handle:
    - Shard generation (when content thresholds are met)
    - Crystal formation triggering (when enough shards exist)
    - All background processing
    
    Returns immediately after adding content - formation happens asynchronously.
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

        # Migration complete - crystal dam will handle everything asynchronously
        logger.info(f"✅ [SIMPLE MIGRATION] Completed for user {user_id}: {added_count} items added to crystal dam")
        logger.info(f"🔮 [SIMPLE MIGRATION] Crystal dam will automatically:")
        logger.info(f"  1. Process content into shards (when thresholds are met)")
        logger.info(f"  2. Trigger crystal formation (when enough shards exist)")
        logger.info(f"  3. Create crystals from patterns detected in shards")
        
        return MigrationResponse(
            success=True,
            items_added=added_count,
            shards_created=0,  # Will be created asynchronously by crystal dam
            crystals_created=0,  # Will be created asynchronously by formation pipeline
            message=f"Successfully added {added_count} items to crystal dam. Shard generation and crystal formation will happen automatically in the background."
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
    Add bulk content to crystal dam for migration.
    
    This endpoint:
    1. Takes user content items (conversations, notes)
    2. Adds them to the crystal dam using existing functions
    3. Returns immediately - dam handles all processing asynchronously
    
    Note: force_formation parameter is ignored - the dam automatically triggers
    formation when appropriate thresholds are met.
    
    This approach prevents race conditions and duplicate crystal creation.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        authenticated_user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        user_id = request.user_id
        content_items = request.content_items
        force_formation = request.force_formation
        
        # For system/internal services: allow acting on behalf of any user
        # System keys are identified by having userId starting with "system_" or "service_"
        is_system_key = authenticated_user_id and (
            authenticated_user_id.startswith("system_") or 
            authenticated_user_id.startswith("service_")
        )
        
        # Basic security check - user can only process their own content (unless system key)
        if not is_system_key and user_id != authenticated_user_id:
            raise HTTPException(
                status_code=403, 
                detail="Cannot process content for different user"
            )
        
        if is_system_key:
            logger.info(f"🔮 [MIGRATION] System service processing content for user {user_id}")
        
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
        
        # Note: force_formation parameter is ignored - crystal dam handles everything automatically
        if force_formation:
            logger.info(f"ℹ️ [MIGRATION] force_formation=True ignored - crystal dam will auto-trigger formation when ready")
        
        # Prepare response
        message_parts = [f"Added {added_count}/{len(content_items)} items to crystal dam"]
        message_parts.append("crystal dam will process automatically")
        if processing_errors:
            message_parts.append(f"{len(processing_errors)} errors")
            
        response = MigrationResponse(
            success=True,
            items_added=added_count,
            shards_created=0,  # Will be created asynchronously by crystal dam
            crystals_created=0,  # Will be created asynchronously by formation pipeline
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
        
        dam_stats = await crystal_dam.get_system_stats()
        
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
