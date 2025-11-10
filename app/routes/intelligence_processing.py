"""
Intelligence Processing API - Single Entry Point

Provides a single API endpoint that orchestrates all intelligence processing
through background jobs. No blocking operations.
"""

import logging
from typing import Dict, List, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.agents.unified_intelligence.intelligence_orchestrator import orchestrate_intelligence_processing
from app.agents.unified_intelligence.intelligence_configs import get_all_entity_types
from app.auth.api_keys.validation_utility import validate_api_key_with_cache
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)

router = APIRouter()


class IntelligenceRequest(BaseModel):
    """Request model for intelligence processing."""
    user_id: str
    content: str
    entity_types: List[str] = ["shard", "crystal", "stardust"]
    source_type: str = "chat"
    enable_formation_check: bool = True
    enable_stardust_extraction: bool = True
    force_formation: bool = False
    max_crystals: int = 10
    max_stardust: int = 5
    use_intelligent_detection: bool = True
    chaos_level: str = "medium"
    max_chaos: int = 3


class IntelligenceResponse(BaseModel):
    """Response model for intelligence processing."""
    success: bool
    job_ids: List[str]
    message: str
    entity_types_processed: List[str]
    error: Optional[str] = None


@router.post("/api/v1/intelligence/process", response_model=IntelligenceResponse)
async def process_intelligence_endpoint(request: IntelligenceRequest) -> IntelligenceResponse:
    """
    Process content and create/evolve intelligence entities.
    
    This is the single entry point for all intelligence processing.
    All processing happens in background jobs - no blocking operations.
    
    Args:
        request: Intelligence processing request
        
    Returns:
        Response with triggered job IDs
    """
    logger.info(f"[API:INTELLIGENCE] Processing request for user {sanitize_user_id_for_log(request.user_id)}")
    
    try:
        # Validate entity types
        valid_entity_types = [t for t in request.entity_types if t in get_all_entity_types()]
        if not valid_entity_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid entity types. Supported: {get_all_entity_types()}"
            )
        
        # Orchestrate intelligence processing
        result = await orchestrate_intelligence_processing(
            user_id=request.user_id,
            content=request.content,
            entity_types=valid_entity_types,
            source_type=request.source_type,
            enable_formation_check=request.enable_formation_check,
            enable_stardust_extraction=request.enable_stardust_extraction,
            force_formation=request.force_formation,
            max_crystals=request.max_crystals,
            max_stardust=request.max_stardust,
            use_intelligent_detection=request.use_intelligent_detection,
            chaos_level=request.chaos_level,
            max_chaos=request.max_chaos
        )
        
        if result.success:
            logger.info(
                f"[API:INTELLIGENCE] Successfully triggered {len(result.triggered_jobs)} jobs "
                f"for user {sanitize_user_id_for_log(request.user_id)}"
            )
            
            return IntelligenceResponse(
                success=True,
                job_ids=result.triggered_jobs,
                message=f"Triggered {len(result.triggered_jobs)} background jobs",
                entity_types_processed=valid_entity_types
            )
        else:
            logger.error(f"[API:INTELLIGENCE] Orchestration failed: {result.error}")
            raise HTTPException(status_code=500, detail=result.error)
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[API:INTELLIGENCE] Processing failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class AdminIntelligenceTestRequest(BaseModel):
    """Admin test request for orchestrator flows."""
    user_id: Optional[str] = None
    content: Optional[str] = None
    entity_types: Optional[List[str]] = None
    source_type: str = "admin_test"
    force_formation: bool = True


