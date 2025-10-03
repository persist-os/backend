"""
Intelligence Analysis Routes

Provides HTTP endpoints for the crystal crystal_intelligence system.
Called by Convex scheduled actions to perform background analysis.
"""

import logging
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, Dict, Any, List

from app.agents.persona_crystallization.crystal_intelligence.analyzer import crystal_analyzer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/crystal_intelligence", tags=["crystal_intelligence"])


class AnalyzeRequest(BaseModel):
    """Request to analyze user crystals."""
    userId: str
    jobId: str
    jobType: str = "standard_analysis"
    scope: Dict[str, Any]
    analysisDepth: str = "standard"


class AnalyzeResponse(BaseModel):
    """Response from crystal analysis."""
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    message: Optional[str] = None


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_crystals(request: AnalyzeRequest, http_request: Request):
    """
    Analyze user crystals for crystal_intelligence insights.
    
    Called by Convex scheduled action to process crystal_intelligence jobs.
    This is a system service endpoint that accepts system-level authentication.
    
    Args:
        request: Analysis request with job details
        http_request: FastAPI request object for authentication
        
    Returns:
        Analysis results including relationships, health scores, etc.
    """
    try:
        # Authenticate request
        from app.auth.auth_service import auth_service
        auth_result = await auth_service.authenticate_request(http_request)
        authenticated_user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        # For system/internal services: allow acting on behalf of any user
        # System keys are identified by having userId starting with "system_" or "service_"
        is_system_key = authenticated_user_id and (
            authenticated_user_id.startswith("system_") or 
            authenticated_user_id.startswith("service_")
        )
        
        # Verify the authenticated user matches the request userId (unless system key)
        if not is_system_key and authenticated_user_id != request.userId:
            logger.warning(f"[INTELLIGENCE ROUTE] User mismatch: authenticated={authenticated_user_id}, requested={request.userId}")
            raise HTTPException(
                status_code=403,
                detail="Authenticated user does not match requested userId"
            )
        
        if is_system_key:
            logger.info(f"[INTELLIGENCE ROUTE] System service processing job for user {request.userId}")
        
        logger.info(f"[INTELLIGENCE ROUTE] Analyzing crystals for user {request.userId}, job {request.jobId}")
        
        # Extract crystal IDs from scope (if specified)
        crystal_ids = None
        if request.scope and not request.scope.get("analyze_all", True):
            crystal_ids = request.scope.get("crystal_ids", [])
        
        # Perform analysis using the analyzer service
        result = await crystal_analyzer.analyze_user_crystals(
            user_id=request.userId,
            job_type=request.jobType,
            analysis_depth=request.analysisDepth,
            crystal_ids=crystal_ids
        )
        
        if result.success:
            logger.info(
                f"[INTELLIGENCE ROUTE] Analysis complete for user {request.userId}: "
                f"{result.crystals_analyzed} crystals analyzed"
            )
            
            return AnalyzeResponse(
                success=True,
                data={
                    "crystals_analyzed": result.crystals_analyzed,
                    "relationships_found": result.relationships_found,
                    "contradictions_found": result.contradictions_found,
                    "health_scores_updated": result.health_scores_updated,
                    "details": result.details
                },
                message="Analysis completed successfully"
            )
        else:
            logger.error(f"[INTELLIGENCE ROUTE] Analysis failed for user {request.userId}: {result.error}")
            
            return AnalyzeResponse(
                success=False,
                error=result.error,
                message="Analysis failed"
            )
            
    except Exception as e:
        logger.error(f"[INTELLIGENCE ROUTE] Unexpected error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Intelligence analysis failed: {str(e)}"
        )
