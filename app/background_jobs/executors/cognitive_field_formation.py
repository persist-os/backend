"""
Cognitive Field Formation Executor - Uses Unified Intelligence System

Forms cognitive fields from content using the unified system.
Replaces crystal formation with dynamic cognitive field processing.
"""

import logging
from typing import Dict, Any, List

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType
from app.config import CONVEX_HTTP_URL
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


def _convex_configured() -> bool:
    """Ensure Convex connectivity is configured before running expensive work."""
    if CONVEX_HTTP_URL:
        return True

    logger.error(
        "[EXECUTOR:COGNITIVE_FIELD] CONVEX_HTTP_URL is not configured; skipping formation job"
    )
    return False


def select_layers_to_update(
    cognitive_field: Dict[str, Any],
    shards: List[Dict[str, Any]],
    stardust: List[Dict[str, Any]],
    force_all: bool = False
) -> List[int]:
    """
    Intelligently select which layers need updating.
    
    PHILOSOPHY: Quality over speed. Update 0-1 layers per run.
    
    Args:
        cognitive_field: Current cognitive field state (or None for new field)
        shards: Available shards for this conversation
        stardust: Available stardust for this conversation
        force_all: Force all layers to update (admin override)
    
    Returns:
        List of layer numbers to update (usually 0-1)
    """
    if force_all:
        return [1, 2, 3, 4, 5]
    
    layers_to_update = []
    
    # New cognitive field - start with Layer 1 only
    # LOOSENED: No shard requirement - allow formation even with 0 shards
    if not cognitive_field or not cognitive_field.get("coreField"):
        logger.info(f"[LAYER_SELECTION] New field → Layer 1 (have {len(shards)} shards)")
        return [1]
    
    # Check Layer 1: New shards since last update?
    core_field = cognitive_field.get("coreField", {})
    last_processed = core_field.get("lastProcessed", 0)
    new_shards = [s for s in shards if s.get("extraction_timestamp", 0) > last_processed]
    
    if len(new_shards) >= 5:  # Threshold for Layer 1 update
        logger.info(f"[LAYER_SELECTION] {len(new_shards)} new shards → Layer 1 update")
        return [1]
    
    # Check Layer 2: Layer 1 stable?
    # LOOSENED: No shard requirement - proceed if Layer 1 exists
    if not cognitive_field.get("semanticMetadata"):
        logger.info(f"[LAYER_SELECTION] Layer 1 exists, no Layer 2 → Layer 2 update")
        return [2]
    
    # Check Layer 3: Layer 2 complete?
    if cognitive_field.get("semanticMetadata") and not cognitive_field.get("transparencyLayer"):
        logger.info(f"[LAYER_SELECTION] Layer 2 exists, no Layer 3 → Layer 3 update")
        return [3]
    
    # Check Layer 4: Layer 3 complete + significant evolution?
    if cognitive_field.get("transparencyLayer") and not cognitive_field.get("crossDomainLayer"):
        logger.info(f"[LAYER_SELECTION] Layer 3 exists, no Layer 4 → Layer 4 update")
        return [4]
    
    # Check Layer 5: Sufficient widget/feedback data?
    # TODO: Check widget_executions and user_feedback counts when available
    if cognitive_field.get("crossDomainLayer") and not cognitive_field.get("userPreferences"):
        # For now, create default Layer 5 after Layer 4
        logger.info(f"[LAYER_SELECTION] Layer 4 exists, no Layer 5 → Layer 5 update")
        return [5]
    
    # All layers exist - check for significant changes
    # For now, conservative: don't update unless explicitly triggered
    logger.info(f"[LAYER_SELECTION] All layers exist, no significant changes → No updates")
    return []


