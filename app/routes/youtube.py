from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field
from typing import Dict, Any

# Import the agent function and the response model
from app.agents.youtube import run_youtube_agent, YouTubeAnalysisResponse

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
                    "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "user_id": "user123"
                }
            ]
        }
    }

# Define a response model. Using Dict for flexibility as run_youtube_agent can return error dicts.
# Alternatively, you could refine run_youtube_agent to always raise exceptions on error
# and use YouTubeAnalysisResponse here.
YouTubeAnalysisResult = Dict[str, Any]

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