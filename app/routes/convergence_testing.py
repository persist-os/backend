"""
Convergence Testing Endpoints

Internal endpoints for Convergence optimization runs.
NOT part of public API - only accessible during optimization.
"""

from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import logging
import time
from app.auth.auth_service import auth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/convergence", tags=["Convergence Testing"])


class ContextEnrichmentTestRequest(BaseModel):
    """
    Request format for context enrichment testing.
    
    Maps to Convergence optimization parameters from YAML.
    Uses MAB format with nested shard_params.
    """
    # User context
    user_id: str
    user_message: str
    project_id: Optional[str] = None
    
    # MAB format parameters (what Convergence should generate)
    threshold: float
    limit: int
    content_types: List[str]
    shard_params: Dict[str, Any]


class OptimizationTriggerRequest(BaseModel):
    """Request to trigger a Convergence optimization run."""
    user_id: str
    system_name: str
    config_type: str
    generations: int
    population_size: int
    algorithm: str
    top_n: int = 3
    mock_mode: bool = False
    parallel_workers: int = 1
    mutation_rate: float = 0.1
    crossover_rate: float = 0.8
    elite_size: int = 2
    max_retries: int = 3
    timeout_seconds: int = 30
    early_stopping_enabled: bool = True
    early_stopping_patience: int = 5
    test_cases: List[Dict[str, Any]] = []


class OptimizationTriggerResponse(BaseModel):
    """Response from optimization trigger."""
    success: bool
    message: str
    job_id: Optional[str] = None
    error: Optional[str] = None


@router.post("/optimize", response_model=OptimizationTriggerResponse)
async def trigger_optimization(
    request: OptimizationTriggerRequest,
    http_request: Request,
) -> OptimizationTriggerResponse:
    """
    Trigger a Convergence optimization run.
    Admin-only endpoint that enqueues job to background queue.
    """
    try:
        # Authenticate the request
        auth_result = await auth_service.authenticate_request(http_request)
        current_user_id = auth_result["user_id"]
        
        logger.info(f"[CONVERGENCE] Optimization trigger request from user {current_user_id}")
        logger.info(f"[CONVERGENCE] System: {request.system_name}, Algorithm: {request.algorithm}")
        
        # Reddit-specific validation
        if request.system_name == "reddit_agent":
            import os
            required_env_vars = ["REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USERNAME", "REDDIT_PASSWORD"]
            missing_vars = [var for var in required_env_vars if not os.getenv(var)]
            
            if missing_vars:
                logger.error(f"[CONVERGENCE] Missing Reddit API credentials: {missing_vars}")
                return OptimizationTriggerResponse(
                    success=False,
                    message=f"Missing Reddit API credentials: {', '.join(missing_vars)}",
                    error=f"Missing Reddit API credentials: {', '.join(missing_vars)}"
                )
            else:
                logger.info(f"[CONVERGENCE] ✅ All Reddit API credentials available")
        
        # Import here to avoid circular imports
        from app.background_jobs.job_triggers import trigger_convergence_optimization
        
        # Enqueue the optimization job (only pass supported parameters)
        job_id = await trigger_convergence_optimization(
            user_id=request.user_id,
            system_name=request.system_name,
            config_type=request.config_type,
            generations=request.generations,
            population_size=request.population_size,
            top_n=request.top_n,
            mock_mode=request.mock_mode,
            algorithm=request.algorithm
        )
        
        logger.info(f"[CONVERGENCE] Optimization job enqueued with ID: {job_id}")
        
        return OptimizationTriggerResponse(
            success=True,
            message="Optimization job enqueued successfully!",
            job_id=job_id
        )
        
    except HTTPException as e:
        logger.error(f"[CONVERGENCE] HTTP Error during optimization trigger: {e.detail}")
        return OptimizationTriggerResponse(
            success=False,
            message=e.detail,
            error=e.detail
        )
    except Exception as e:
        logger.exception(f"[CONVERGENCE] Unexpected error during optimization trigger: {e}")
        return OptimizationTriggerResponse(
            success=False,
            message="Internal server error during optimization trigger.",
            error=str(e)
        )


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
            f"shard_params: {request.shard_params}"
        )
        
        # Call existing service with MAB format params
        result = await context_enrichment_service.enrich_context(
            user_id=request.user_id,
            user_message=request.user_message,
            use_vector_search=True,
            vector_search_threshold=request.threshold,
            vector_search_limit=request.limit,
            vector_search_content_types=request.content_types,
            include_user_info=True,
            shard_params=request.shard_params,  # Use MAB format directly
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

