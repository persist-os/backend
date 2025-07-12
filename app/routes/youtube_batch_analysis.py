"""
YouTube Batch Analysis API

This module provides endpoints for analyzing YouTube videos and generating insights
about content performance, trends, and optimization opportunities.

Note: Status tracking is handled via Convex real-time subscriptions.
The frontend uses useQuery hooks to get real-time status updates directly
from the database without polling REST endpoints.
"""
from fastapi import APIRouter, HTTPException, status, Request, Query, Depends
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.agents.youtube.runner import run_youtube_agent
from app.youtube_toolkit.credentials import get_youtube_credentials
from app.convex_toolkit.api.youtube_convex import get_youtube_token, store_youtube_video_data
from app.convex_toolkit.api.youtube_analysis import get_video_analysis, get_all_video_analyses, store_video_analysis
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.agents.youtube.batch_analysis import analyze_video_batch
from app.agents.youtube.utils import get_video_id_from_url
import logging
import json
import time
import asyncio
import uuid
from datetime import datetime
from app.utility.task_enqueue import enqueue_batch_analysis_task
from app.convex_toolkit.api.youtube_convex import (
    get_all_youtube_videos,
    update_youtube_batch_analysis_status,
    store_youtube_batch_analysis
)

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)

# Background task router (no prefix needed)
background_router = APIRouter(
    tags=["Youtube"],  
    responses={404: {"description": "Not found"}},
)

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class BatchAnalysisRequest(BaseModel):
    """Request model for batch YouTube analysis."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    channel_id: str = Field(..., description="The YouTube channel ID to analyze.")
    max_videos: Optional[int] = Field(10, description="Maximum number of videos to analyze. Defaults to 10 (enforced quota limit).")
    include_captions: Optional[bool] = Field(False, description="Whether to include video captions in the analysis.")
    include_comments: Optional[bool] = Field(False, description="Whether to include video comments in the analysis.")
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

class CachedAnalysesRequest(BaseModel):
    """Request model for fetching cached analyses."""
    user_id: str = Field(..., description="The ID of the user requesting the cached analyses.")
    max_videos: Optional[int] = Field(10, description="Maximum number of videos to return. Defaults to 10 (enforced quota limit).")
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

class BatchAnalysisTaskPayload(BaseModel):
    """Payload model for background batch analysis task."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    task_id: str = Field(..., description="Unique task identifier.")
    analysis_params: Dict[str, Any] = Field(..., description="Parameters for the batch analysis.")
    enqueued_at: str = Field(..., description="When the task was enqueued.")

class BatchAnalysisStatusResponse(BaseModel):
    """Response model for batch analysis status."""
    status: str = Field(..., description="Current status of the analysis.")
    task_id: Optional[str] = Field(None, description="Task ID if available.")
    progress: Optional[float] = Field(None, description="Progress percentage (0-100).")
    started_at: Optional[str] = Field(None, description="When analysis started.")
    completed_at: Optional[str] = Field(None, description="When analysis completed.")
    error: Optional[str] = Field(None, description="Error message if failed.")
    data: Optional[Dict[str, Any]] = Field(None, description="Analysis results if completed.")