@register_executor(JobType.COGNITIVE_FIELD_FORMATION)
async def execute_cognitive_field_formation(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute cognitive field formation using layered, minimal, or unified approach.
    
    Args:
        user_id: User ID
        payload: {
            content: str,
            source_type: str,
            force_formation: bool,
            max_fields: int,
            use_layered: bool (default: False),
            use_minimal: bool (default: True)
        }
    
    Returns:
        {fields_created: int, field_ids: list, success: bool}
    """
    content = payload.get("content", "")
    source_type = payload.get("source_type", "chat")
    force_formation = payload.get("force_formation", False)
    max_fields = payload.get("max_fields", 10)
    use_layered = payload.get("use_layered", True)
    use_minimal = payload.get("use_minimal", False)
    
    user_hash = sanitize_user_id_for_log(user_id)
    logger.info(f"[EXECUTOR:COGNITIVE_FIELD] Forming cognitive fields for user {user_hash} (minimal={use_minimal})")

    if not _convex_configured():
        return {
            "fields_created": 0,
            "field_ids": [],
            "success": False,
            "error": "convex_not_configured"
        }
    
    try:
        if use_layered:
            # Use four-layer optimized approach
            logger.info(f"[EXECUTOR:COGNITIVE_FIELD] Using layered formation for user {user_hash}")
            
            from app.agents.cognitive_field_layered.layer_executor import layer_executor
            from app.agents.unified_intelligence.entity_factories import CognitiveFieldFactory
            from app.convex_toolkit.api.shard_convex import get_shards
            from app.convex_toolkit.api.stardust_convex import get_stardust
            
            # Fetch shards and stardust
            shards_response = await get_shards(user_id, limit=100)
            if not shards_response:
                logger.error(f"[EXECUTOR:COGNITIVE_FIELD] ❌ get_shards returned None for user {user_hash}", exc_info=True)
                return {
                    "fields_created": 0,
                    "field_ids": [],
                    "success": False,
                    "error": "Failed to fetch shards - null response"
                }
            
            stardust_response = await get_stardust(user_id, limit=50)
            if not stardust_response or not stardust_response.success:
                logger.error(f"[EXECUTOR:COGNITIVE_FIELD] ❌ get_stardust failed for user {user_hash}: {stardust_response.error if stardust_response else 'None'}", exc_info=True)
                return {
                    "fields_created": 0,
                    "field_ids": [],
                    "success": False,
                    "error": "Failed to fetch stardust - null response"
                }
            
            # Handle different response types:
            # get_shards returns StandardConvexResponse object
            # get_stardust returns plain dict {"success": bool, "data": list}
            shards_success = shards_response.success if hasattr(shards_response, 'success') else shards_response.get("success", False)
            stardust_success = stardust_response.success if hasattr(stardust_response, 'success') else stardust_response.get("success", False)
            
            if not shards_success or not stardust_success:
                shards_error = shards_response.error if hasattr(shards_response, 'error') else shards_response.get("error")
                stardust_error = stardust_response.error if hasattr(stardust_response, 'error') else stardust_response.get("error")
                error_msg = shards_error or stardust_error or "Failed to fetch data"
                logger.error(f"[EXECUTOR:COGNITIVE_FIELD] ❌ Failed to fetch data for user {user_hash}: {error_msg}", exc_info=True)
                return {
                    "fields_created": 0,
                    "field_ids": [],
                    "success": False,
                    "error": error_msg
                }
            
            # Extract data - both now return StandardConvexResponse
            shards_data = shards_response.data if shards_response.success else []
            stardust_data = stardust_response.data if stardust_response.success else []
            
            # Validate data types
            shards = shards_data if isinstance(shards_data, list) else []
            stardust = stardust_data if isinstance(stardust_data, list) else []
            
            # TODO: Use select_layers_to_update() for intelligent layer selection
            # For now, execute all 5 layers (full formation)
            # Future: Query existing cognitive field, determine which layers need updates
            # Note: This executor doesn't have conversation/project context, so pass None
            # The layer executor will use shards/stardust if available, or fetch messages/A2A/fingerprint if IDs provided
            formation_result = await layer_executor.execute_full_formation(
                user_id=user_id,
                shards=shards,
                stardust=stardust,
                conversation_id=payload.get("conversation_id"),  # Optional from payload
                project_id=payload.get("project_id")  # Optional from payload
            )
            
            if formation_result.success:
                # Convert to cognitive field and save
                shard_ids = [s.get("_id") for s in shards if s.get("_id")]
                stardust_ids = [s.get("_id") for s in stardust if s.get("_id")]
                
                factory_result = await CognitiveFieldFactory.create_from_layered_formation(
                    user_id=user_id,
                    formation_result=formation_result,
                    source_shard_ids=shard_ids,
                    source_stardust_ids=stardust_ids
                )
                
                if factory_result.success:
                    logger.info(f"[EXECUTOR:COGNITIVE_FIELD] ✅ Created {len(factory_result.created_ids)} fields via layered approach")
                    return {
                        "fields_created": len(factory_result.created_ids),
                        "field_ids": factory_result.created_ids,
                        "success": True,
                        "formation_time": formation_result.processing_time_seconds
                    }
                else:
                    logger.error(f"[EXECUTOR:COGNITIVE_FIELD] ❌ Factory failed for user {user_hash}: {factory_result.error}", exc_info=True)
                    return {
                        "fields_created": 0,
                        "field_ids": [],
                        "success": False,
                        "error": factory_result.error
                    }
            else:
                logger.error(f"[EXECUTOR:COGNITIVE_FIELD] ❌ Layered formation failed for user {user_hash}", exc_info=True)
                return {
                    "fields_created": 0,
                    "field_ids": [],
                    "success": False,
                    "error": formation_result.errors_by_layer
                }
        
        elif use_minimal:
            # Use minimal approach (revolutionary pattern)
            from app.agents.unified_intelligence.intelligence_agent import intelligence_agent
            
            result = await intelligence_agent.process_content_minimal(
                user_id=user_id,
                content=content
            )
            
            if result.success:
                field_ids = [e["_id"] for e in result.entities]
                logger.info(f"[EXECUTOR:COGNITIVE_FIELD] ✅ Created {len(field_ids)} fields via minimal approach")
                return {
                    "fields_created": len(field_ids),
                    "field_ids": field_ids,
                    "success": True
                }
            else:
                logger.error(f"[EXECUTOR:COGNITIVE_FIELD] ❌ Minimal approach failed: {result.error}")
                return {
                    "fields_created": 0,
                    "field_ids": [],
                    "success": False,
                    "error": result.error
                }
        else:
            # Use unified system (legacy approach)
            from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence
            
            results = await process_intelligence(
                user_id=user_id,
                content=content,
                entity_types=["cognitive_field"],
                source_type=source_type,
                force_formation=force_formation,
                max_fields=max_fields
            )
            
            fields = results.get("cognitive_field", [])
            field_ids = [field.get("_id") for field in fields if field.get("_id")]
            
            logger.info(f"[EXECUTOR:COGNITIVE_FIELD] Created {len(field_ids)} cognitive fields for user {user_hash}")
            
            return {
                "fields_created": len(field_ids),
                "field_ids": field_ids,
                "success": True
            }
        
    except Exception as e:
        logger.error(f"[EXECUTOR:COGNITIVE_FIELD] Cognitive field formation failed: {e}", exc_info=True)
        return {
            "fields_created": 0,
            "field_ids": [],
            "success": False,
            "error": str(e)
        }


@register_hook(JobType.COGNITIVE_FIELD_FORMATION)
async def cognitive_field_formation_hook(user_id: str, result: Dict[str, Any]):
    """
    After cognitive field formation: Trigger stardust promotion.
    Intelligence analysis is now handled by the unified intelligence system.
    """
    logger.info(
        f"[HOOK:COGNITIVE_FIELD] Formation complete for user {user_id}, "
        f"created {result.get('fields_created', 0)} cognitive fields"
    )
    
    # Trigger stardust promotion
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        stardust_job_id = await trigger_background_job(
            job_type=JobType.STARDUST_PROMOTION,
            user_id=user_id,
            payload={"trigger_source": "cognitive_field_formation"},
            priority=JobPriority.NORMAL
        )
        
        if stardust_job_id:
            logger.info(f"[HOOK:COGNITIVE_FIELD] Enqueued stardust promotion job {stardust_job_id}")
            
    except Exception as e:
        logger.error(f"[HOOK:COGNITIVE_FIELD] Failed to trigger stardust promotion: {e}", exc_info=True)
