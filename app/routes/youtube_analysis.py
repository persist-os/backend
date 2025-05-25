
from fastapi import APIRouter, HTTPException, status, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from app.agents.youtube.runner import run_youtube_agent
from app.convex_toolkit.api.youtube_convex import store_youtube_channel_data
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.youtube_toolkit.channel import fetch_youtube_profile

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)


class YouTubeAnalysisRequest(BaseModel):
    """Request model for YouTube analysis."""
    video_url: str = Field(..., description="The URL of the YouTube video to analyze.")
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "video_url": "https://www.youtube.com/watch",
                    "user_id": "user123"
                }
            ]
        }
    }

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
            
        return {"status": "success", "data": result}
        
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