async def get_cached_analyses(user_id: str, max_videos: int) -> List[Dict[str, Any]]:
    """
    Get cached video analyses from the database.
    
    Args:
        user_id: The user's ID
        max_videos: Maximum number of videos to return
        
    Returns:
        List of video analyses formatted for batch analysis
    """
    # QUOTA SAFEGUARD: Enforce maximum 10 videos for cached analyses
    ABSOLUTE_MAX_VIDEOS = 10
    if max_videos is None or max_videos > ABSOLUTE_MAX_VIDEOS:
        max_videos = ABSOLUTE_MAX_VIDEOS
        logger.warning(f"max_videos capped at {ABSOLUTE_MAX_VIDEOS} for quota protection (user_id={user_id})")
    
    try:
        print(f"🔍 YT_CACHE_DEBUG: === GETTING CACHED ANALYSES ===")
        print(f"🔍 YT_CACHE_DEBUG: User ID: {user_id}")
        print(f"🔍 YT_CACHE_DEBUG: Requested max_videos: {max_videos} (after quota safeguard)")
        
        # Call the correct Convex API endpoint for getting video analyses
        print(f"🔍 YT_CACHE_DEBUG: Calling get_all_video_analyses...")
        analyses = await get_all_video_analyses(user_id)
        if not analyses:
            print(f"🔍 YT_CACHE_DEBUG: No cached analyses found for user {user_id}")
            logger.warning(f"No cached analyses found for user {user_id}")
            return []
        
        print(f"🔍 YT_CACHE_DEBUG: Found {len(analyses)} total cached analyses")
        
        # Sort by most recent first (use publishedAt as fallback for timestamp)
        print(f"🔍 YT_CACHE_DEBUG: Sorting analyses by publishedAt...")
        sorted_analyses = sorted(
            analyses,
            key=lambda x: x.get('publishedAt', ''),
            reverse=True
        )
        print(f"🔍 YT_CACHE_DEBUG: Analyses sorted successfully")
        
        # FIXED: Limit to max_videos but never exceed available analyses
        actual_max = min(max_videos, len(sorted_analyses))
        analyses_to_format = sorted_analyses[:actual_max]
        print(f"🔍 YT_CACHE_DEBUG: Will format {actual_max} analyses (requested: {max_videos}, available: {len(sorted_analyses)})")
        
        # Transform the analyses into the format expected by batch analysis
        formatted_analyses = []
        for i, analysis in enumerate(analyses_to_format):
            try:
                print(f"🔍 YT_CACHE_DEBUG: Formatting analysis {i+1}/{len(analyses_to_format)}: {analysis.get('id', 'unknown')}")
                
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
                
                if not ai_analysis:
                    print(f"🔍 YT_CACHE_DEBUG: WARNING - Video {analysis.get('id')} has no aiAnalysis data, skipping")
                    continue
                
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
                print(f"🔍 YT_CACHE_DEBUG: Successfully formatted analysis for video {analysis.get('id')}")
            except Exception as e:
                print(f"🔍 YT_CACHE_DEBUG: ERROR formatting analysis for video {analysis.get('id', 'unknown')}: {str(e)}")
                logger.error(f"Error formatting cached analysis for video {analysis.get('id', 'unknown')}: {str(e)}")
                continue
        
        print(f"🔍 YT_CACHE_DEBUG: Successfully formatted {len(formatted_analyses)} cached analyses")
        print(f"🔍 YT_CACHE_DEBUG: === CACHED ANALYSES RETRIEVAL COMPLETE ===")
        logger.info(f"Successfully formatted {len(formatted_analyses)} cached analyses")
        return formatted_analyses
        
    except Exception as e:
        print(f"🔍 YT_CACHE_DEBUG: CRITICAL ERROR getting cached analyses: {str(e)}")
        print(f"🔍 YT_CACHE_DEBUG: Exception type: {type(e)}")
        import traceback
        print(f"🔍 YT_CACHE_DEBUG: Full traceback: {traceback.format_exc()}")
        logger.error(f"Error getting cached analyses: {str(e)}")
        return []

