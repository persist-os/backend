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
    tags=["YouTube Profile"],
    responses={404: {"description": "Not found"}},
)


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