@router.post("/api/v1/intelligence/admin/test-run", response_model=IntelligenceResponse)
async def admin_test_intelligence_endpoint(
    request: AdminIntelligenceTestRequest,
    http_request: Request,
) -> IntelligenceResponse:
    """
    Admin-only endpoint to trigger intelligence orchestration with sensible defaults.
    
    Designed for manual verification of shard/stardust/cognitive field creation.
    """
    logger.info(
        "[API:INTELLIGENCE:ADMIN_TEST] Triggering test run for user %s",
        request.user_id,
    )

    try:
        auth_header = http_request.headers.get("Authorization", "")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing or invalid Authorization header. API key required.",
            )

        api_key = auth_header.split(" ", 1)[1]
        is_valid, key_data = await validate_api_key_with_cache(api_key)
        if not is_valid or not key_data or not key_data.get("user_id"):
            raise HTTPException(status_code=401, detail="Invalid API key")

        derived_user_id = key_data["user_id"]
        content = request.content or (
            "Test orchestration content to validate shard, stardust, and cognitive field creation. "
            "Include varied intents so dual-species extraction can produce meaningful outputs."
        )
        entity_types = request.entity_types or ["shard", "cognitive_field", "stardust"]
        valid_entity_types = [t for t in entity_types if t in get_all_entity_types()]
        if not valid_entity_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid entity types. Supported: {get_all_entity_types()}",
            )

        target_user_id = request.user_id or derived_user_id
        if request.user_id and request.user_id != derived_user_id:
            raise HTTPException(
                status_code=403,
                detail="API key does not match requested user_id",
            )

        result = await orchestrate_intelligence_processing(
            user_id=target_user_id,
            content=content,
            entity_types=valid_entity_types,
            source_type=request.source_type,
            enable_formation_check=True,
            enable_stardust_extraction=True,
            force_formation=request.force_formation,
            max_crystals=5,
            max_stardust=5,
            use_intelligent_detection=True,
            chaos_level="medium",
            max_chaos=2,
        )

        if result.success:
            logger.info(
                "[API:INTELLIGENCE:ADMIN_TEST] Triggered %s jobs for user %s",
                len(result.triggered_jobs),
                target_user_id,
            )
            return IntelligenceResponse(
                success=True,
                job_ids=result.triggered_jobs,
                message=f"Triggered {len(result.triggered_jobs)} background jobs",
                entity_types_processed=valid_entity_types,
            )

        raise HTTPException(status_code=500, detail=result.error or "Unknown failure")

    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "[API:INTELLIGENCE:ADMIN_TEST] Test orchestration failed: %s",
            exc,
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/api/v1/intelligence/supported-types")
async def get_supported_entity_types() -> Dict[str, List[str]]:
    """Get all supported entity types."""
    return {
        "supported_types": get_all_entity_types(),
        "description": "Entity types that can be processed by the intelligence system"
    }


class DirectCognitiveFieldRequest(BaseModel):
    """Request model for direct cognitive field generation."""
    user_id: str


class DirectCognitiveFieldResponse(BaseModel):
    """Response model for direct cognitive field generation."""
    success: bool
    field_id: Optional[str] = None
    message: str
    shards_used: int = 0
    stardust_used: int = 0
    error: Optional[str] = None


