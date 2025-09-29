"""
Crystal Migration System - Backend Routes

Leverages existing crystal dam infrastructure for one-time user content processing.
This approach is production-ready and minimal, using battle-tested crystal formation logic.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime

from app.auth.auth_service import auth_service
from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_chat_content, add_note_content
from app.agents.persona_crystallization.formation_orchestrator import formation_orchestrator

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

class MigrationResponse(BaseModel):
    """Response from migration processing."""
    success: bool
    items_added: int
    shards_created: int  # Estimated - actual creation handled by dam
    crystals_created: int
    message: str
    error: Optional[str] = None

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
