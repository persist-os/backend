from fastapi import APIRouter, HTTPException, status, Request, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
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
        # Run the agent asynchronously with the provided user ID
        result = await run_youtube_agent(
            video_url=video_request.video_url,
            user_id=video_request.user_id
        )
        
        if "error" in result:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"error": result["error"]}
            )
        
        # Prepare response based on requested format
        response_data = {"status": "success", "data": result}
        
        # Add markdown version if requested
        if video_request.format in ["markdown", "both"]:
            try:
                
                markdown_content = clean_analysis_insights(
                    insights_data=result
                )
                
                print(f"DEBUG: Markdown: {markdown_content}")
                
                if video_request.format == "markdown":
                    return {"status": "success", "markdown": markdown_content}
                else:  # both
                    response_data["markdown"] = markdown_content
            except Exception as e:
                # If markdown conversion fails, log detailed error
                print(f"ERROR: Markdown conversion failed: {str(e)}")
                print(f"ERROR: Exception type: {type(e)}")
                import traceback
                print(f"ERROR: Full traceback: {traceback.format_exc()}")
                
                # For markdown-only requests, return the error instead of falling back to JSON
                if video_request.format == "markdown":
                    return {
                        "status": "error", 
                        "error": f"Markdown conversion failed: {str(e)}",
                        "fallback_data": result
                    }
                # For "both" requests, continue with just JSON
        
        return response_data
        
    except HTTPException as http_exc:
        # Re-raise HTTPException to ensure FastAPI handles it correctly
        raise http_exc
        
    except Exception as e:
        # Catch any other unexpected errors during the process
        error_msg = f"An unexpected error occurred during YouTube analysis: {str(e)}"
        print(error_msg)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_msg
        )