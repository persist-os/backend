"""
YouTube Channel Insights API

This module provides endpoints for analyzing YouTube channel data and generating insights
about content performance, trends, and optimization opportunities.
"""

from fastapi import APIRouter, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.youtube.batch_analysis import analyze_video_batch, format_insights_for_display
from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.convex_toolkit.api.youtube_convex import get_youtube_token
from app.youtube_toolkit.credentials import rebuild_google_credentials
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
    max_videos: Optional[int] = Field(50, description="Maximum number of videos to analyze. Defaults to 50.")
    include_captions: Optional[bool] = Field(True, description="Whether to include captions in the analysis.")
    include_comments: Optional[bool] = Field(True, description="Whether to include comments in the analysis.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "max_videos": 10,
                    "include_captions": True,
                    "include_comments": True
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
    
    Args:
        request: The request payload containing user ID and optional parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: Channel insights organized by category
            - error: Error message if status is "error"
    """
    try:
        # Get YouTube credentials for the user
        token_response = await get_youtube_token(request.user_id)
        if not token_response or not token_response.get('success') or not token_response.get('data', {}).get('tokens'):
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"status": "error", "error": "Could not fetch YouTube credentials"}
            )
            
        token = token_response['data']['tokens'][0]
        credentials = rebuild_google_credentials({
            'access_token': token['accessToken'],
            'refresh_token': token.get('refreshToken'),
            'token_expiry': token.get('expiryDate'),
            'token_type': token.get('tokenType', 'Bearer'),
            'scope': token.get('scope')
        })
        
        # Fetch all videos from the channel
        logger.info(f"Fetching videos for user {request.user_id}")
        videos = fetch_all_channel_videos(
            credentials=credentials,
            user_id=request.user_id,
            max_results=request.max_videos,
            include_captions=request.include_captions,
            include_comments=request.include_comments
        )
        
        if isinstance(videos, str) and videos.startswith("Error"):
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"status": "error", "error": videos}
            )
            
        if not videos:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"status": "error", "error": "No videos found for this channel"}
            )
            
        # Run batch analysis on the videos
        logger.info(f"Running batch analysis on {len(videos)} videos")
        insights = analyze_video_batch(videos)
        
        # Format insights for display
        formatted_insights = format_insights_for_display(insights)
        
        return {
            "status": "success",
            "data": formatted_insights
        }
        
    except Exception as e:
        error_msg = f"An unexpected error occurred during channel analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 