async def get_or_create_video_analysis(video: Dict[str, Any], user_id: str, existing_analyses_map: Dict[str, Dict], force_refresh: bool = False) -> Dict[str, Any]:
    """
    Get existing analysis for a video or create a new one if it doesn't exist.
    
    Args:
        video: Video metadata from YouTube API
        user_id: The user requesting the analysis
        existing_analyses_map: Pre-fetched map of video_id -> existing_analysis_data
        force_refresh: Whether to force fresh analysis even if existing analysis exists
        
    Returns:
        Dict containing analysis and statistics formatted for batch analysis
    """
    video_url = video['url']
    video_id = get_video_id_from_url(video_url)
    
    if not video_id:
        logger.error(f"Could not extract video ID from URL: {video_url}")
        return None
    
    # Check for existing analysis in pre-fetched map unless force refresh is requested
    if not force_refresh and video_id in existing_analyses_map:
        existing_analysis_data = existing_analyses_map[video_id]
        logger.info(f"Using existing analysis for video {video_id}")
        
        # Extract the analysis data - handle both markdown and JSON formats
        analysis_data = existing_analysis_data.get('analysis', {})
        
        # If it's markdown format, we need to structure it properly
        if isinstance(analysis_data, str):
            # This is markdown format - create a basic structure
            formatted_analysis = {
                "analysis": {
                    "mainTopics": ["Analysis available in markdown format"],
                    "contentType": "Markdown analysis available",
                    "engagementTriggers": [],
                    "performanceScore": 50,
                    "performanceScoreExplanation": "Existing analysis available",
                    "audienceReaction": {},
                    "competitiveEdge": {},
                    "narrativeAnalysis": {},
                    "optimizationRecommendations": {},
                    "suggestionsForNextVideos": {},
                    "markdownAnalysis": analysis_data,  # Include the full markdown
                    "videoTitle": video.get('snippet', {}).get('title', 'Unknown')  # Include video title
                },
                "statistics": video.get('statistics', {})
            }
            return formatted_analysis
        
        # If it's JSON format with aiAnalysis
        elif isinstance(analysis_data, dict):
            ai_analysis = analysis_data.get('aiAnalysis', analysis_data)
            # Check if ai_analysis has the expected structure
            if ai_analysis and isinstance(ai_analysis, dict) and ai_analysis.get('mainTopics'):
                formatted_analysis = {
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
                        "suggestionsForNextVideos": ai_analysis.get("suggestionsForNextVideos", {}),
                        "videoTitle": video.get('snippet', {}).get('title', 'Unknown')  # Include video title
                    },
                    "statistics": video.get('statistics', {})
                }
                
                # Print the existing analysis details
                logger.info(f"=== EXISTING ANALYSIS FOR VIDEO {video_id} ===")
                logger.info(f"Title: {video.get('snippet', {}).get('title', 'Unknown')}")
                logger.info(f"Main Topics: {formatted_analysis['analysis']['mainTopics']}")
                logger.info(f"Content Type: {formatted_analysis['analysis']['contentType']}")
                logger.info(f"Performance Score: {formatted_analysis['analysis']['performanceScore']}")
                logger.info(f"Engagement Triggers: {formatted_analysis['analysis']['engagementTriggers']}")
                logger.info(f"Statistics: Views={video.get('statistics', {}).get('views', 0)}, Likes={video.get('statistics', {}).get('likes', 0)}, Comments={video.get('statistics', {}).get('comments', 0)}")
                logger.info("=" * 50)
                
                return formatted_analysis
            else:
                # Analysis exists but is empty/malformed, treat as if no analysis exists
                logger.warning(f"Existing analysis for video {video_id} is empty or malformed, running fresh analysis")
    
    # No existing analysis found or force refresh requested - run fresh analysis
    logger.info(f"Running fresh analysis for video {video_id} (force_refresh: {force_refresh})")
    try:
        analysis = await run_youtube_agent(
            video_url=video_url,
            user_id=user_id
        )
        
        if "error" in analysis:
            logger.warning(f"Error analyzing video {video_url}: {analysis['error']}")
            return None
        
        # Print the fresh analysis details
        logger.info(f"=== FRESH ANALYSIS FOR VIDEO {video_id} ===")
        logger.info(f"Title: {video.get('snippet', {}).get('title', 'Unknown')}")
        logger.info(f"Main Topics: {analysis.get('mainTopics', [])}")
        logger.info(f"Content Type: {analysis.get('contentType', '')}")
        logger.info(f"Performance Score: {analysis.get('performanceScore', 0)}")
        logger.info(f"Performance Explanation: {analysis.get('performanceScoreExplanation', '')}")
        logger.info(f"Engagement Triggers: {analysis.get('engagementTriggers', [])}")
        
        # Print audience reaction details if available
        if analysis.get('audienceReaction'):
            logger.info(f"Audience Reaction: {json.dumps(analysis['audienceReaction'], indent=2)}")
        
        # Print optimization recommendations if available
        if analysis.get('optimizationRecommendations'):
            logger.info(f"Optimization Recommendations: {json.dumps(analysis['optimizationRecommendations'], indent=2)}")
        
        # Print suggestions for next videos if available
        if analysis.get('suggestionsForNextVideos'):
            logger.info(f"Suggestions for Next Videos: {json.dumps(analysis['suggestionsForNextVideos'], indent=2)}")
        
        logger.info(f"Statistics: Views={video.get('statistics', {}).get('views', 0)}, Likes={video.get('statistics', {}).get('likes', 0)}, Comments={video.get('statistics', {}).get('comments', 0)}")
        logger.info("=" * 50)
        
        # IMPORTANT: Store the fresh analysis result to database
        try:
            logger.info(f"Storing fresh analysis for video {video_id}")
            
            # Prepare analysis data for storage
            analysis_data_for_storage = {
                "aiAnalysis": analysis,
                "analysisDate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "videoId": video_id
            }
            
            storage_result = await store_video_analysis(
                user_id=user_id,
                video_id=video_id,
                analysis_data=analysis_data_for_storage
            )
            
            logger.info(f"Analysis storage result for video {video_id}: {storage_result}")
            
        except Exception as storage_error:
            logger.error(f"Failed to store analysis for video {video_id}: {str(storage_error)}")
            # Continue processing even if storage fails
        
        # Format the response for batch analysis
        video_analysis = {
            "analysis": {
                **analysis,
                "videoTitle": video.get('snippet', {}).get('title', 'Unknown')  # Include video title
            },
            "statistics": video.get('statistics', {})
        }
        return video_analysis
        
    except Exception as e:
        logger.error(f"Error running fresh analysis for video {video_url}: {str(e)}")
        return None

async def create_existing_analyses_map(user_id: str) -> Dict[str, Dict]:
    """
    Create a lookup map of video_id -> existing_analysis_data for efficient checking.
    
    Args:
        user_id: The user's ID
        
    Returns:
        Dict mapping video_id to existing analysis data
    """
    try:
        # Get all existing analyses for the user
        existing_analyses = await get_all_video_analyses(user_id)
        if not existing_analyses:
            logger.info(f"No existing analyses found for user {user_id}")
            return {}
        
        # Create lookup map: video_id -> analysis_data
        analyses_map = {}
        for analysis in existing_analyses:
            video_id = analysis.get('id')  # This is the YouTube video ID
            if video_id:
                analyses_map[video_id] = analysis
        
        logger.info(f"Created analyses map with {len(analyses_map)} existing analyses for user {user_id}")
        return analyses_map
        
    except Exception as e:
        logger.error(f"Error creating existing analyses map: {str(e)}")
        return {}

