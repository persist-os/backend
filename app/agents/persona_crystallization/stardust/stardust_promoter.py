"""
Stardust Promoter - Star Organism Birth System

Auto-promotes stardust into real projects (star organisms) with pre-filled fingerprints.
This is the core of spontaneous project emergence from accumulated user intelligence.

🌟 STARDUST → STAR ORGANISM TRANSFORMATION:
- Stardust: Embryonic potential detected from shards
- Promotion: Threshold-based (learned by MAB per user)
- Star Organism: Living project with intelligence and evolution

Part of the AI-Native Living Intelligence architecture - projects form like stars from stardust.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.convex_toolkit.api.chat_convex import create_conversation
from app.convex_toolkit.api.projects import add_content_to_project
from app.convex_toolkit.api.project_fingerprint import update_discovery_progress
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


async def create_project_from_stardust(user_id: str, stardust: Dict[str, Any]) -> Dict[str, Any]:
    """
    Auto-create project (star organism) from stardust.
    
    This transforms an emergent intelligence artifact (stardust) into a living project:
    1. Creates project with suggested name/description
    2. Creates fingerprint with pre-filled domain/complexity/time_horizon
    3. Links stardust's related notes and conversations to the project
    4. Updates stardust to mark it as promoted (transcendent stage)
    
    Args:
        user_id: User ID
        stardust: Stardust dict from stardust table
    
    Returns:
        Dict with structure:
        {
            "success": bool,
            "project_id": str,
            "fingerprint_id": str,
            "content_linked_count": int,
            "stardust_confidence": float,
            "error": Optional[str]
        }
    """
    try:
        stardust_name = stardust.get("name", "Unknown Stardust")
        logger.info(f"🌟→⭐ [STARDUST PROMOTION] Starting promotion of stardust '{stardust_name}' for user {sanitize_user_id_for_log(user_id)}")
        
        # Extract stardust metadata (with defaults)
        project_name = stardust.get("suggestedProjectName", stardust.get("name", "New Project"))
        project_description = stardust.get("suggestedProjectDescription", stardust.get("description", ""))
        
        # Step 1: Create project atomically with conversation, fingerprint, and cognitive field
        logger.info(f"📦 [STARDUST PROMOTION] Creating star organism project: '{project_name}'")
        create_result = await create_conversation(
            user_id=user_id,
            title=project_name,
            messages=[]
        )
        
        if not create_result.success:
            logger.error(f"❌ [STARDUST PROMOTION] Failed to create project: {create_result.error}")
            return {
                "success": False,
                "error": f"Failed to create project: {create_result.error or 'Unknown error'}"
            }
        
        # create_conversation returns { conversationId, projectId, fingerprintId, cognitiveFieldId }
        # Extract IDs from the atomic initialization result
        data = create_result.data if isinstance(create_result.data, dict) else {}
        if not data:
            logger.error(f"❌ [STARDUST PROMOTION] Invalid response format: {create_result}")
            return {
                "success": False,
                "error": "Failed to get IDs from conversation creation"
            }
        
        conversation_id = data.get('conversationId')
        project_id = data.get('projectId')
        fingerprint_id = data.get('fingerprintId')
        cognitive_field_id = data.get('cognitiveFieldId')
        
        if not project_id:
            logger.error(f"❌ [STARDUST PROMOTION] No projectId in response data")
            return {
                "success": False,
                "error": "Failed to get project ID from conversation"
            }
        
        logger.info(f"✅ [STARDUST PROMOTION] Star organism created: {project_id}")
        logger.info(f"✅ [STARDUST PROMOTION] Conversation: {conversation_id}, Fingerprint: {fingerprint_id}, Field: {cognitive_field_id}")
        
        # Note: Fingerprint is already created by initializeConversation
        # Pre-fill fingerprint with stardust's suggested metadata
        fields_to_update = {}
        
        if stardust.get("suggestedDomain"):
            fields_to_update["domain"] = stardust.get("suggestedDomain")
        if stardust.get("suggestedComplexity") is not None:
            fields_to_update["complexity"] = stardust.get("suggestedComplexity")
        if stardust.get("suggestedTimeHorizon"):
            fields_to_update["time_horizon"] = stardust.get("suggestedTimeHorizon")
        
        if fields_to_update and fingerprint_id:
            logger.info(f"🎨 [STARDUST PROMOTION] Pre-filling fingerprint fields: {list(fields_to_update.keys())}")
            await update_discovery_progress(
                project_id=project_id,
                fields_update=fields_to_update,
                trigger="stardust_promotion"
            )
        
        # Step 3: Link stardust's related content to the project
        content_linked = 0
        
        # Link notes
        related_note_ids = stardust.get("relatedNoteIds", [])
        if related_note_ids:
            logger.info(f"📝 [STARDUST PROMOTION] Linking {len(related_note_ids)} notes to project")
            for note_id in related_note_ids:
                try:
                    await add_content_to_project(
                        project_id=project_id,
                        user_id=user_id,
                        content_type="note",
                        content_id=note_id
                    )
                    content_linked += 1
                except Exception as e:
                    logger.warning(f"⚠️ [STARDUST PROMOTION] Failed to link note {note_id}: {str(e)}")
        
        # Link conversations
        related_conversation_ids = stardust.get("relatedConversationIds", [])
        if related_conversation_ids:
            logger.info(f"💬 [STARDUST PROMOTION] Linking {len(related_conversation_ids)} conversations to project")
            for conv_id in related_conversation_ids:
                try:
                    await add_content_to_project(
                        project_id=project_id,
                        user_id=user_id,
                        content_type="conversation",
                        content_id=conv_id
                    )
                    content_linked += 1
                except Exception as e:
                    logger.warning(f"⚠️ [STARDUST PROMOTION] Failed to link conversation {conv_id}: {str(e)}")
        
        logger.info(f"✅ [STARDUST PROMOTION] Linked {content_linked} pieces of content")
        
        # Step 4: Update stardust to mark it as promoted (transcendent stage)
        confidence_at_promotion = stardust.get("confidence", 0.5)
        stardust_id = stardust.get("_id")  # Convex document ID
        
        logger.info(f"🏷️ [STARDUST PROMOTION] Marking stardust as promoted (transcendent)")
        
        # Use entity system for promotion update
        from app.agents.persona_crystallization.entities.processor import EntityProcessor
        from app.models.entity_models import LifecycleStage
        
        entity_processor = EntityProcessor(entity_type="stardust")
        await entity_processor.storage.update(stardust_id, {
            "lifecycleStage": LifecycleStage.transcendent.value,
            "promoted": True,
            "promotedAt": datetime.now().timestamp(),
            "promotedToProjectId": project_id,
            "confidenceAtPromotion": confidence_at_promotion,
            "updatedAt": datetime.now().timestamp()
        })
        
        logger.info(f"🎉 [STARDUST PROMOTION] SUCCESS: Stardust '{stardust_name}' promoted to star organism '{project_name}'")
        logger.info(f"   - Project ID: {project_id}")
        logger.info(f"   - Fingerprint ID: {fingerprint_id}")
        logger.info(f"   - Content linked: {content_linked}")
        logger.info(f"   - Confidence at promotion: {confidence_at_promotion:.2f}")
        
        return {
            "success": True,
            "project_id": project_id,
            "fingerprint_id": fingerprint_id,
            "content_linked_count": content_linked,
            "stardust_confidence": confidence_at_promotion,
            "stardust_name": stardust_name,
            "project_name": project_name,
            "error": None
        }
        
    except Exception as e:
        stardust_name = stardust.get("name", "Unknown")
        logger.error(f"❌ [STARDUST PROMOTION] Exception promoting stardust '{stardust_name}': {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Exception during promotion: {str(e)}"
        }


def get_stardust_confidence_score(stardust: Dict[str, Any]) -> float:
    """
    Get numeric confidence score from stardust dict.
    
    Args:
        stardust: Stardust dict
    
    Returns:
        Numeric confidence score (0-1)
    """
    return stardust.get("confidence", 0.5)


async def can_promote_stardust(stardust: Dict[str, Any], threshold: float) -> bool:
    """
    Check if stardust is ready for promotion based on confidence threshold.
    
    Args:
        stardust: Stardust dict
        threshold: Minimum confidence score for promotion (learned by MAB)
    
    Returns:
        True if stardust confidence >= threshold and not already promoted
    """
    # Check if already promoted
    if stardust.get("promoted", False):
        return False
    
    # Check confidence threshold
    confidence = get_stardust_confidence_score(stardust)
    return confidence >= threshold


# Global promotion stats for monitoring
promotion_stats = {
    "total_promotions": 0,
    "successful_promotions": 0,
    "failed_promotions": 0,
    "last_promotion_time": None,
}


async def get_promotion_stats() -> Dict[str, Any]:
    """Get promotion statistics for monitoring."""
    return {
        **promotion_stats,
        "success_rate": (
            promotion_stats["successful_promotions"] / promotion_stats["total_promotions"]
            if promotion_stats["total_promotions"] > 0
            else 0.0
        )
    }

