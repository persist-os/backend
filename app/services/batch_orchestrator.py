"""
Batch Intelligence Orchestrator

Orchestrates intelligence extraction across existing systems:
1. Fingerprint updater agent (existing)
2. Cognitive field layer executor (existing)

NOTE: Crystal Dam handles shard/stardust extraction.
This orchestrator uses EXISTING shards/stardust for cognitive field formation.
"""
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


async def orchestrate_batch_extraction(
    project_id: str,
    user_id: str,
    user_message: str,
    session_id: str
) -> Dict[str, Any]:
    """
    Orchestrate batch intelligence extraction across existing systems.
    
    Calls (in sequence):
    1. fingerprint_updater_agent.update_or_create_fingerprint()
    2. layer_executor with STAGGERED updates (0-1 layers per run)
       - Uses EXISTING shards/stardust from Crystal Dam
       - Gets shards specific to this conversation + project
    
    Args:
        project_id: Project ID for fingerprint and cognitive field filtering
        user_id: User ID for ownership
        user_message: Latest user message
        session_id: Conversation ID for shard filtering
    
    Returns:
        {
            "fingerprint_updated": bool,
            "cognitive_field_updated": bool,
            "field_id": Optional[str],
            "success": bool,
            "errors": List[str]
        }
    """
    logger.info(f"[BatchOrchestrator] Starting for project {project_id}, conversation {session_id}")
    
    errors = []
    result = {
        "fingerprint_updated": False,
        "cognitive_field_updated": False,
        "field_id": None,
        "success": False,
        "errors": []
    }
    
    try:
        # 1. Update fingerprint
        logger.info(f"[BatchOrchestrator] Step 1: Updating fingerprint...")
        fp_success = await _update_fingerprint(
            project_id=project_id,
            user_id=user_id,
            user_message=user_message,
            session_id=session_id
        )
        result["fingerprint_updated"] = fp_success
        
        if not fp_success:
            errors.append("Fingerprint update failed")
        
        # 2. Update cognitive field
        # Uses EXISTING shards from THIS conversation (Crystal Dam creates these)
        logger.info(f"[BatchOrchestrator] Step 2: Updating cognitive field...")
        cf_result = await _update_cognitive_field(
            user_id=user_id,
            project_id=project_id,
            conversation_id=session_id
        )
        result["cognitive_field_updated"] = cf_result.get("success", False)
        result["field_id"] = cf_result.get("field_id")
        
        if not result["cognitive_field_updated"]:
            errors.append(f"Cognitive field update failed: {cf_result.get('error', 'unknown')}")
        
        # Overall success if at least one step succeeded
        result["success"] = result["fingerprint_updated"] or result["cognitive_field_updated"]
        result["errors"] = errors
        
        logger.info(
            f"[BatchOrchestrator] Complete: "
            f"fp={result['fingerprint_updated']}, "
            f"cf={result['cognitive_field_updated']}, "
            f"field_id={result['field_id']}"
        )
        
        return result
        
    except Exception as e:
        logger.error(f"[BatchOrchestrator] Failed: {str(e)}", exc_info=True)
        result["success"] = False
        result["errors"] = [str(e)]
        return result


async def _update_fingerprint(
    project_id: str,
    user_id: str,
    user_message: str,
    session_id: str
) -> bool:
    """
    Update fingerprint using existing fingerprint_updater_agent.
    
    Uses:
    - fingerprint_updater_agent.update_or_create_fingerprint()
    """
    try:
        from app.agents.project_fingerprint.fingerprint_updater_agent import fingerprint_updater_agent
        
        success = await fingerprint_updater_agent.update_or_create_fingerprint(
            project_id=project_id,
            user_id=user_id,
            user_message=user_message,
            session_id=session_id
        )
        
        logger.info(f"[BatchOrchestrator] Fingerprint update: {'✅ success' if success else '❌ failed'}")
        return success
        
    except Exception as e:
        logger.error(f"[BatchOrchestrator] Fingerprint update error: {str(e)}", exc_info=True)
        return False


