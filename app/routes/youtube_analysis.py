from fastapi import APIRouter, HTTPException, status, Request, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
import logging
from pydantic import BaseModel, Field
from app.agents.youtube.runner import run_youtube_agent
from app.convex_toolkit.api.youtube_convex import store_youtube_channel_data, store_youtube_video_data, get_youtube_token
from app.convex_toolkit.api.youtube_analysis import store_video_analysis, get_video_analysis, get_all_video_analyses
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.youtube_toolkit.channel import fetch_youtube_profile
from app.utility.json_to_markdown import clean_analysis_insights
from app.auth.auth_service import AuthService
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from app.agents.chat_engine.user_info_fetcher import get_user_info, format_user_info

# Set up logging for YouTube analysis routes
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)


class YouTubeAnalysisRequest(BaseModel):
    """Request model for YouTube analysis."""
    video_url: str = Field(..., description="The URL of the YouTube video to analyze.")
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    format: Optional[str] = Field(default="markdown", description="Response format: 'json', 'markdown', or 'both'")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "video_url": "https://www.youtube.com/watch",
                    "user_id": "user123",
                    "format": "markdown"
                }
            ]
        }
    }

class YouTubeRefreshRequest(BaseModel):
    video_id: str = Field(..., description="The YouTube video ID to refresh.")
    video_url: str = Field(..., description="The YouTube video URL to refresh.")

@router.post("/analyze", response_model=Dict[str, Any])
async def analyze_youtube_video(
    video_request: YouTubeAnalysisRequest,
    background_tasks: BackgroundTasks,
    request: Request
):
    """
    Analyze a YouTube video URL using the YouTube agent.
    
    This endpoint accepts a YouTube video URL and user ID, then returns an analysis 
    of the video's content, engagement metrics, and other relevant information.
    
    Args:
        video_request: The request payload containing the YouTube video URL and user ID
        background_tasks: FastAPI background tasks for async processing
        request: The incoming request object
        
    Returns:
        Dict containing the analysis result or error details
    """
    try:
        logger.info(f"Starting YouTube video analysis for user: {video_request.user_id}, video: {video_request.video_url}")
        
        # Fetch user and persona context
        logger.info(f"Fetching user and persona context for user_id: {video_request.user_id}")
        user_info = await get_user_info(video_request.user_id)
        
        if user_info:
            logger.info(f"User info retrieved successfully. Structure: {type(user_info)}")
            logger.info(f"User info keys: {list(user_info.keys()) if isinstance(user_info, dict) else 'Not a dict'}")
            
            # Log user data
            user_data = user_info.get('user') if isinstance(user_info, dict) else None
            if user_data:
                logger.info(f"User data found: name={user_data.get('name')}, email={user_data.get('email')}")
            else:
                logger.warning("No user data found in user_info")
            
            # Log persona data
            persona_data = user_info.get('persona') if isinstance(user_info, dict) else None
            if persona_data:
                logger.info(f"Persona data found: type={type(persona_data)}")
                if isinstance(persona_data, dict):
                    logger.info(f"Persona keys: {list(persona_data.keys())}")
                    logger.debug(f"Persona content: {persona_data}")
                elif isinstance(persona_data, list):
                    logger.info(f"Persona list with {len(persona_data)} items")
            else:
                logger.warning("No persona data found in user_info")
        else:
            logger.warning(f"No user info retrieved for user_id: {video_request.user_id}")
        
        # Format user context for agent
        agent_context = None
        if user_info:
            logger.info("Formatting user info for agent context")
            agent_context = format_user_info("", user_info)
            logger.info(f"Formatted agent context length: {len(agent_context)} characters")
            logger.debug(f"Agent context preview: {agent_context[:300]}...")
        else:
            logger.warning("No user context will be provided to agent")
        
        # Run the agent asynchronously with the provided user ID and context
        logger.info("Calling run_youtube_agent with context")
        result = await run_youtube_agent(
            video_url=video_request.video_url,
            user_id=video_request.user_id,
            agent_context=agent_context
        )
        
        logger.info(f"Agent completed. Result type: {type(result)}")
        logger.info(f"Result keys: {list(result.keys()) if isinstance(result, dict) else 'Not a dict'}")
        
        if "error" in result:
            logger.error(f"Agent returned error: {result['error']}")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"error": result["error"]}
            )
        
        # Prepare response based on requested format
        response_data = {"status": "success", "data": result}
        
        # Add markdown version if requested
        if video_request.format in ["markdown", "both"]:
            try:
                logger.info(f"Converting analysis to markdown format: {video_request.format}")
                
                markdown_content = clean_analysis_insights(
                    insights_data=result
                )
                
                logger.info(f"Markdown conversion successful. Length: {len(markdown_content)} characters")
                logger.debug(f"Markdown preview: {markdown_content[:200]}...")
                
                if video_request.format == "markdown":
                    return {"status": "success", "markdown": markdown_content}
                else:  # both
                    response_data["markdown"] = markdown_content
            except Exception as e:
                # If markdown conversion fails, log detailed error
                logger.error(f"Markdown conversion failed: {str(e)}", exc_info=True)
                
                # For markdown-only requests, return the error instead of falling back to JSON
                if video_request.format == "markdown":
                    return {
                        "status": "error", 
                        "error": f"Markdown conversion failed: {str(e)}",
                        "fallback_data": result
                    }
                # For "both" requests, continue with just JSON
        
        logger.info("YouTube analysis completed successfully")
        return response_data
        
    except HTTPException as http_exc:
        logger.error(f"HTTP exception in YouTube analysis: {http_exc.detail}")
        # Re-raise HTTPException to ensure FastAPI handles it correctly
        raise http_exc
        
    except Exception as e:
        # Catch any other unexpected errors during the process
        error_msg = f"An unexpected error occurred during YouTube analysis: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_msg
        )