async def ensure_video_exists_in_database(video: Dict[str, Any], user_id: str) -> bool:
    """
    Ensure video exists in database with complete metadata before analysis.
    
    Args:
        video: Video metadata from YouTube API
        user_id: The user's ID
        
    Returns:
        bool: True if video exists/was created successfully, False otherwise
    """
    try:
        video_id = get_video_id_from_url(video['url'])
        if not video_id:
            logger.error(f"Could not extract video ID from URL: {video['url']}")
            return False
        
        # Store/update the video metadata
        storage_result = await store_youtube_video_data(
            user_id=user_id,
            video_id=video_id,
            video_data=video
        )
        
        if storage_result.get('success'):
            logger.debug(f"Video {video_id} metadata stored successfully")
            return True
        else:
            logger.warning(f"Failed to store video {video_id} metadata: {storage_result.get('error', 'Unknown error')}")
            return False
            
    except Exception as e:
        logger.error(f"Error ensuring video exists in database: {str(e)}")
        return False

@router.get("/cached-analyses", response_model=Dict[str, Any])
async def get_cached_video_analyses(
    user_id: str = Query(..., description="The ID of the user requesting the cached analyses"),
    max_videos: int = Query(10, description="Maximum number of videos to return (quota limit: 10)"),
    include_raw: bool = Query(False, description="Whether to include raw analysis data")
):
    """
    Get cached video analyses for a user.
    
    This endpoint retrieves previously generated analyses from the database
    without performing any new analysis. Useful for quickly accessing existing
    insights without incurring additional processing costs.
    
    Args:
        user_id: The user's ID in our system
        max_videos: Maximum number of analyses to return (default: 50)
        include_raw: Whether to include raw analysis data (default: False)
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: List of cached analyses
            - total: Total number of analyses available
            - returned: Number of analyses returned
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
    Enqueue YouTube batch analysis as a background task.
    
    This endpoint now immediately enqueues the analysis task and returns a task ID
    for tracking. The actual analysis runs in the background.
    
    Args:
        request: The request payload containing user ID and analysis parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "enqueued" or "error"
            - task_id: Unique task identifier for tracking
            - message: Description of the action taken
    """
    try:
        print(f"🔍 YT_ENQUEUE_DEBUG: === ENQUEUEING YOUTUBE BATCH ANALYSIS ===")
        print(f"🔍 YT_ENQUEUE_DEBUG: User ID: {request.user_id}")
        print(f"🔍 YT_ENQUEUE_DEBUG: Channel ID: {request.channel_id}")
        print(f"🔍 YT_ENQUEUE_DEBUG: Max videos: {request.max_videos}")
        logger.info(f"Enqueueing YouTube batch analysis for user {request.user_id}")
        
        # Prepare analysis parameters
        analysis_params = {
            "channel_id": request.channel_id,
            "max_videos": request.max_videos,
            "include_captions": request.include_captions,
            "include_comments": request.include_comments,
            "force_refresh": request.force_refresh
        }
        print(f"🔍 YT_ENQUEUE_DEBUG: Analysis params: {analysis_params}")
        
        # Enqueue the batch analysis task
        print(f"🔍 YT_ENQUEUE_DEBUG: Calling enqueue_batch_analysis_task...")
        enqueue_result = enqueue_batch_analysis_task(
            user_id=request.user_id,
            platform="youtube",
            analysis_params=analysis_params
        )
        print(f"🔍 YT_ENQUEUE_DEBUG: Enqueue result: {enqueue_result}")
        
        if not enqueue_result.get("success"):
            print(f"🔍 YT_ENQUEUE_DEBUG: ERROR - Failed to enqueue: {enqueue_result.get('error')}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "status": "error",
                    "error": f"Failed to enqueue batch analysis: {enqueue_result.get('error')}",
                    "task_id": enqueue_result.get("task_id")
                }
            )
        
        task_id = enqueue_result["task_id"]
        print(f"🔍 YT_ENQUEUE_DEBUG: Successfully enqueued with task_id: {task_id}")
        
        # Update the analysis status in the database
        try:
            print(f"🔍 YT_ENQUEUE_DEBUG: Updating initial status to 'processing'...")
            await update_youtube_batch_analysis_status(
                user_id=request.user_id,
                channel_id=request.channel_id,
                task_id=task_id,
                status="processing",
                started_at=datetime.utcnow().isoformat()
            )
            print(f"🔍 YT_ENQUEUE_DEBUG: Initial status update successful")
        except Exception as e:
            print(f"🔍 YT_ENQUEUE_DEBUG: WARNING - Failed to update initial status: {str(e)}")
            logger.warning(f"Failed to update batch analysis status: {str(e)}")
            # Continue even if status update fails
        
        logger.info(f"Successfully enqueued YouTube batch analysis with task_id: {task_id}")
        
        response_data = {
            "status": "enqueued",
            "task_id": task_id,
            "message": "Batch analysis has been enqueued and will run in the background",
            "enqueued_at": enqueue_result["enqueued_at"]
        }
        print(f"🔍 YT_ENQUEUE_DEBUG: === ENQUEUE SUCCESSFUL - RETURNING RESPONSE ===")
        print(f"🔍 YT_ENQUEUE_DEBUG: Response: {response_data}")
        return response_data
        
    except Exception as e:
        error_msg = f"An unexpected error occurred while enqueueing batch analysis: {str(e)}"
        print(f"🔍 YT_ENQUEUE_DEBUG: CRITICAL ERROR enqueueing batch analysis: {str(e)}")
        print(f"🔍 YT_ENQUEUE_DEBUG: Exception type: {type(e)}")
        import traceback
        print(f"🔍 YT_ENQUEUE_DEBUG: Full traceback: {traceback.format_exc()}")
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        )

