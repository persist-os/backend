from fastapi import APIRouter, HTTPException, status, Request, Query, Depends
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.agents.youtube.runner import run_youtube_agent
from app.youtube_toolkit.credentials import get_youtube_credentials
from app.convex_toolkit.api.youtube_convex import get_youtube_token, get_all_video_analyses
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.agents.youtube.batch_analysis import analyze_video_batch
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

class CachedAnalysesRequest(BaseModel):
    """Request model for fetching cached analyses."""
    user_id: str = Field(..., description="The ID of the user requesting the cached analyses.")
    max_videos: Optional[int] = Field(50, description="Maximum number of videos to return. Defaults to 50.")
    include_raw: Optional[bool] = Field(False, description="Whether to include raw analysis data. Defaults to False.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "max_videos": 10,
                    "include_raw": False
                }
            ]
        }
    }

async def get_cached_analyses(user_id: str, max_videos: int) -> List[Dict[str, Any]]:
    """
    Get cached video analyses from the database.
    
    Args:
        user_id: The user's ID
        max_videos: Maximum number of videos to return
        
    Returns:
        List of video analyses formatted for batch analysis
    """
    try:
        # Call the correct Convex API endpoint for getting video analyses
        analyses = await get_all_video_analyses(user_id)
        if not analyses:
            logger.warning(f"No cached analyses found for user {user_id}")
            return []
        
        # Sort by most recent first (use publishedAt as fallback for timestamp)
        sorted_analyses = sorted(
            analyses,
            key=lambda x: x.get('publishedAt', ''),
            reverse=True
        )
        
        # Transform the analyses into the format expected by batch analysis
        formatted_analyses = []
        for analysis in sorted_analyses[:max_videos]:
            try:
                # The structure from Convex is:
                # {
                #   "id": "videoId", 
                #   "title": "title",
                #   "publishedAt": "date", 
                #   "statistics": {...},
                #   "analysis": {
                #     "aiAnalysis": {...},
                #     "analysisDate": "date",
                #     "videoId": "videoId"
                #   }
                # }
                
                # Extract the analysis data from the cached structure
                analysis_data = analysis.get('analysis', {})
                ai_analysis = analysis_data.get('aiAnalysis', {})
                
                formatted_analysis = {
                    "id": analysis.get("id"),  # Use top-level id field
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
                formatted_analyses.append(formatted_analysis)
            except Exception as e:
                logger.error(f"Error formatting analysis for video {analysis.get('id', 'unknown')}: {str(e)}")
                continue
        
        if not formatted_analyses:
            logger.warning(f"No valid formatted analyses found for user {user_id}")
            return []
            
        return formatted_analyses
        
    except Exception as e:
        logger.error(f"Error fetching cached analyses: {str(e)}")
        return []

@router.get("/cached-analyses", response_model=Dict[str, Any])
async def get_cached_video_analyses(
    user_id: str = Query(..., description="The ID of the user requesting the cached analyses"),
    max_videos: int = Query(50, description="Maximum number of videos to return"),
    include_raw: bool = Query(False, description="Whether to include raw analysis data")
):
    """
    Get cached video analyses from the database.
    
    This endpoint retrieves previously analyzed videos from the database,
    sorted by most recent first. It can optionally include raw analysis data.
    
    Args:
        user_id: The ID of the user requesting the cached analyses
        max_videos: Maximum number of videos to return (default: 50)
        include_raw: Whether to include raw analysis data (default: False)
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: List of video analyses
            - error: Error message if status is "error"
    """
    try:
        # Get raw analyses from the database
        analyses = await get_all_video_analyses(user_id)
        if not analyses:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={
                    "status": "error",
                    "error": "No cached analyses found for this user"
                }
            )
        
        # Sort by most recent first
        sorted_analyses = sorted(
            analyses,
            key=lambda x: x.get('publishedAt', ''),
            reverse=True
        )
        
        # Limit the number of analyses
        limited_analyses = sorted_analyses[:max_videos]
        
        # Format the response
        formatted_analyses = []
        for analysis in limited_analyses:
            try:
                formatted_analysis = {
                    "videoId": analysis.get("id"),  # Use top-level id field
                    "title": analysis.get("title", "Untitled Video"),
                    "publishedAt": analysis.get("publishedAt", ""),
                    "statistics": analysis.get("statistics", {}),
                }
                
                if include_raw:
                    formatted_analysis["raw_analysis"] = analysis.get("analysis", {})
                else:
                    # Include only the AI analysis part
                    analysis_data = analysis.get("analysis", {})
                    ai_analysis = analysis_data.get("aiAnalysis", {})
                    formatted_analysis["analysis"] = {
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
                
                formatted_analyses.append(formatted_analysis)
            except Exception as e:
                logger.error(f"Error formatting analysis for video {analysis.get('id', 'unknown')}: {str(e)}")
                continue
        
        if not formatted_analyses:
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "status": "error",
                    "error": "Failed to format any analyses"
                }
            )
        
        return {
            "status": "success",
            "data": formatted_analyses,
            "total": len(sorted_analyses),
            "returned": len(formatted_analyses)
        }
        
    except Exception as e:
        error_msg = f"An unexpected error occurred while fetching cached analyses: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        )

@router.post("/batch-analyze", response_model=Dict[str, Any])
async def batch_analyze_youtube_videos(
    request: BatchAnalysisRequest,
    request_obj: Request
):
    """
    Analyze multiple YouTube videos from a user's channel.
    
    This endpoint fetches all videos from the user's YouTube channel and performs
    analysis on each video, returning a list of analyses. If any error occurs during
    the API fetch, it falls back to using cached analyses from the database.
    
    Args:
        request: The request payload containing user ID and optional parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: List of video analyses, each containing analysis and statistics
            - error: Error message if status is "error"
            - note: Optional note about using cached data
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
        
        # Try to get videos from YouTube API
        try:
            logger.info(f"Fetching videos for user {request.user_id}")
            videos = fetch_all_channel_videos(
                credentials=credentials,
                user_id=request.user_id,
                max_results=request.max_videos,
                include_captions=request.include_captions,
                include_comments=request.include_comments
            )
            
            if isinstance(videos, str) and videos.startswith("Error"):
                raise Exception(videos)
                
            if not videos:
                raise Exception("No videos found for this channel")
                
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
                raise Exception("Failed to analyze any videos")
            
            # Run batch analysis to generate aggregated insights from the individual analyses
            logger.info(f"Running batch analysis on {len(analyses)} video analyses")
            insights = analyze_video_batch(analyses)
            
            return {
                "status": "success",
                "data": insights
            }
            
        except Exception as e:
            # For any error during API fetch, immediately try to use cached data
            logger.warning(f"Error fetching YouTube videos: {str(e)}, falling back to cached analyses")
            cached_analyses = await get_cached_analyses(request.user_id, request.max_videos)
            
            if not cached_analyses:
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={
                        "status": "error",
                        "error": f"Error fetching YouTube videos and no cached analyses found: {str(e)}"
                    }
                )
            
            # Run batch analysis on cached data
            insights = analyze_video_batch(cached_analyses)
            
            return {
                "status": "success",
                "data": insights,
                "note": "Using cached analyses due to error fetching from YouTube API"
            }
                
    except Exception as e:
        error_msg = f"An unexpected error occurred during batch analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 