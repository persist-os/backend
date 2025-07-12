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
        analyses = await get_all_video_analyses(user_id)
        if not analyses:
            logger.warning(f"No cached analyses found for user {user_id}")
            return []
        sorted_analyses = sorted(
            analyses,
            key=lambda x: x.get('publishedAt', ''),
            reverse=True
        )
        actual_max = min(max_videos, len(sorted_analyses))
        analyses_to_format = sorted_analyses[:actual_max]
        formatted_analyses = []
        for i, analysis in enumerate(analyses_to_format):
            try:
                analysis_data = analysis.get('analysis', {})
                ai_analysis = analysis_data.get('aiAnalysis', {})
                if not ai_analysis:
                    continue
                formatted_analysis = {
                    "id": analysis.get("id"),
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
    """
    snippet = video.get("snippet", {})
    statistics = video.get("statistics", {})
    video_id = video.get("id") or video.get("videoId") or video.get("url")
    published_at = video.get("publishedAt") or snippet.get("publishedAt") or snippet.get("published_at") or ""
    title = video.get("title") or snippet.get("title") or "Untitled Video"
    if existing_analysis:
        analysis_data = existing_analysis.get("analysis", {})
        ai_analysis = analysis_data.get("aiAnalysis", analysis_data)
        if ai_analysis and isinstance(ai_analysis, dict):
            return {
                "id": video_id,
                "snippet": {
                    "title": title,
                    "published_at": published_at
                },
                "statistics": statistics,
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
    return {
        "id": video_id,
        "snippet": {
            "title": title,
            "published_at": published_at
        },
        "statistics": statistics,
        "analysis": {
            "mainTopics": [],
            "contentType": "Unknown",
            "engagementTriggers": [],
            "performanceScore": 0,
            "performanceScoreExplanation": "No AI analysis available. This is a minimal placeholder.",
            "audienceReaction": {},
            "competitiveEdge": {},
            "narrativeAnalysis": {},
            "optimizationRecommendations": {},
            "suggestionsForNextVideos": {}
        }
    }

async def run_youtube_batch_analysis(request) -> Dict[str, Any]:
    """
    Run the YouTube batch analysis logic, handling both cached and minimal analysis cases.
    """
    try:
        logger.info(f"Starting YouTube batch analysis for user {request.user_id}")
        token_response = await get_youtube_token(request.user_id)
        if not token_response or not token_response.get('success') or not token_response.get('data', {}).get('tokens'):
            logger.error("Could not fetch YouTube credentials")
            return {"status": "error", "error": "Could not fetch YouTube credentials"}
        
        cached_analyses = await get_cached_analyses(request.user_id, request.max_videos)
        analyses_map = {a.get('id'): a for a in cached_analyses} if cached_analyses else {}
        
        if cached_analyses:
            logger.info(f"Found {len(cached_analyses)} cached analyses for batch analysis")
            analyses_to_process = cached_analyses[:min(request.max_videos or 10, 10)]
        else:
            logger.warning(f"No cached analyses found for user {request.user_id}, falling back to video metadata.")
            
            # Fix: Properly handle the response structure from get_all_youtube_videos
            videos_response = await get_all_youtube_videos(request.user_id, request.channel_id)
            logger.info(f"Videos response structure: {type(videos_response)}")
            logger.info(f"Videos response success: {videos_response.get('success') if isinstance(videos_response, dict) else 'N/A'}")
            
            # Check if the response is successful and has data
            if not videos_response or not videos_response.get('success'):
                logger.error(f"Failed to fetch videos from Convex: {videos_response.get('error', 'Unknown error') if videos_response else 'No response'}")
                return {"status": "error", "error": "No video data found for this channel/user."}
            
            # Extract the actual video data from the response
            videos_data = videos_response.get('data', [])
            logger.info(f"Extracted videos data: {type(videos_data)}, count: {len(videos_data) if isinstance(videos_data, list) else 'N/A'}")
            
            if not isinstance(videos_data, list) or len(videos_data) == 0:
                logger.error("No video data found in Convex for this channel/user.")
                return {"status": "error", "error": "No video data found for this channel/user."}
            
            analyses_to_process = []
            for video in videos_data[:min(request.max_videos or 10, 10)]:
                formatted = format_video_for_batch_analysis(video)
                analyses_to_process.append(formatted)
            logger.info(f"Prepared {len(analyses_to_process)} videos with minimal analysis for batch agent.")
        
        # Fix: Handle the second call to get_all_youtube_videos with proper data extraction
        if cached_analyses and len(analyses_to_process) < (request.max_videos or 10):
            videos_response = await get_all_youtube_videos(request.user_id, request.channel_id)
            if videos_response and videos_response.get('success'):
                videos_data = videos_response.get('data', [])
                if isinstance(videos_data, list):
                    used_ids = set(a.get('id') for a in analyses_to_process)
                    for video in videos_data:
                        vid = video.get('id')
                        if vid not in used_ids and len(analyses_to_process) < min(request.max_videos or 10, 10):
                            formatted = format_video_for_batch_analysis(video)
                            analyses_to_process.append(formatted)
        
        batch_insights = analyze_video_batch(analyses_to_process)
        if not batch_insights:
            logger.error("Batch analysis agent returned no insights")
            return {"status": "error", "error": "Failed to generate batch analysis insights"}
        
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
        
        try:
            insights_array = format_insights_for_display(batch_insights)
        except Exception as format_error:
            logger.error(f"Failed to format insights for display: {str(format_error)}")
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
        
        optimizations = {
            "cachedPostsUsed": len([a for a in analyses_to_process if a.get('analysis', {}).get('performanceScore', 0) > 0]),
            "totalAvailable": len(analyses_to_process),
            "apiCallsSaved": 0,
            "rateLimited": False,
            "fallbackToCache": not bool(cached_analyses)
        }
        
        task_id = f"youtube-batch-{request.user_id}-{int(datetime.utcnow().timestamp())}"
        standardized_response = create_batch_analysis_response(
            platform="youtube",
            insights_array=insights_array,
            analyzed_count=len(analyses_to_process),
            requested_count=request.max_videos or 10,
            total_available=len(analyses_to_process),
            task_id=task_id,
            optimizations=optimizations
        )
        
        store_result = await store_youtube_batch_analysis(
            user_id=request.user_id,
            channel_id=request.channel_id,
            insights=standardized_response
        )
        
        if not store_result.get('success'):
            logger.warning(f"Failed to store batch analysis: {store_result}")
        else:
            logger.info("Batch analysis results stored successfully.")
        
        logger.info("YouTube batch analysis completed successfully.")
        return {
            "status": "success",
            "data": standardized_response
        }
    except Exception as e:
        logger.error(f"Error in YouTube batch analysis: {str(e)}")
        return {"status": "error", "error": str(e)} 