from fastapi import APIRouter, Depends, HTTPException, status
import logging
import traceback
import json

from app.models.ambient_insights_models import (
    AmbientInsightRequest,
    AmbientInsightsResponse
)
from app.agents.ambient_insights.ambient_insights_agent import generate_insights as generate_insights_agent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ambient_insights", tags=["Ambient_insights"])

@router.post("/generate", response_model=AmbientInsightsResponse)
async def generate_insights_route(request: AmbientInsightRequest) -> AmbientInsightsResponse:
    """
    Generate ambient insights for the user.
    
    This endpoint triggers the generation of strategic insights based on the user's
    notes, content performance, and platform trends.
    
    Args:
        request: The request containing the user ID and maximum number of insights to generate
    
    Returns:
        AmbientInsightsResponse containing the generated insights or an error message
    """
    try:
        logger.info(f"Generating insights for user {request.user_id}")
        # Call the agent's generate_insights function directly which now returns the parsed response
        response = await generate_insights_agent(request)
        return response
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in generate_insights endpoint for user {request.user_id}: {str(e)}")
        logger.error(traceback.format_exc())
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate insights: {str(e)}"
        )