"""
YouTube Channel Insights API

This module provides endpoints for analyzing YouTube channel data and generating insights
about content performance, trends, and optimization opportunities.

This endpoint leverages the existing batch analysis functionality to avoid code duplication.
"""

from fastapi import APIRouter, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
import logging

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class ChannelInsightsRequest(BaseModel):
    """Request model for YouTube channel insights."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    channel_id: str = Field(..., description="The YouTube channel ID to analyze. Required for insights generation.")
    max_videos: Optional[int] = Field(10, description="Maximum number of videos to analyze. Defaults to 10 (enforced quota limit).")
    include_captions: Optional[bool] = Field(True, description="Whether to include captions in the analysis.")
    include_comments: Optional[bool] = Field(True, description="Whether to include comments in the analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh all video analyses, even if they exist.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "channel_id": "channel123",
                    "max_videos": 10,
                    "include_captions": True,
                    "include_comments": True,
                    "force_refresh": False
                }
            ]
        }
    }

@router.post("/channel-insights", response_model=Dict[str, Any])
async def get_channel_insights(
    request: ChannelInsightsRequest,
    request_obj: Request
):
    """
    Analyze a YouTube channel and generate insights about content performance,
    trends, and optimization opportunities.
    
    This endpoint requires a valid channel_id and leverages the batch analysis 
    functionality to provide insights for that specific channel.
    
    Args:
        request: The request payload containing user ID, channel ID and optional parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: Channel insights organized by category
            - error: Error message if status is "error"
    """
    try:
        # Validate that we have both user_id and channel_id
        if not request.user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="user_id is required for insights generation"
            )
        
        if not request.channel_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="channel_id is required for insights generation. Please connect your YouTube channel first."
            )
        
        logger.info(f"Generating insights for channel {request.channel_id} (user: {request.user_id})")
        
        # Import and use the batch analysis functionality directly
        from app.routes.youtube_batch_analysis import batch_analyze_youtube_videos, BatchAnalysisRequest
        
        # Create a batch analysis request with the same parameters
        batch_request = BatchAnalysisRequest(
            user_id=request.user_id,
            channel_id=request.channel_id,
            max_videos=request.max_videos,
            include_captions=request.include_captions,
            include_comments=request.include_comments,
            force_refresh=request.force_refresh
        )
        
        # Use the existing batch analysis logic
        result = await batch_analyze_youtube_videos(batch_request, request_obj)
        
        # Handle the case where batch analysis returns a JSONResponse (error case)
        if hasattr(result, 'status_code'):
            # It's a JSONResponse object, return it directly 
            return result
        
        # Add channel context to the result (only if it's a dict)
        if isinstance(result, dict) and result.get("status") == "success":
            result["channel_id"] = request.channel_id
            logger.info(f"Successfully generated insights for channel {request.channel_id}")
        
        # Return the result directly (it's already in the correct format)
        return result
        
    except HTTPException:
        # Re-raise HTTP exceptions as they already have proper status codes
        raise
    except Exception as e:
        error_msg = f"An unexpected error occurred during channel analysis: {str(e)}"
        logger.error(f"Error generating insights for channel {request.channel_id}: {error_msg}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 