async def _update_cognitive_field(
    user_id: str,
    project_id: str,
    conversation_id: str
) -> Dict[str, Any]:
    """
    Update cognitive field using layer_executor.
    
    Uses EXISTING shards from this specific conversation (Crystal Dam creates these).
    layer_executor handles all layer logic internally.
    
    Returns:
        {
            "success": bool,
            "field_id": Optional[str],
            "error": Optional[str]
        }
    """
    try:
        from app.agents.cognitive_field_layered.layer_executor import LayerExecutor
        from app.agents.unified_intelligence.entity_factories import CognitiveFieldFactory
        from app.convex_toolkit.api.shard_convex import query_shard
        from app.convex_toolkit.api.stardust_convex import get_stardust
        from app.convex_toolkit.api.cognitive_convex import query_cognitive_field
        
        # Get EXISTING shards for this specific conversation (Crystal Dam creates these with conversationId)
        shards_response = await query_shard(
            user_id=user_id,
            filters={"conversationId": conversation_id},
            limit=100
        )
        
        if not shards_response or not shards_response.success:
            error_msg = shards_response.error if shards_response else "query_shard returned None"
            logger.warning(f"[BatchOrchestrator] Failed to get shards: {error_msg}")
            return {
                "success": False,
                "field_id": None,
                "error": f"Failed to get shard data: {error_msg}"
            }
        
        shards = shards_response.data if isinstance(shards_response.data, list) else []
        logger.info(f"[BatchOrchestrator] Found {len(shards)} shards for conversation {conversation_id}")
        
        if len(shards) < 10:
            logger.info(f"[BatchOrchestrator] Not enough shards for cognitive field ({len(shards)} < 10)")
            return {
                "success": False,
                "field_id": None,
                "error": f"Insufficient shards (need 10, have {len(shards)})"
            }
        
        # Get EXISTING stardust for this user (Crystal Dam creates these)
        stardust_response = await get_stardust(user_id, limit=50)
        stardust = stardust_response.data if (stardust_response and stardust_response.success) else []
        
        logger.info(f"[BatchOrchestrator] Using {len(shards)} shards, {len(stardust)} stardust")
        
        # Get existing cognitive field for this project (for staggered updates)
        existing_field = None
        cf_response = await query_cognitive_field(
            user_id=user_id,
            filters={"projectId": project_id},
            limit=1
        )
        if cf_response and cf_response.success and cf_response.data:
            existing_field = cf_response.data[0] if isinstance(cf_response.data, list) and len(cf_response.data) > 0 else None
        
        # Execute layer formation (layer_executor uses select_layers_to_update internally for staggered updates)
        layer_executor = LayerExecutor()
        formation_result = await layer_executor.execute_full_formation(
            user_id=user_id,
            shards=shards,
            stardust=stardust,
            existing_field=existing_field,  # For intelligent layer selection
            conversation_id=conversation_id,
            project_id=project_id
        )
        
        if not formation_result.success:
            logger.error(f"[BatchOrchestrator] Formation failed: {formation_result.errors_by_layer}")
            return {
                "success": False,
                "field_id": None,
                "error": f"Formation failed: {formation_result.errors_by_layer}"
            }
        
        # Save cognitive field to Convex
        shard_ids = [s.get("_id") for s in shards if s.get("_id")]
        stardust_ids = [s.get("_id") for s in stardust if s.get("_id")]
        
        factory_result = await CognitiveFieldFactory.create_from_layered_formation(
            user_id=user_id,
            formation_result=formation_result,
            source_shard_ids=shard_ids,
            source_stardust_ids=stardust_ids
        )
        
        if not factory_result.success:
            logger.error(f"[BatchOrchestrator] Save failed: {factory_result.error}")
            return {
                "success": False,
                "field_id": None,
                "error": f"Failed to save: {factory_result.error}"
            }
        
        field_id = factory_result.created_ids[0] if factory_result.created_ids else None
        logger.info(f"[BatchOrchestrator] ✅ Cognitive field saved: {field_id}")
        
        return {
            "success": True,
            "field_id": field_id,
            "error": None
        }
        
    except Exception as e:
        logger.error(f"[BatchOrchestrator] Cognitive field update error: {str(e)}", exc_info=True)
        return {
            "success": False,
            "field_id": None,
            "error": str(e)
        }

