"""
Core business logic for YouTube Batch Analysis.
This module is imported by youtube_batch_analysis.py and contains all non-HTTP logic.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
import logging
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.convex_toolkit.api.youtube_convex import get_youtube_token, get_all_youtube_videos, store_youtube_video_data
from app.convex_toolkit.api.youtube_analysis import get_all_video_analyses, store_video_analysis
from app.convex_toolkit.api.youtube_convex import update_youtube_batch_analysis_status, store_youtube_batch_analysis
from app.agents.youtube.batch_analysis import analyze_video_batch, format_insights_for_display
from app.models.batch_analysis_models import create_batch_analysis_response

logger = logging.getLogger(__name__)

async def get_cached_analyses(user_id: str, max_videos: int) -> List[Dict[str, Any]]:
    """
    Get cached video analyses from the database.
    Args:
        user_id: The user's ID
        max_videos: Maximum number of videos to return
    Returns:
        List of video analyses formatted for batch analysis
    """
    ABSOLUTE_MAX_VIDEOS = 10
    if max_videos is None or max_videos > ABSOLUTE_MAX_VIDEOS:
        max_videos = ABSOLUTE_MAX_VIDEOS
        logger.warning(f"max_videos capped at {ABSOLUTE_MAX_VIDEOS} for quota protection (user_id={user_id})")
    
    try:
        analyses = await get_all_video_analyses(user_id, max_videos=max_videos)
        logger.info(f"Retrieved {len(analyses)} analyses from Convex")
        
        if not analyses:
            logger.info(f"No cached analyses found for user {user_id}")
            return []
        
        # Sort by publication date (most recent first)
        sorted_analyses = sorted(
            analyses,
            key=lambda x: x.get('publishedAt', ''),
            reverse=True
        )
        
        # Take the requested number of analyses
        actual_max = min(max_videos, len(sorted_analyses))
        analyses_to_format = sorted_analyses[:actual_max]
        
        formatted_analyses = []
        for analysis in analyses_to_format:
            try:
                # Handle both new and legacy analysis formats
                if 'analysis' in analysis and 'aiAnalysis' in analysis['analysis']:
                    # New format: analysis.aiAnalysis
                    analysis_data = analysis['analysis']
                    ai_analysis = analysis_data['aiAnalysis']
                elif 'analysis' in analysis and isinstance(analysis['analysis'], dict):
                    # Legacy format: analysis is the AI analysis directly
                    ai_analysis = analysis['analysis']
                elif any(key in analysis for key in ['mainTopics', 'contentType', 'performanceScore']):
                    # Analysis fields are directly in the root object
                    ai_analysis = analysis
                else:
                    logger.warning(f"Skipping analysis with unexpected format: {analysis.get('id', 'unknown')}")
                    continue
                
                formatted_analysis = {
                    "id": analysis.get("id") or analysis.get("videoId"),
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

def format_video_for_batch_analysis(video: dict, existing_analysis: dict = None) -> dict:
    """
    Format a video and its analysis (if any) into the structure expected by batch analysis.
    Preserves all available YouTube data without filtering.
    """
    snippet = video.get("snippet", {})
    statistics = video.get("statistics", {})
    
    # Extract video ID from various possible locations
    video_id = video.get("id") or video.get("videoId") or video.get("url")
    
    # Extract publication date
    published_at = (
        video.get("publishedAt") or 
        snippet.get("publishedAt") or 
        snippet.get("published_at") or 
        ""
    )
    
    # Extract title
    title = video.get("title") or snippet.get("title") or "Untitled Video"
    
    # Preserve all video data
    base_video_data = {
        "id": video_id,
        "snippet": {
            "title": title,
            "published_at": published_at,
            **snippet  # Include all snippet data
        },
        "statistics": statistics,
        **{k: v for k, v in video.items() if k not in ["snippet", "statistics"]}  # Include all other video data
    }
    
    # Handle analysis data
    if existing_analysis:
        # Preserve all analysis data
        analysis_data = existing_analysis.get("analysis", {})
        
        # Handle nested aiAnalysis structure
        if "aiAnalysis" in analysis_data:
            ai_analysis = analysis_data["aiAnalysis"]
        else:
            ai_analysis = analysis_data
        
        # Include all available analysis data
        base_video_data["analysis"] = {
            **ai_analysis,  # Include all AI analysis data
            **analysis_data  # Include any additional analysis data
        }
    else:
        # No analysis available - create minimal placeholder
        base_video_data["analysis"] = {
            "mainTopics": [],
            "contentType": "Unknown",
            "engagementTriggers": [],
            "performanceScore": 0,
            "performanceScoreExplanation": "No AI analysis available. This video has basic metadata only.",
            "audienceReaction": {},
            "competitiveEdge": {},
            "narrativeAnalysis": {},
            "optimizationRecommendations": {},
            "suggestionsForNextVideos": {}
        }
    
    return base_video_data

async def run_youtube_batch_analysis(request) -> Dict[str, Any]:
    """
    Run the YouTube batch analysis logic. 
    First tries to use existing analyses, then falls back to basic video data if no analyses exist.
    """
    try:
        logger.info(f"Starting YouTube batch analysis for user {request.user_id}")
        
        # Try to get cached analyses first
        cached_analyses = await get_cached_analyses(request.user_id, request.max_videos)
        
        videos_to_process = []
        
        if cached_analyses:
            logger.info(f"Found {len(cached_analyses)} cached analyses for batch analysis")
            videos_to_process = cached_analyses[:min(request.max_videos or 10, 10)]
            analysis_source = "cached_analyses"
        else:
            # No analyses found - try to get basic video data instead
            logger.info("No cached analyses found, attempting to get basic video data")
            
            try:
                # Get basic video data from Convex
                videos_response = await get_all_youtube_videos(request.user_id, request.channel_id)
                
                if videos_response.get("success") and videos_response.get("data"):
                    basic_videos_raw = videos_response["data"]
                    logger.info(f"Raw video data type: {type(basic_videos_raw)}")
                    logger.info(f"Raw video data keys: {list(basic_videos_raw.keys()) if isinstance(basic_videos_raw, dict) else 'not a dict'}")
                    logger.info(f"Raw video data preview: {str(basic_videos_raw)[:500]}...")
                    
                    # Handle different response structures
                    basic_videos = []
                    if isinstance(basic_videos_raw, list):
                        basic_videos = basic_videos_raw
                        logger.info(f"Found direct list with {len(basic_videos)} videos")
                    elif isinstance(basic_videos_raw, dict):
                        # Check for common patterns in Convex responses
                        if "videos" in basic_videos_raw and isinstance(basic_videos_raw["videos"], list):
                            basic_videos = basic_videos_raw["videos"]
                            logger.info(f"Found videos list under 'videos' key with {len(basic_videos)} items")
                        elif "data" in basic_videos_raw and isinstance(basic_videos_raw["data"], list):
                            basic_videos = basic_videos_raw["data"]
                            logger.info(f"Found videos list under 'data' key with {len(basic_videos)} items")
                        else:
                            # Try to find any list that might contain video objects
                            for key, value in basic_videos_raw.items():
                                if isinstance(value, list) and len(value) > 0:
                                    # Check if the first item looks like a video object
                                    first_item = value[0]
                                    if isinstance(first_item, dict) and any(k in first_item for k in ['id', 'videoId', 'title', 'snippet']):
                                        basic_videos = value
                                        logger.info(f"Found potential videos list under key '{key}' with {len(basic_videos)} items")
                                        break
                            
                            if not basic_videos:
                                logger.warning(f"Could not find videos list in response. Available keys: {list(basic_videos_raw.keys())}")
                                return {
                                    "status": "error",
                                    "error": "No videos found in response. Please check your YouTube channel connection."
                                }
                    else:
                        logger.error(f"Unexpected data type for basic_videos_raw: {type(basic_videos_raw)}")
                        return {
                            "status": "error",
                            "error": "Invalid video data format received. Please try again."
                        }
                    
                    if not basic_videos:
                        logger.warning("No videos found in response data")
                        return {
                            "status": "error",
                            "error": "No videos found. Please upload some videos to your YouTube channel first."
                        }
                    
                    # Now safely slice the list
                    max_videos_to_process = min(request.max_videos or 10, 10)
                    videos_subset = basic_videos[:max_videos_to_process]
                    logger.info(f"Processing {len(videos_subset)} videos out of {len(basic_videos)} available")
                    
                    # Convert basic video data to analysis format
                    for i, video in enumerate(videos_subset):
                        try:
                            logger.info(f"Processing video {i+1}: type={type(video)}, preview={str(video)[:200]}...")
                            
                            if not isinstance(video, dict):
                                logger.error(f"Video {i+1} is not a dict, got type: {type(video)}")
                                continue
                                
                            formatted_video = format_video_for_batch_analysis(video)
                            if formatted_video:
                                videos_to_process.append(formatted_video)
                        except Exception as format_error:
                            logger.error(f"Error formatting video {i+1} ({video.get('id', 'unknown') if isinstance(video, dict) else 'unknown'}): {str(format_error)}")
                            continue
                    
                    analysis_source = "basic_videos"
                else:
                    logger.warning("No video data found for user")
                    return {
                        "status": "error", 
                        "error": "No video data found for this user. Please connect your YouTube channel and upload some videos first."
                    }
            except Exception as e:
                logger.error(f"Error getting basic video data: {str(e)}")
                return {
                    "status": "error", 
                    "error": "Failed to retrieve video data. Please try again."
                }
        
        if not videos_to_process:
            logger.warning("No videos to process for batch analysis")
            return {
                "status": "error", 
                "error": "No videos available for batch analysis. Please upload some videos first."
            }
        
        logger.info(f"Processing {len(videos_to_process)} videos using {analysis_source}")
        
        # Run batch analysis with available data
        batch_insights = analyze_video_batch(videos_to_process)
        if not batch_insights:
            logger.error("Batch analysis agent returned no insights")
            return {"status": "error", "error": "Failed to generate batch analysis insights"}
        
        # Convert insights to proper format
        insights_dict = {}
        if hasattr(batch_insights, 'model_dump'):
            insights_dict = batch_insights.model_dump()
        elif hasattr(batch_insights, 'dict'):
            insights_dict = batch_insights.dict()
        elif isinstance(batch_insights, dict):
            insights_dict = batch_insights
        else:
            try:
                insights_dict = dict(batch_insights) if batch_insights else {}
            except Exception:
                insights_dict = {}
        
        # Format insights for display
        try:
            insights_array = format_insights_for_display(batch_insights)
        except Exception as format_error:
            logger.error(f"Failed to format insights for display: {str(format_error)}")
            # Create fallback insight based on analysis source
            if analysis_source == "cached_analyses":
                insight_title = "Video Analysis Summary"
                insight_content = "Analysis of your YouTube video performance has been completed"
                action_steps = ["Review the individual video analyses for specific recommendations"]
            else:
                insight_title = "Video Overview Complete"
                insight_content = "Overview of your YouTube channel content has been completed"
                action_steps = [
                    "Consider analyzing individual videos for deeper insights",
                    "Focus on your most viewed videos for optimization opportunities"
                ]
            
            fallback_insight = {
                "platform": "youtube",
                "title": insight_title,
                "impact": "Impact: medium",
                "highlightColor": "bg-heycontent-light-yellow",
                "whyNow": [insight_content],
                "actionSteps": action_steps,
                "expectedOutcome": "Better understanding of your video performance",
                "outcomeColor": "bg-heycontent-light-green",
                "sourceDetails": [f"Based on {analysis_source.replace('_', ' ')} of your YouTube videos"],
                "relatedItems": [{"label": "Videos Processed", "value": str(len(videos_to_process))}]
            }
            insights_array = [fallback_insight]
        
        # Calculate optimization stats
        analyzed_videos = len([v for v in videos_to_process if v.get('analysis', {}).get('performanceScore', 0) > 0])
        optimizations = {
            "cachedPostsUsed": analyzed_videos if analysis_source == "cached_analyses" else 0,
            "totalAvailable": len(videos_to_process),
            "apiCallsSaved": analyzed_videos,
            "rateLimited": False,
            "fallbackToCache": analysis_source == "cached_analyses",
            "dataSource": analysis_source
        }
        
        # Create standardized response
        task_id = f"youtube-batch-{request.user_id}-{int(datetime.utcnow().timestamp())}"
        standardized_response = create_batch_analysis_response(
            platform="youtube",
            insights_array=insights_array,
            analyzed_count=len(videos_to_process),
            requested_count=request.max_videos or 10,
            total_available=len(videos_to_process),
            task_id=task_id,
            optimizations=optimizations
        )
        
        # Store results
        store_result = await store_youtube_batch_analysis(
            user_id=request.user_id,
            channel_id=request.channel_id,
            insights=standardized_response
        )
        
        if not store_result.get('success'):
            logger.warning(f"Failed to store batch analysis: {store_result}")
        else:
            logger.info(f"Batch analysis results stored successfully using {analysis_source}")
        
        logger.info(f"YouTube batch analysis completed successfully using {analysis_source}")
        return {
            "status": "success",
            "data": standardized_response
        }
        
    except Exception as e:
        logger.error(f"Error in YouTube batch analysis: {str(e)}")
        return {"status": "error", "error": str(e)} 