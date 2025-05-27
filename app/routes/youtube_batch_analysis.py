from fastapi import APIRouter, HTTPException, status, Request
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.agents.youtube.runner import run_youtube_agent
from app.youtube_toolkit.credentials import get_youtube_credentials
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

class BatchAnalysisRequest(BaseModel):
    """Request model for batch YouTube analysis."""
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

@router.post("/batch-analyze", response_model=Dict[str, Any])
async def batch_analyze_youtube_videos(
    request: BatchAnalysisRequest,
    request_obj: Request
):
    """
    Analyze multiple YouTube videos from a user's channel.
    
    This endpoint fetches all videos from the user's YouTube channel and performs
    analysis on each video, returning a list of analyses.
    
    Args:
        request: The request payload containing user ID and optional parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: List of video analyses, each containing analysis and statistics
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
            
        # Process each video through the agent
        analyses = []
        for video in videos:
            try:
                # Run analysis on the video
                analysis = await run_youtube_agent(
                    video_url=video['url'],
                    user_id=request.user_id
                )
                
                if "error" in analysis:
                    logger.warning(f"Error analyzing video {video['url']}: {analysis['error']}")
                    continue
                    
                # Format the response as requested
                video_analysis = {
                    "analysis": analysis,
                    "statistics": video.get('statistics', {})
                }
                analyses.append(video_analysis)
                
            except Exception as e:
                logger.error(f"Error processing video {video.get('url', 'unknown')}: {str(e)}")
                continue
                
        if not analyses:
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"status": "error", "error": "Failed to analyze any videos"}
            )
            
        return {
            "status": "success",
            "data": analyses
        }
        
    except Exception as e:
        error_msg = f"An unexpected error occurred during batch analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 