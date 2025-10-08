"""
Project Seed Promoter

Auto-promotes project seeds into real projects with pre-filled fingerprints.
This is the core of spontaneous project emergence from accumulated user intelligence.

Part of the AI-Native Living Intelligence architecture - projects form like crystals.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.convex_toolkit.api.projects import create_project, add_content_to_project
from app.convex_toolkit.api.project_fingerprint import create_fingerprint, update_discovery_progress
from app.convex_toolkit.api.project_seeds import promote_seed
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def create_project_from_seed(user_id: str, seed: Dict[str, Any]) -> Dict[str, Any]:
    """
    Auto-create project from a project seed.
    
    This transforms an emergent intelligence artifact (seed) into a living project:
    1. Creates project with suggested name/description
    2. Creates fingerprint with pre-filled domain/complexity/time_horizon
    3. Links seed's related notes and conversations to the project
    4. Updates seed to mark it as promoted
    
    Args:
        user_id: User ID
        seed: Project seed dict from projectSeeds table
    
    Returns:
        Dict with structure:
        {
            "success": bool,
            "project_id": str,
            "fingerprint_id": str,
            "content_linked_count": int,
            "seed_confidence": float,
            "error": Optional[str]
        }
    """
    try:
        seed_name = seed.get("name", "Unknown Seed")
        logger.info(f"🌱→🌳 [SEED PROMOTION] Starting promotion of seed '{seed_name}' for user {user_id}")
        
        # Extract seed metadata (with defaults)
        project_name = seed.get("suggestedProjectName", seed.get("name", "New Project"))
        project_description = seed.get("suggestedProjectDescription", seed.get("description", ""))
        
        # Step 1: Create project with suggested name/description
        logger.info(f"📦 [SEED PROMOTION] Creating project: '{project_name}'")
        create_result = await create_project(
            user_id=user_id,
            name=project_name,
            description=project_description
        )
        
        if not create_result.get('success'):
            logger.error(f"❌ [SEED PROMOTION] Failed to create project: {create_result.get('error')}")
            return {
                "success": False,
                "error": f"Failed to create project: {create_result.get('error')}"
            }
        
        project_id = create_result['data']['project_id']
        logger.info(f"✅ [SEED PROMOTION] Project created: {project_id}")
        
        # Step 2: Create fingerprint with pre-filled metadata
        logger.info(f"🔍 [SEED PROMOTION] Creating fingerprint with seed intelligence")
        fingerprint_result = await create_fingerprint(
            project_id=project_id,
            user_id=user_id,
            name=f"{project_name} Intelligence",
            description=f"AI-discovered intelligence from project seed"
        )
        
        if not fingerprint_result.get('success'):
            logger.warning(f"⚠️ [SEED PROMOTION] Failed to create fingerprint: {fingerprint_result.get('error')}")
            fingerprint_id = None
        else:
            fingerprint_id = fingerprint_result['data']['fingerprint_id']
            logger.info(f"✅ [SEED PROMOTION] Fingerprint created: {fingerprint_id}")
            
            # Pre-fill fingerprint with seed's suggested metadata
            fields_to_update = {}
            
            if seed.get("suggestedDomain"):
                fields_to_update["domain"] = seed.get("suggestedDomain")
            if seed.get("suggestedComplexity") is not None:
                fields_to_update["complexity"] = seed.get("suggestedComplexity")
            if seed.get("suggestedTimeHorizon"):
                fields_to_update["time_horizon"] = seed.get("suggestedTimeHorizon")
            
            if fields_to_update:
                logger.info(f"🎨 [SEED PROMOTION] Pre-filling fingerprint fields: {list(fields_to_update.keys())}")
                await update_discovery_progress(
                    project_id=project_id,
                    fields_update=fields_to_update,
                    trigger="seed_promotion"
                )
        
        # Step 3: Link seed's related content to the project
        content_linked = 0
        
        # Link notes
        related_note_ids = seed.get("relatedNoteIds", [])
        if related_note_ids:
            logger.info(f"📝 [SEED PROMOTION] Linking {len(related_note_ids)} notes to project")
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
                    logger.warning(f"⚠️ [SEED PROMOTION] Failed to link note {note_id}: {str(e)}")
        
        # Link conversations
        related_conversation_ids = seed.get("relatedConversationIds", [])
        if related_conversation_ids:
            logger.info(f"💬 [SEED PROMOTION] Linking {len(related_conversation_ids)} conversations to project")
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
                    logger.warning(f"⚠️ [SEED PROMOTION] Failed to link conversation {conv_id}: {str(e)}")
        
        logger.info(f"✅ [SEED PROMOTION] Linked {content_linked} pieces of content")
        
        # Step 4: Update seed to mark it as promoted
        confidence_at_promotion = seed.get("confidence", 0.5)
        seed_id = seed.get("_id")  # Convex document ID
        
        logger.info(f"🏷️ [SEED PROMOTION] Marking seed as promoted")
        await promote_seed(
            seed_id=seed_id,
            project_id=project_id,
            confidence_at_promotion=confidence_at_promotion
        )
        
        logger.info(f"🎉 [SEED PROMOTION] SUCCESS: Seed '{seed_name}' promoted to project '{project_name}'")
        logger.info(f"   - Project ID: {project_id}")
        logger.info(f"   - Fingerprint ID: {fingerprint_id}")
        logger.info(f"   - Content linked: {content_linked}")
        logger.info(f"   - Confidence at promotion: {confidence_at_promotion:.2f}")
        
        return {
            "success": True,
            "project_id": project_id,
            "fingerprint_id": fingerprint_id,
            "content_linked_count": content_linked,
            "seed_confidence": confidence_at_promotion,
            "seed_name": seed_name,
            "project_name": project_name,
            "error": None
        }
        
    except Exception as e:
        seed_name = seed.get("name", "Unknown")
        logger.error(f"❌ [SEED PROMOTION] Exception promoting seed '{seed_name}': {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Exception during promotion: {str(e)}"
        }


def get_seed_confidence_score(seed: Dict[str, Any]) -> float:
    """
    Get numeric confidence score from seed dict.
    
    Args:
        seed: Project seed dict
    
    Returns:
        Numeric confidence score (0-1)
    """
    return seed.get("confidence", 0.5)


async def can_promote_seed(seed: Dict[str, Any], threshold: float) -> bool:
    """
    Check if a seed is ready for promotion based on confidence threshold.
    
    Args:
        seed: Project seed dict
        threshold: Minimum confidence score for promotion (learned by MAB)
    
    Returns:
        True if seed confidence >= threshold and not already promoted
    """
    # Check if already promoted
    if seed.get("promoted", False):
        return False
    
    # Check confidence threshold
    confidence = get_seed_confidence_score(seed)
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
