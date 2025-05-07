from fastapi import APIRouter, HTTPException, Body, Request
from pydantic import BaseModel, Field
from typing import Dict, Any

# Import the agent function and the response model
from app.agents.youtube.runner import run_youtube_agent
from app.convex_toolkit.api.youtube_convex import store_youtube_channel_data
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.youtube_toolkit.channel import fetch_youtube_profile

router = APIRouter(
    prefix="/youtube",
    tags=["YouTube Analysis"],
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

YouTubeAnalysisResult = Dict[str, Any]

class TaskPayload(BaseModel):
    user_id: str
    credentials: dict

from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.convex_toolkit.api.youtube_convex import store_youtube_all_data

@router.post("/full-profile-collect")
async def collect_youtube_data(payload: TaskPayload, request: Request):
    """
    Fetches the YouTube channel profile and ALL channel videos for the user, and stores all data in Convex.
    """
    try:
        creds = rebuild_google_credentials(payload.credentials)
        youtube_channel = fetch_youtube_profile(creds)
        if not youtube_channel:
            return {"status": "error", "error": "No channel data found"}
        youtube_videos = fetch_all_channel_videos(creds, payload.user_id, max_results=None)
        if isinstance(youtube_videos, str) and youtube_videos.startswith("Error"):
            return {"status": "error", "error": youtube_videos}
        # Store all data in Convex via a single endpoint (assumed to exist)
        store_result = store_youtube_all_data(payload.user_id, youtube_channel, youtube_videos)
        if not store_result.get('success', True):
            return {"status": "error", "error": f"Failed to store YouTube data: {store_result.get('error')}"}
        return {"status": "complete"}
    except Exception as e:
        return {"status": "error", "error": str(e)}


@router.post("/analyze", response_model=YouTubeAnalysisResult)
async def analyze_youtube_video(request: YouTubeAnalysisRequest):
    """
    Analyzes a YouTube video using the YouTube agent.

    Receives the video URL and user ID, triggers the analysis process,
    and returns the structured analysis results or an error message.
    """
    print(f"Received YouTube analysis request for URL: {request.video_url}, User: {request.user_id}")
    try:
        # Call the agent function from youtube.py
        analysis_result = run_youtube_agent(
            video_url=request.video_url,
            user_id=request.user_id
        )

        # Check if the agent returned an error dictionary
        if isinstance(analysis_result, dict) and "error" in analysis_result:
            error_msg = analysis_result["error"]
            print(f"Analysis failed: {error_msg}")
            # Determine appropriate status code - 400 for bad URL, 500 for agent/processing errors
            status_code = 400 if "Could not extract video ID" in error_msg else 500
            raise HTTPException(status_code=status_code, detail=error_msg)

        print("Analysis successful.")
        return analysis_result

    except HTTPException as http_exc:
        # Re-raise HTTPException to ensure FastAPI handles it correctly
        raise http_exc
    except Exception as e:
        # Catch any other unexpected errors during the process
        print(f"An unexpected error occurred during YouTube analysis: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"An unexpected error occurred during analysis: {str(e)}"
        )