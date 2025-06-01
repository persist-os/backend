"""
YouTube Channel Insights API

This module provides endpoints for analyzing YouTube channel data and generating insights
about content performance, trends, and optimization opportunities.
"""

from fastapi import APIRouter, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.agents.youtube.batch_analysis import analyze_video_batch, format_insights_for_display
from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.convex_toolkit.api.youtube_convex import get_youtube_token, get_video_analysis, store_video_analysis, get_all_video_analyses
from app.youtube_toolkit.credentials import rebuild_google_credentials
import logging
import json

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
    channel_id: str = Field(..., description="The ID of the YouTube channel to analyze.")
    max_videos: Optional[int] = Field(50, description="Maximum number of videos to analyze. Defaults to 50.")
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

async def get_or_create_video_analysis(
    user_id: str,
    video: Dict[str, Any],
    force_refresh: bool = False
) -> Dict[str, Any]:
    """
    Get existing video analysis or create a new one if it doesn't exist.
    
    Args:
        user_id: The user's ID
        video: The video data
        force_refresh: Whether to force a new analysis even if one exists
        
    Returns:
        Dict containing the video analysis
    """
    video_id = video['id']
    
    if not force_refresh:
        # Try to get existing analysis using the existing function
        existing_analysis = await get_video_analysis(user_id, video_id)
        if existing_analysis and existing_analysis.get('analysis'):
            logger.info(f"Using existing analysis for video {video_id}")
            return {
                "analysis": existing_analysis['analysis'],
                "statistics": video.get('statistics', {})
            }
    
    # If no existing analysis or force refresh, analyze the video
    logger.info(f"Analyzing video {video_id}")
    from app.agents.youtube.runner import run_youtube_agent
    analysis = await run_youtube_agent(
        video_url=f"https://youtu.be/{video_id}",
        user_id=user_id
    )
    
    if "error" in analysis:
        logger.warning(f"Error analyzing video {video_id}: {analysis['error']}")
        return None
    
    # Store the new analysis in the video
    store_result = store_video_analysis(
        user_id=user_id,
        video_id=video_id,
        analysis_data=analysis
    )
    
    if not store_result.get('success'):
        logger.error(f"Failed to store analysis for video {video_id}: {store_result.get('error')}")
        
    return {
        "analysis": analysis,
        "statistics": video.get('statistics', {})
    }

async def get_existing_analyses(user_id: str, max_videos: int) -> List[Dict[str, Any]]:
    """
    Get all existing video analyses for a user, limited by max_videos.
    
    Args:
        user_id: The user's ID
        max_videos: Maximum number of videos to return
        
    Returns:
        List of video analyses
    """
    analyses = await get_all_video_analyses(user_id)
    if not analyses:
        return []
    
    # Sort by most recent first (assuming analyses have a timestamp)
    sorted_analyses = sorted(
        analyses,
        key=lambda x: x.get('timestamp', 0),
        reverse=True
    )
    
    return sorted_analyses[:max_videos]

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
        
        # First try to get videos from YouTube API
        try:
            logger.info(f"Fetching videos for user {request.user_id}")
            videos = fetch_all_channel_videos(
                credentials=credentials,
                user_id=request.user_id,
                max_results=request.max_videos,
                include_captions=request.include_captions,
                include_comments=request.include_comments
            )
            if not videos:
                raise HTTPException(status_code=404, detail="No videos found for this channel")
        except Exception as e:
            error_msg = str(e)
            if "quotaExceeded" in error_msg:
                logger.warning("YouTube API quota exceeded, falling back to existing analyses")
                # Get existing analyses from Convex
                existing_analyses = await get_existing_analyses(request.user_id, request.max_videos)
                
                # Log the raw data from Convex
                logger.info(f"Raw fallback analyses data from Convex: {json.dumps(existing_analyses, indent=2)}")
                
                if not existing_analyses:
                    raise HTTPException(
                        status_code=429,
                        detail="YouTube API quota exceeded and no existing analyses found"
                    )
                
                # Transform the analyses into the format expected by the channel analysis
                videos = []
                for analysis in existing_analyses:
                    # Extract the analysis data from the cached structure
                    analysis_data = analysis.get('analysis', {})
                    ai_analysis = analysis_data.get('aiAnalysis', {})
                    
                    video_data = {
                        "id": analysis["videoId"],
                        "snippet": {
                            "title": analysis.get("title", "Untitled Video"),
                            "published_at": analysis.get("publishedAt", "")
                        },
                        "statistics": analysis.get("statistics", {}),
                        "analysis": {
                            "mainTopics": ai_analysis.get("mainTopics", []),
                            "contentType": ai_analysis.get("contentType", ""),
                            "engagementTriggers": ai_analysis.get("engagementTriggers", []),
                            "performanceScore": ai_analysis.get("performanceScore", 0),
                            "performanceScoreExplanation": ai_analysis.get("performanceScoreExplanation", ""),
                            "audienceReaction": ai_analysis.get("audienceReaction", {}),
                            "competitiveEdge": ai_analysis.get("competitiveEdge", {}),
                            "narrativeAnalysis": ai_analysis.get("narrativeAnalysis", {}),
                            "optimizationRecommendations": ai_analysis.get("optimizationRecommendations", {}),
                            "suggestionsForNextVideos": ai_analysis.get("suggestionsForNextVideos", {})
                        }
                    }
                    videos.append(video_data)
                
                # Log the transformed data before passing to analyze_video_batch
                logger.info(f"Transformed fallback analyses data ready for batch analysis: {json.dumps(videos, indent=2)}")
                
                # Run batch analysis on existing analyses
                insights = analyze_video_batch(videos)
                
                # Add a note about using existing analyses
                insights["note"] = "Using existing analyses due to YouTube API quota limits"
                
                return {
                    "status": "success",
                    "data": insights
                }
            else:
                raise HTTPException(status_code=500, detail=f"Error fetching YouTube videos: {error_msg}")

        # If we got here, we have fresh videos from the API
        insights = analyze_video_batch(videos)
        return {
            "status": "success",
            "data": insights
        }
        
    except Exception as e:
        error_msg = f"An unexpected error occurred during channel analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 