@router.post("/api/v1/intelligence/admin/generate-cognitive-field", response_model=DirectCognitiveFieldResponse)
async def admin_generate_cognitive_field_endpoint(
    request: DirectCognitiveFieldRequest,
    http_request: Request,
) -> DirectCognitiveFieldResponse:
    """
    Admin-only endpoint to directly generate a 4-layer cognitive field.
    
    Fetches available shards and stardust for the user, runs layered formation,
    and saves to Convex. NO background jobs - direct execution.
    
    Args:
        request: Request with user_id
        http_request: FastAPI request for auth
        
    Returns:
        Response with created field ID
    """
    logger.info(f"[API:COGNITIVE_FIELD:DIRECT] Generating field for user {sanitize_user_id_for_log(request.user_id)}")
    
    try:
        # Validate API key
        auth_header = http_request.headers.get("Authorization", "")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing or invalid Authorization header. API key required.",
            )
        
        api_key = auth_header.split(" ", 1)[1]
        is_valid, key_data = await validate_api_key_with_cache(api_key)
        if not is_valid or not key_data or not key_data.get("user_id"):
            raise HTTPException(status_code=401, detail="Invalid API key")
        
        derived_user_id = key_data["user_id"]
        
        # Validate user_id matches API key
        if request.user_id != derived_user_id:
            raise HTTPException(
                status_code=403,
                detail="API key does not match requested user_id",
            )
        
        # Import required modules
        from app.convex_toolkit.api.shard_convex import get_shards
        from app.convex_toolkit.api.stardust_convex import get_stardust
        from app.agents.cognitive_field_layered.layer_executor import LayerExecutor
        from app.agents.unified_intelligence.entity_factories import CognitiveFieldFactory
        
        # Fetch shards for user
        logger.info(f"[API:COGNITIVE_FIELD:DIRECT] Fetching shards for user {sanitize_user_id_for_log(request.user_id)}")
        shards_response = await get_shards(request.user_id, limit=50)
        
        if not shards_response.success or not shards_response.data:
            return DirectCognitiveFieldResponse(
                success=False,
                message="No shards found for user",
                error=shards_response.error or "No shards available for cognitive field formation"
            )
        
        shards = shards_response.data
        shard_ids = [s.get("_id") for s in shards if s.get("_id")]
        
        if len(shard_ids) < 3:
            return DirectCognitiveFieldResponse(
                success=False,
                message=f"Insufficient shards ({len(shard_ids)} found, need at least 3)",
                shards_used=len(shard_ids),
                error="Need at least 3 shards for cognitive field formation"
            )
        
        # Fetch stardust for user
        logger.info(f"[API:COGNITIVE_FIELD:DIRECT] Fetching stardust for user {sanitize_user_id_for_log(request.user_id)}")
        stardust_response = await get_stardust(request.user_id)
        
        stardust_ids = []
        stardust = []
        if stardust_response.success and stardust_response.data:
            stardust = stardust_response.data
            stardust_ids = [s.get("_id") for s in stardust if s.get("_id")]
        
        logger.info(
            f"[API:COGNITIVE_FIELD:DIRECT] Found {len(shard_ids)} shards, "
            f"{len(stardust_ids)} stardust for user {sanitize_user_id_for_log(request.user_id)}"
        )
        
        # Execute layered formation
        logger.info(f"[API:COGNITIVE_FIELD:DIRECT] Starting layered formation for user {sanitize_user_id_for_log(request.user_id)}")
        executor = LayerExecutor()
        formation_result = await executor.execute_full_formation(
            user_id=request.user_id,
            shards=shards,
            stardust=stardust if stardust_ids else []
        )
        
        if not formation_result.success:
            logger.error(f"[API:COGNITIVE_FIELD:DIRECT] Formation failed: {formation_result.errors_by_layer}")
            return DirectCognitiveFieldResponse(
                success=False,
                message="Layered formation failed",
                shards_used=len(shard_ids),
                stardust_used=len(stardust_ids),
                error=str(formation_result.errors_by_layer)
            )
        
        # Create and save cognitive field
        logger.info(f"[API:COGNITIVE_FIELD:DIRECT] Creating cognitive field for user {sanitize_user_id_for_log(request.user_id)}")
        factory_result = await CognitiveFieldFactory.create_from_layered_formation(
            user_id=request.user_id,
            formation_result=formation_result,
            source_shard_ids=shard_ids[:20],  # Limit to 20 shards
            source_stardust_ids=stardust_ids[:10]  # Limit to 10 stardust
        )
        
        if not factory_result.success:
            logger.error(f"[API:COGNITIVE_FIELD:DIRECT] Factory failed: {factory_result.error}")
            return DirectCognitiveFieldResponse(
                success=False,
                message="Failed to save cognitive field to Convex",
                shards_used=len(shard_ids),
                stardust_used=len(stardust_ids),
                error=factory_result.error
            )
        
        created_field_id = factory_result.created_ids[0] if factory_result.created_ids else None
        
        logger.info(
            f"[API:COGNITIVE_FIELD:DIRECT] ✅ Successfully created field {created_field_id} "
            f"for user {sanitize_user_id_for_log(request.user_id)}"
        )
        
        return DirectCognitiveFieldResponse(
            success=True,
            field_id=created_field_id,
            message=f"Successfully created cognitive field with {len(shard_ids)} shards and {len(stardust_ids)} stardust",
            shards_used=len(shard_ids),
            stardust_used=len(stardust_ids)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[API:COGNITIVE_FIELD:DIRECT] Failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