@background_router.post("/youtube/batch-analyze-task")
async def youtube_batch_analyze_task(payload: BatchAnalysisTaskPayload):
    """
    Background task handler for YouTube batch analysis.
    
    This endpoint runs the actual batch analysis in the background and updates
    the status throughout the process.
    """
    user_id = payload.user_id
    task_id = payload.task_id
    analysis_params = payload.analysis_params
    
    print(f"🔍 YT_TASK_DEBUG: === YOUTUBE BACKGROUND TASK STARTED ===")
    print(f"🔍 YT_TASK_DEBUG: Task ID: {task_id}")
    print(f"🔍 YT_TASK_DEBUG: User ID: {user_id}")
    print(f"🔍 YT_TASK_DEBUG: Analysis params: {analysis_params}")
    logger.info(f"Starting YouTube batch analysis task {task_id} for user {user_id}")
    
    try:
        # Update status to processing
        print(f"🔍 YT_TASK_DEBUG: Updating status to 'processing' with progress 0%")
        await update_youtube_batch_analysis_status(
            user_id=user_id,
            channel_id=analysis_params.get("channel_id"),
            task_id=task_id,
            status="processing",
            started_at=datetime.utcnow().isoformat(),
            progress=0
        )
        print(f"🔍 YT_TASK_DEBUG: Status update successful")
        
        # Create a BatchAnalysisRequest from the parameters
        print(f"🔍 YT_TASK_DEBUG: Creating BatchAnalysisRequest...")
        batch_request = BatchAnalysisRequest(
            user_id=user_id,
            channel_id=analysis_params.get("channel_id"),
            max_videos=analysis_params.get("max_videos", 50),
            include_captions=analysis_params.get("include_captions", False),
            include_comments=analysis_params.get("include_comments", False),
            force_refresh=analysis_params.get("force_refresh", False)
        )
        print(f"🔍 YT_TASK_DEBUG: BatchAnalysisRequest created successfully")
        
        # Run the original batch analysis logic
        print(f"🔍 YT_TASK_DEBUG: Running YouTube batch analysis for task {task_id}")
        logger.info(f"Running YouTube batch analysis for task {task_id}")
        
        # Update progress
        print(f"🔍 YT_TASK_DEBUG: Updating progress to 25%")
        await update_youtube_batch_analysis_status(
            user_id=user_id,
            channel_id=analysis_params.get("channel_id"),
            task_id=task_id,
            status="processing",
            progress=25
        )
        print(f"🔍 YT_TASK_DEBUG: Progress update to 25% successful")
        
        # Run the existing batch analysis logic
        print(f"🔍 YT_TASK_DEBUG: Calling run_youtube_batch_analysis...")
        result = await run_youtube_batch_analysis(batch_request)
        print(f"🔍 YT_TASK_DEBUG: run_youtube_batch_analysis returned: {result.get('status')}")
        
        if result.get("status") == "success":
            print(f"🔍 YT_TASK_DEBUG: Analysis successful! Updating status to 'completed'")
            # Update status to completed with results
            await update_youtube_batch_analysis_status(
                user_id=user_id,
                channel_id=analysis_params.get("channel_id"),
                task_id=task_id,
                status="completed",
                completed_at=datetime.utcnow().isoformat(),
                progress=100,
                results=result.get("data")
            )
            
            print(f"🔍 YT_TASK_DEBUG: Successfully completed YouTube batch analysis task {task_id}")
            logger.info(f"Successfully completed YouTube batch analysis task {task_id}")
            print(f"🔍 YT_TASK_DEBUG: === YOUTUBE BACKGROUND TASK COMPLETED SUCCESSFULLY ===")
            
            return {
                "status": "completed",
                "task_id": task_id,
                "results": result.get("data")
            }
        else:
            # Update status to failed
            error_msg = result.get("error", "Unknown error occurred")
            print(f"🔍 YT_TASK_DEBUG: Analysis failed with error: {error_msg}")
            await update_youtube_batch_analysis_status(
                user_id=user_id,
                channel_id=analysis_params.get("channel_id"),
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=error_msg
            )
            
            print(f"🔍 YT_TASK_DEBUG: YouTube batch analysis task {task_id} failed: {error_msg}")
            logger.error(f"YouTube batch analysis task {task_id} failed: {error_msg}")
            print(f"🔍 YT_TASK_DEBUG: === YOUTUBE BACKGROUND TASK FAILED ===")
            
            return {
                "status": "failed",
                "task_id": task_id,
                "error": error_msg
            }
        
    except Exception as e:
        error_msg = f"Exception in YouTube batch analysis task {task_id}: {str(e)}"
        print(f"🔍 YT_TASK_DEBUG: CRITICAL EXCEPTION in background task: {str(e)}")
        print(f"🔍 YT_TASK_DEBUG: Exception type: {type(e)}")
        import traceback
        print(f"🔍 YT_TASK_DEBUG: Full traceback: {traceback.format_exc()}")
        logger.exception(error_msg)
        
        # Update status to failed
        try:
            print(f"🔍 YT_TASK_DEBUG: Attempting to update status to 'failed'")
            await update_youtube_batch_analysis_status(
                user_id=user_id,
                channel_id=analysis_params.get("channel_id"),
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=str(e)
            )
            print(f"🔍 YT_TASK_DEBUG: Status update to 'failed' successful")
        except Exception as status_error:
            print(f"🔍 YT_TASK_DEBUG: ERROR - Failed to update status to 'failed': {str(status_error)}")
            logger.error(f"Failed to update status after task failure: {str(status_error)}")
        
        print(f"🔍 YT_TASK_DEBUG: === YOUTUBE BACKGROUND TASK FAILED WITH EXCEPTION ===")
        return {
            "status": "failed",
            "task_id": task_id,
            "error": str(e)
        }

