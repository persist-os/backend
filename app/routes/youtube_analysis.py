
from fastapi import APIRouter, Depends, HTTPException, status, Form, Body
from typing import Dict, Any
from pydantic import BaseModel, Field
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

@router.post("/analyze", response_model=str)
async def analyze_youtube_video(request: YouTubeAnalysisRequest):
    """
    Analyzes a YouTube video using the YouTube agent.
    Receives the video URL and user ID, triggers the analysis process,
    and returns the agent's output as a plain string.
    """
    print(f"Received YouTube analysis request for URL: {request.video_url}, User: {request.user_id}")
    try:
        analysis_result = run_youtube_agent(
            video_url=request.video_url,
            user_id=request.user_id
        )
        # If the agent returned an error dictionary, raise HTTPException
        if isinstance(analysis_result, dict) and "error" in analysis_result:
            error_msg = analysis_result["error"]
            print(f"Analysis failed: {error_msg}")
            status_code = 400 if "Could not extract video ID" in error_msg else 500
            raise HTTPException(status_code=status_code, detail=error_msg)
        # If the agent returned a dict, convert to string for output
        if isinstance(analysis_result, dict):
            return str(analysis_result)
        # Otherwise, return the string output directly
        return analysis_result
    except HTTPException as http_exc:
        raise http_exc
    except Exception as e:
        print(f"An unexpected error occurred during YouTube analysis: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"An unexpected error occurred during analysis: {str(e)}"
        )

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