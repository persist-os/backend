"""
Project Seed Promoter

Auto-promotes project seeds into real projects with pre-filled fingerprints.
This is the core of spontaneous project emergence from accumulated user intelligence.

Part of the AI-Native Living Intelligence architecture - projects form like crystals.
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.models.crystal_models import Crystal
from app.convex_toolkit.api.projects import create_project, add_content_to_project
from app.convex_toolkit.api.project_fingerprint import create_fingerprint, update_discovery_progress
from app.convex_toolkit.api.crystal_convex import update_crystal
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


async def create_project_from_seed(user_id: str, seed: Crystal) -> Dict[str, Any]:
    """
    Auto-create project from a project seed crystal.
    
    This transforms an emergent intelligence artifact (seed) into a living project:
    1. Creates project with suggested name/description
    2. Creates fingerprint with pre-filled domain/complexity/time_horizon
    3. Links seed's related notes and conversations to the project
    4. Updates seed to mark it as promoted
    
    Args:
        user_id: User ID
        seed: Project seed crystal with suggested project metadata
    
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
        logger.info(f"🌱→🌳 [SEED PROMOTION] Starting promotion of seed '{seed.name}' for user {user_id}")
        
        # Extract seed metadata (with defaults)
        project_name = seed.suggested_project_name or seed.name
        project_description = seed.suggested_project_description or seed.core_insight
        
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
            
            if seed.suggested_domain:
                fields_to_update["domain"] = seed.suggested_domain
            if seed.suggested_complexity:
                fields_to_update["complexity"] = seed.suggested_complexity
            if seed.suggested_time_horizon:
                fields_to_update["time_horizon"] = seed.suggested_time_horizon
            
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
        if seed.related_note_ids:
            logger.info(f"📝 [SEED PROMOTION] Linking {len(seed.related_note_ids)} notes to project")
            for note_id in seed.related_note_ids:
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
        if seed.related_conversation_ids:
            logger.info(f"💬 [SEED PROMOTION] Linking {len(seed.related_conversation_ids)} conversations to project")
            for conv_id in seed.related_conversation_ids:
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
        now = datetime.now().timestamp()
        confidence_at_promotion = get_seed_confidence_score(seed)
        
        logger.info(f"🏷️ [SEED PROMOTION] Marking seed as promoted")
        await update_crystal(
            user_id=user_id,
            crystal_id=seed.crystal_id,
            updates={
                "auto_promoted": True,
                "promoted_to_project_id": project_id,
                "confidence_at_promotion": confidence_at_promotion,
                "updatedAt": now
            }
        )
        
        logger.info(f"🎉 [SEED PROMOTION] SUCCESS: Seed '{seed.name}' promoted to project '{project_name}'")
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
            "seed_name": seed.name,
            "project_name": project_name,
            "error": None
        }
        
    except Exception as e:
        logger.error(f"❌ [SEED PROMOTION] Exception promoting seed '{seed.name}': {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": f"Exception during promotion: {str(e)}"
        }


def get_seed_confidence_score(seed: Crystal) -> float:
    """
    Convert seed confidence_score (string) to numeric value.
    
    Maps crystal confidence levels to numeric scores:
    - developing: 0.3
    - moderate: 0.5
    - high: 0.7
    - very_high: 0.9
    
    Args:
        seed: Project seed crystal
    
    Returns:
        Numeric confidence score (0-1)
    """
    confidence_map = {
        "developing": 0.3,
        "moderate": 0.5,
        "high": 0.7,
        "very_high": 0.9,
    }
    
    confidence_str = seed.confidence_score or "moderate"
    return confidence_map.get(confidence_str, 0.5)


async def can_promote_seed(seed: Crystal, threshold: float) -> bool:
    """
    Check if a seed is ready for promotion based on confidence threshold.
    
    Args:
        seed: Project seed crystal
        threshold: Minimum confidence score for promotion (learned by MAB)
    
    Returns:
        True if seed confidence >= threshold and not already promoted
    """
    # Check if already promoted
    if getattr(seed, 'auto_promoted', False):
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