async def run_youtube_batch_analysis(request: BatchAnalysisRequest) -> Dict[str, Any]:
    """
    Run the original YouTube batch analysis logic.
    
    This function contains the core batch analysis logic extracted from the
    original batch_analyze_youtube_videos function.
    """
    try:
        print("🔍 YT_BATCH_DEBUG: === STARTING YOUTUBE BATCH ANALYSIS ===")
        print(f"🔍 YT_BATCH_DEBUG: User ID: {request.user_id}")
        print(f"🔍 YT_BATCH_DEBUG: Channel ID: {request.channel_id}")
        print(f"🔍 YT_BATCH_DEBUG: Requested max_videos: {request.max_videos}")
        logger.info(f"Starting YouTube batch analysis for user {request.user_id}")
        
        # Get YouTube credentials for the user
        print("🔍 YT_BATCH_DEBUG: Step 1 - Getting YouTube credentials...")
        token_response = await get_youtube_token(request.user_id)
        if not token_response or not token_response.get('success') or not token_response.get('data', {}).get('tokens'):
            print("🔍 YT_BATCH_DEBUG: ERROR - Could not fetch YouTube credentials")
            return {"status": "error", "error": "Could not fetch YouTube credentials"}
            
        token = token_response['data']['tokens'][0]
        credentials = rebuild_google_credentials({
            'access_token': token['accessToken'],
            'refresh_token': token.get('refreshToken'),
            'token_expiry': token.get('expiryDate'),
            'token_type': token.get('tokenType', 'Bearer'),
            'scope': token.get('scope')
        })
        print("🔍 YT_BATCH_DEBUG: YouTube credentials obtained successfully")
        
        # Get cached analyses from the database
        print("🔍 YT_BATCH_DEBUG: Step 2 - Getting cached analyses from database...")
        logger.info(f"Getting cached analyses for user {request.user_id}")
        cached_analyses = await get_cached_analyses(request.user_id, request.max_videos)
        
        if not cached_analyses:
            print("🔍 YT_BATCH_DEBUG: ERROR - No cached video analyses found")
            return {"status": "error", "error": "No video analyses found. Please analyze some videos first."}
        
        print(f"🔍 YT_BATCH_DEBUG: Found {len(cached_analyses)} total cached analyses")
        
        # QUOTA SAFEGUARD: Limit to max_videos but never exceed available analyses or quota limit
        requested_max = request.max_videos or 10
        ABSOLUTE_MAX_VIDEOS = 10
        actual_max_videos = min(requested_max, len(cached_analyses), ABSOLUTE_MAX_VIDEOS)
        analyses_to_process = cached_analyses[:actual_max_videos]
        
        print(f"🔍 YT_BATCH_DEBUG: Requested max_videos: {requested_max}")
        print(f"🔍 YT_BATCH_DEBUG: Available analyses in DB: {len(cached_analyses)}")
        print(f"🔍 YT_BATCH_DEBUG: Actual analyses to process: {actual_max_videos}")
        logger.info(f"Found {len(cached_analyses)} cached analyses for batch analysis (processing {actual_max_videos})")
        
        # Run batch analysis using the existing agent
        print("🔍 YT_BATCH_DEBUG: Step 3 - Running batch analysis agent...")
        logger.info("Running batch analysis agent...")
        batch_insights = analyze_video_batch(analyses_to_process)
        
        if not batch_insights:
            print("🔍 YT_BATCH_DEBUG: ERROR - Batch analysis agent returned no insights")
            return {"status": "error", "error": "Failed to generate batch analysis insights"}
        
        print(f"🔍 YT_BATCH_DEBUG: Batch analysis agent completed successfully")
        print(f"🔍 YT_BATCH_DEBUG: Insights type: {type(batch_insights)}")
        logger.info("Batch analysis completed successfully")
        
        # Convert BatchAnalysisResponse object to dictionary for JSON serialization
        insights_dict = {}
        try:
            if hasattr(batch_insights, 'model_dump'):
                # Pydantic v2 method
                insights_dict = batch_insights.model_dump()
                print("🔍 YT_BATCH_DEBUG: Converted insights using model_dump()")
            elif hasattr(batch_insights, 'dict'):
                # Pydantic v1 method
                insights_dict = batch_insights.dict()
                print("🔍 YT_BATCH_DEBUG: Converted insights using dict()")
            elif isinstance(batch_insights, dict):
                insights_dict = batch_insights
                print("🔍 YT_BATCH_DEBUG: Insights already a dictionary")
            else:
                # Fallback: try to convert to dict directly
                insights_dict = dict(batch_insights) if batch_insights else {}
                print("🔍 YT_BATCH_DEBUG: Converted insights using dict() fallback")
        except Exception as e:
            print(f"🔍 YT_BATCH_DEBUG: ERROR - Failed to convert insights to dict: {str(e)}")
            return {"status": "error", "error": f"Failed to process insights: {str(e)}"}
        
        # Ensure insights_dict has the expected structure for frontend
        if not isinstance(insights_dict, dict):
            print(f"🔍 YT_BATCH_DEBUG: ERROR - insights_dict is not a dictionary: {type(insights_dict)}")
            return {"status": "error", "error": "Invalid insights dictionary structure"}
        
        # Use the new format_insights_for_display function that returns direct array
        from app.agents.youtube.batch_analysis import format_insights_for_display
        try:
            insights_array = format_insights_for_display(batch_insights)
            print(f"🔍 YT_BATCH_DEBUG: Formatted insights array with {len(insights_array)} items")
        except Exception as format_error:
            print(f"🔍 YT_BATCH_DEBUG: ERROR - Failed to format insights for display: {str(format_error)}")
            print(f"🔍 YT_BATCH_DEBUG: Batch insights type: {type(batch_insights)}")
            print(f"🔍 YT_BATCH_DEBUG: Batch insights content: {batch_insights}")
            
            # Create a fallback insights array
            fallback_insight = {
                "platform": "youtube",
                "title": "Video Analysis Complete",
                "impact": "Impact: medium",
                "highlightColor": "bg-heycontent-light-yellow",
                "whyNow": ["Analysis of your YouTube content has been completed"],
                "actionSteps": ["Review the individual video analyses for specific recommendations"],
                "expectedOutcome": "Better understanding of your video performance",
                "outcomeColor": "bg-heycontent-light-green",
                "sourceDetails": ["Based on analysis of your YouTube videos"],
                "relatedItems": [{"label": "Videos Analyzed", "value": str(len(analyses_to_process))}]
            }
            insights_array = [fallback_insight]
            print(f"🔍 YT_BATCH_DEBUG: Using fallback insights array due to formatting error")
        
        print(f"🔍 YT_BATCH_DEBUG: Insights dict keys: {list(insights_dict.keys()) if insights_dict else 'No keys'}")
        print(f"🔍 YT_BATCH_DEBUG: Final insights array length: {len(insights_array)}")
        logger.info(f"Converted batch insights to dict: {type(insights_dict)}")
        
        # Import universal data structure helpers
        from app.models.batch_analysis_models import create_batch_analysis_response
        
        # Create optimization details
        optimizations = {
            "cachedPostsUsed": len(analyses_to_process),
            "totalAvailable": len(cached_analyses),
            "apiCallsSaved": 0,  # YouTube doesn't use API calls for cached analysis
            "rateLimited": False,
            "fallbackToCache": True
        }
        
        # Create standardized response using universal format
        print("🔍 YT_BATCH_DEBUG: Step 4 - Creating standardized response...")
        task_id = f"youtube-batch-{request.user_id}-{int(datetime.utcnow().timestamp())}"
        standardized_response = create_batch_analysis_response(
            platform="youtube",
            insights_array=insights_array,
            analyzed_count=len(analyses_to_process),
            requested_count=requested_max,
            total_available=len(cached_analyses),
            task_id=task_id,
            optimizations=optimizations
        )
        
        # Store the standardized response
        print("🔍 YT_BATCH_DEBUG: Step 5 - Storing batch analysis results...")
        logger.info("Storing batch analysis results with universal format...")
        store_result = await store_youtube_batch_analysis(
            user_id=request.user_id,
            channel_id=request.channel_id,
            insights=standardized_response
        )
        print(f"🔍 YT_BATCH_DEBUG: Store result: {store_result}")
        
        if not store_result.get('success'):
            print(f"🔍 YT_BATCH_DEBUG: WARNING - Failed to store batch analysis: {store_result}")
            logger.warning(f"Failed to store batch analysis: {store_result}")
            # Continue anyway since we have the results
        else:
            print("🔍 YT_BATCH_DEBUG: Batch analysis results stored successfully with universal format")
        
        print("🔍 YT_BATCH_DEBUG: === YOUTUBE BATCH ANALYSIS COMPLETED SUCCESSFULLY ===")
        
        # Return the standardized response
        return {
            "status": "success",
            "data": standardized_response
        }
        
    except Exception as e:
        print(f"🔍 YT_BATCH_DEBUG: CRITICAL ERROR in YouTube batch analysis: {str(e)}")
        print(f"🔍 YT_BATCH_DEBUG: Exception type: {type(e)}")
        import traceback
        print(f"🔍 YT_BATCH_DEBUG: Full traceback: {traceback.format_exc()}")
        logger.error(f"Error in YouTube batch analysis: {str(e)}")
        return {"status": "error", "error": str(e)}

