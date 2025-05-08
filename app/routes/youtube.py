from fastapi import APIRouter, HTTPException, Body, Request
from pydantic import BaseModel, Field
from typing import Dict, Any
import logging

# Import the agent function and the response model
from app.agents.youtube.runner import run_youtube_agent
from app.convex_toolkit.api.youtube_convex import store_youtube_channel_data, get_youtube_token
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.youtube_toolkit.channel import fetch_youtube_profile

router = APIRouter(
    prefix="/youtube",
    tags=["YouTube Profile"],
    responses={404: {"description": "Not found"}},
)

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class TaskPayload(BaseModel):
    user_id: str = Field(..., description="User ID must be a valid identifier, not 'string'")
    
    @property
    def is_valid_user_id(self) -> bool:
        """Check if the user_id is valid and not a placeholder."""
        return self.user_id and self.user_id.strip() != "string"

from app.youtube_toolkit.channel import fetch_all_channel_videos
from app.convex_toolkit.api.youtube_convex import store_youtube_all_data

@router.post("/full-profile-collect")
async def collect_youtube_data(payload: TaskPayload, request: Request):
    """
    Fetches the YouTube channel profile and ALL channel videos for the user, and stores all data in Convex.
    """
    try:
        # Get credentials from Convex
        token_response = get_youtube_token(payload.user_id)
        print(f"Full token response: {token_response}")
        if not token_response.get('success'):
            return {"status": "error", "error": f"Failed to get YouTube credentials: {token_response.get('error')}"}
            
        tokens = token_response.get('data', {}).get('tokens', [])
        if not tokens:
            return {"status": "error", "error": "No tokens found in response"}
            
        # Get the first token from the array
        token = tokens[0]
        print(f"Using token: {token}")
        
        # Rebuild credentials from the token
        creds = rebuild_google_credentials({
            'access_token': token['accessToken'],
            'refresh_token': token['refreshToken'],
            'token_expiry': token['expiryDate'],
            'token_type': 'Bearer',
            'scope': token['scope']
        })

        logger.info(f"Fetching YouTube data for user_id: {payload.user_id}")
        
        youtube_channel = fetch_youtube_profile(creds)
        if not youtube_channel:
            return {"status": "error", "error": "No channel data found"}
            
        youtube_videos = fetch_all_channel_videos(creds, payload.user_id, max_results=None)
        if isinstance(youtube_videos, str) and youtube_videos.startswith("Error"):
            return {"status": "error", "error": youtube_videos}
            
        logger.info(f"Storing YouTube data for user_id: {payload.user_id}")
        # Store all data in Convex via a single endpoint (assumed to exist)
        store_result = store_youtube_all_data(payload.user_id, youtube_channel, youtube_videos)
        if not store_result.get('success', True):
            return {"status": "error", "error": f"Failed to store YouTube data: {store_result.get('error')}"}
            
        logger.info(f"Successfully stored YouTube data for user_id: {payload.user_id}")
        return {"status": "complete"}
        
    except Exception as e:
        logger.error(f"Error in collect_youtube_data for user_id {payload.user_id}: {str(e)}")
        return {"status": "error", "error": str(e)}

