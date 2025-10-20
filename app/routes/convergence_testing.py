"""
Convergence Testing Endpoints

Internal endpoints for Convergence optimization runs.
NOT part of public API - only accessible during optimization.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import logging
import time

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/convergence", tags=["Convergence Testing"])


class ContextEnrichmentTestRequest(BaseModel):
    """
    Request format for context enrichment testing.
    
    Maps to Convergence optimization parameters from YAML.
    """
    # User context
    user_id: str
    user_message: str
    project_id: Optional[str] = None
    
    # Parameters from Convergence (being optimized)
    threshold: float
    limit: int
    content_types: List[str]
    shard_limit: int
    shard_confidence: Optional[str]


@router.post("/context-enrichment")
async def test_context_enrichment(request: ContextEnrichmentTestRequest):
    """
    Test context enrichment with specific parameters.
    
    Called by Convergence during optimization to evaluate
    different parameter combinations.
    
    This wraps the existing context_enrichment_service.enrich_context()
    with Convergence's parameter values.
    """
    from app.agents.shared.context_enrichment_service import context_enrichment_service
    
    start_time = time.time()
    
    try:
        logger.info(
            f"[CONVERGENCE TEST] Context enrichment | "
            f"user: {request.user_id} | "
            f"threshold: {request.threshold} | "
            f"limit: {request.limit} | "
            f"shard_limit: {request.shard_limit}"
        )
        
        # Call existing service with Convergence params
        result = await context_enrichment_service.enrich_context(
            user_id=request.user_id,
            user_message=request.user_message,
            use_vector_search=True,
            vector_search_threshold=request.threshold,
            vector_search_limit=request.limit,
            vector_search_content_types=request.content_types,
            include_user_info=True,
            shard_params={
                "limit": request.shard_limit,
                "min_confidence": request.shard_confidence,
                "dimensions": None,
                "keywords": None,
                "tags": None
            },
            project_id=request.project_id
        )
        
        latency_ms = (time.time() - start_time) * 1000
        
        logger.info(
            f"[CONVERGENCE TEST] Success | "
            f"latency: {latency_ms:.1f}ms | "
            f"items: {result.get('enrichment_metadata', {}).get('crystal_count', 0)} crystals, "
            f"{result.get('enrichment_metadata', {}).get('relevant_shard_count', 0)} shards"
        )
        
        return {
            "success": True,
            "data": result,
            "latency_ms": latency_ms
        }
        
    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        logger.error(f"[CONVERGENCE TEST] Failed: {str(e)}", exc_info=True)
        
        return {
            "success": False,
            "error": str(e),
            "latency_ms": latency_ms
        }

