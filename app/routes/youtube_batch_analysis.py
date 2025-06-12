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
    force_refresh: Optional[bool] = Field(False, description="Force fresh analysis even if existing analysis is available.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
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
                logger.error(f"Error formatting cached analysis for video {analysis.get('id', 'unknown')}: {str(e)}")
                continue
        
        logger.info(f"Successfully formatted {len(formatted_analyses)} cached analyses")
        return formatted_analyses
        
    except Exception as e:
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
    max_videos: int = Query(50, description="Maximum number of videos to return"),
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
    Analyze multiple YouTube videos from a user's channel.
    
    This endpoint fetches all videos from the user's YouTube channel and performs
    analysis on each video. It prioritizes using existing analyses to avoid
    redundant processing, but can be forced to refresh with force_refresh=True.
    If any error occurs during the API fetch, it falls back to using cached analyses.
    
    Args:
        request: The request payload containing user ID and optional parameters
        request_obj: The incoming request object
        
    Returns:
        Dict containing:
            - status: "success" or "error"
            - data: Batch analysis insights derived from individual video analyses
            - error: Error message if status is "error"
            - note: Optional note about using cached data or existing analyses
            - analysis_summary: Summary of how many analyses were existing vs fresh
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
                
            # Create a lookup map of existing analyses to avoid individual SSL calls
            logger.info(f"Creating existing analyses lookup map for user {request.user_id}")
            existing_analyses_map = await create_existing_analyses_map(request.user_id)
            
            # Process each video - use existing analysis if available, create new if needed
            analyses = []
            existing_count = 0
            fresh_count = 0
            
            logger.info(f"Processing {len(videos)} videos (force_refresh: {request.force_refresh})")
            logger.info(f"Found {len(existing_analyses_map)} existing analyses to potentially reuse")
            
            for video in videos:
                try:
                    # Note: Video metadata storage endpoint doesn't exist in Convex yet
                    # This is optional since analysis storage works fine without it
                    # try:
                    #     await ensure_video_exists_in_database(video, request.user_id)
                    #     logger.debug(f"Successfully stored video metadata for {video.get('url', 'unknown')}")
                    # except Exception as metadata_error:
                    #     logger.warning(f"Failed to store video metadata for {video.get('url', 'unknown')}: {str(metadata_error)}. Continuing with analysis anyway.")
                    
                    video_analysis = await get_or_create_video_analysis(
                        video=video,
                        user_id=request.user_id,
                        existing_analyses_map=existing_analyses_map,
                        force_refresh=request.force_refresh
                    )
                    
                    if video_analysis:
                        analyses.append(video_analysis)
                        
                        # Track whether this was existing or fresh analysis
                        video_id = get_video_id_from_url(video['url'])
                        analysis_type = "unknown"
                        
                        if not request.force_refresh and video_analysis.get('analysis', {}).get('markdownAnalysis'):
                            existing_count += 1
                            analysis_type = "existing_markdown"
                        elif not request.force_refresh and video_id in existing_analyses_map:
                            existing_count += 1
                            analysis_type = "existing_json"
                        else:
                            fresh_count += 1
                            analysis_type = "fresh"
                        
                        # Log summary of processed video analysis
                        analysis = video_analysis.get('analysis', {})
                        logger.info(f">>> PROCESSED VIDEO ANALYSIS <<<")
                        logger.info(f"Video ID: {video_id}")
                        logger.info(f"Title: {video.get('snippet', {}).get('title', 'Unknown')}")
                        logger.info(f"Analysis Type: {analysis_type}")
                        logger.info(f"Has Analysis Data: {bool(analysis)}")
                        if analysis:
                            logger.info(f"  - Main Topics: {len(analysis.get('mainTopics', []))} topics")
                            logger.info(f"  - Content Type: {analysis.get('contentType', 'Not specified')}")
                            logger.info(f"  - Performance Score: {analysis.get('performanceScore', 'Not specified')}")
                            logger.info(f"  - Engagement Triggers: {len(analysis.get('engagementTriggers', []))} triggers")
                        logger.info(f"Statistics: {video.get('statistics', {})}")
                        logger.info(">" * 40)
                    
                except Exception as e:
                    logger.error(f"Error processing video {video.get('url', 'unknown')}: {str(e)}")
                    continue
                    
            if not analyses:
                raise Exception("Failed to analyze any videos")
            
            # Run batch analysis to generate aggregated insights from the individual analyses
            logger.info(f"Running batch analysis on {len(analyses)} video analyses (existing: {existing_count}, fresh: {fresh_count})")
            insights = analyze_video_batch(analyses)
            
            # Log the final batch analysis insights
            logger.info("=" * 60)
            logger.info("FINAL BATCH ANALYSIS INSIGHTS")
            logger.info("=" * 60)
            
            if hasattr(insights, 'insights'):
                logger.info(f"Generated {len(insights.insights)} insight cards:")
                for i, insight in enumerate(insights.insights):
                    logger.info(f"\n--- INSIGHT CARD {i+1} ---")
                    logger.info(f"Title: {insight.title}")
                    logger.info(f"Impact: {insight.impact}")
                    logger.info(f"Platform: {insight.platform}")
                    logger.info(f"Why Now: {insight.whyNow}")
                    logger.info(f"Action Steps: {insight.actionSteps}")
                    logger.info(f"Expected Outcome: {insight.expectedOutcome}")
                    if insight.relatedItems:
                        logger.info(f"Related Items: {[f'{item.label}: {item.value}' for item in insight.relatedItems]}")
            else:
                logger.warning("Batch analysis insights do not have expected structure")
                logger.info(f"Raw insights: {insights}")
            
            logger.info("=" * 60)
            
            return {
                "status": "success",
                "data": insights,
                "analysis_summary": {
                    "total_videos": len(analyses),
                    "existing_analyses_used": existing_count,
                    "fresh_analyses_created": fresh_count,
                    "force_refresh_enabled": request.force_refresh,
                    "existing_analyses_available": len(existing_analyses_map)
                }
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
                "note": "Using cached analyses due to error fetching from YouTube API",
                "analysis_summary": {
                    "total_videos": len(cached_analyses),
                    "existing_analyses_used": len(cached_analyses),
                    "fresh_analyses_created": 0,
                    "fallback_to_cache": True
                }
            }
                
    except Exception as e:
        error_msg = f"An unexpected error occurred during batch analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "error": error_msg}
        ) 