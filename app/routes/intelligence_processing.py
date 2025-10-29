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
    logger.info(f"[API:INTELLIGENCE] Processing request for user {request.user_id}")
    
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
                f"for user {request.user_id}"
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