@router.post("/batch-analyze-local", response_model=Dict[str, Any])
async def batch_analyze_youtube_videos_local(
    request: BatchAnalysisRequest,
    request_obj: Request
):
    """
    Local synchronous YouTube batch analysis for testing.
    
    This endpoint runs the analysis synchronously without background tasks
    for easier local development and testing.
    
    Args:
        request: The request payload containing user ID and analysis parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing the analysis results in the new universal format
    """
    try:
        print(f"🧪 LOCAL_TEST: === SYNCHRONOUS YOUTUBE BATCH ANALYSIS ===")
        print(f"🧪 LOCAL_TEST: User ID: {request.user_id}")
        print(f"🧪 LOCAL_TEST: Channel ID: {request.channel_id}")
        print(f"🧪 LOCAL_TEST: Max videos: {request.max_videos}")
        logger.info(f"Running synchronous YouTube batch analysis for user {request.user_id}")
        
        # Generate a test task ID for consistency
        task_id = f"youtube-local-{uuid.uuid4().hex[:8]}"
        print(f"🧪 LOCAL_TEST: Generated task ID: {task_id}")
        
        # Run the batch analysis directly
        print(f"🧪 LOCAL_TEST: Starting batch analysis...")
        result = await run_youtube_batch_analysis(request)
        print(f"🧪 LOCAL_TEST: Batch analysis completed with status: {result.get('status')}")
        
        if result.get("status") == "success":
            print(f"🧪 LOCAL_TEST: Success! Data keys: {list(result.get('data', {}).keys())}")
            
            # Store the results in Convex for consistency
            try:
                print(f"🧪 LOCAL_TEST: Storing results in Convex...")
                await store_youtube_batch_analysis(
                    user_id=request.user_id,
                    channel_id=request.channel_id,
                    insights=result.get("data")
                )
                print(f"🧪 LOCAL_TEST: Results stored successfully in Convex")
            except Exception as store_error:
                print(f"🧪 LOCAL_TEST: WARNING - Failed to store in Convex: {str(store_error)}")
                # Don't fail the entire request if storage fails
            
            # Return the data directly for immediate testing
            return {
                "status": "success",
                "task_id": task_id,
                "data": result.get("data"),
                "message": "Analysis completed synchronously (local test mode)"
            }
        else:
            error_msg = result.get("error", "Unknown error occurred")
            print(f"🧪 LOCAL_TEST: Analysis failed: {error_msg}")
            
            return {
                "status": "error",
                "task_id": task_id,
                "error": error_msg,
                "message": "Analysis failed (local test mode)"
            }
        
    except Exception as e:
        error_msg = f"Exception in local YouTube batch analysis: {str(e)}"
        print(f"🧪 LOCAL_TEST: EXCEPTION: {error_msg}")
        logger.exception(error_msg)
        
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(e),
                "message": "Analysis failed with exception (local test mode)"
            }
        ) 