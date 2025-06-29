from fastapi import APIRouter, HTTPException, Body, Request
from pydantic import BaseModel, Field
from typing import Dict, Any
import logging

# Import the agent function and the response model
from app.agents.youtube.runner import run_youtube_agent
from app.convex_toolkit.core import ConvexToolkit
from app.instagram_toolkit import credentials
from app.youtube_toolkit.credentials import rebuild_google_credentials
from app.youtube_toolkit.channel import fetch_youtube_profile
from app.utility.gmail_auth import (
    get_credentials_from_tokens
)
import json

router = APIRouter(
    prefix="/youtube",
    tags=["Youtube"],
    responses={404: {"description": "Not found"}},
)

# Set up logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class TaskPayload(BaseModel):
    user_id: str = Field(..., description="User ID must be a valid identifier, not 'string'")
    refresh: bool = Field(default=False, description="Set to True if this is a refresh (not first pull)")
    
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
    If payload.refresh is True, this is a refresh and captions will NOT be fetched.
    If payload.refresh is False or not provided, this is a first pull and captions will be fetched.
    """
    toolkit = ConvexToolkit()
    try:
        # Get credentials from Convex via toolkit
        tokens_result = await toolkit.get_youtube_token(payload.user_id)
        import json
        if isinstance(tokens_result, str):
            try:
                tokens_result = json.loads(tokens_result)
            except Exception as e:
                logger.error(f"Failed to parse token response as JSON: {tokens_result}")
                return {"status": "error", "error": f"Invalid token response: {tokens_result}"}
        if not tokens_result.get('success', True):
            logger.error(f"No Youtube credentials found in Convex for user_id={payload.user_id}")
            logger.error(f"Full token response: {tokens_result}")
            return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
        tokens = tokens_result.get('tokens')
        if not tokens:
            logger.error(f"No tokens found in Convex response for user_id={payload.user_id}")
            logger.error(f"Full token response: {tokens_result}")
            return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
        if isinstance(tokens, list):
            if not tokens:
                logger.error(f"Token list is empty for user_id={payload.user_id}")
                return {"status": "error", "error": "No Youtube credentials found in Convex. User may need to authorize Gmail access first."}
            tokens = tokens[0]
        logger.info(f"Raw tokens fetched from Convex: {tokens}")
        # Convex may return tokens as 'token' inside the dict, so extract if present
        if 'token' in tokens:
            tokens = tokens['token']
            logger.info(f"Extracted 'token' subfield from Convex response: {tokens}")
        # Use the same credential logic as youtube_refresh.py
        from app.youtube_toolkit.credentials import get_youtube_credentials
        creds = await get_youtube_credentials(payload.user_id)
        logger.info(f"Fetching YouTube data for user_id: {payload.user_id}")
        youtube_channel = fetch_youtube_profile(creds)
        if not youtube_channel or not isinstance(youtube_channel, dict):
            logger.error(f"No channel data found or channel data is not a dict for user_id={payload.user_id}: {youtube_channel}")
            return {"status": "error", "error": "No channel data found"}
        # Only fetch captions on first pull, not on refresh
        is_refresh = bool(payload.refresh)
        include_captions = not is_refresh
        youtube_videos = fetch_all_channel_videos(
            creds,
            payload.user_id,
            max_results=None,
            include_captions=include_captions,
            include_comments=True,
            is_refresh=is_refresh
        )
        if isinstance(youtube_videos, str) and youtube_videos.startswith("Error"):
            logger.error(f"Error fetching YouTube videos for user_id={payload.user_id}: {youtube_videos}")
            return {"status": "error", "error": youtube_videos}
        # Unwrap if fetch_all_channel_videos returns a dict with 'videos' key
        if isinstance(youtube_videos, dict) and 'videos' in youtube_videos:
            logger.info(f"Unwrapping 'videos' key from fetch_all_channel_videos result for user_id={payload.user_id}")
            youtube_videos = youtube_videos['videos']
        if not youtube_videos or not isinstance(youtube_videos, list):
            logger.error(f"No videos data found or videos data is not a list for user_id={payload.user_id}: {youtube_videos}")
            return {"status": "error", "error": "No videos data found"}
        logger.info(f"Storing YouTube data for user_id: {payload.user_id}")
        logger.info(f"[collect_youtube_data] Payload to Convex: user_id={payload.user_id}, channel_data keys={list(youtube_channel.keys()) if isinstance(youtube_channel, dict) else 'N/A'}, videos_data count={len(youtube_videos) if isinstance(youtube_videos, list) else 'N/A'}")
        # Store all data in Convex via toolkit
        store_result_str = await store_youtube_all_data(payload.user_id, youtube_channel, youtube_videos)
        logger.info(f"[collect_youtube_data] Convex response: {store_result_str}")
        store_result = json.loads(store_result_str) if isinstance(store_result_str, str) else store_result_str
        if not store_result.get('success', True):
            error_msg = store_result.get('error') or "Unknown error from Convex"
            logger.error(f"Failed to store YouTube data for user_id={payload.user_id}: {error_msg}")
            return {"status": "error", "error": f"Failed to store YouTube data: {error_msg}"}
        logger.info(f"Successfully stored YouTube data for user_id: {payload.user_id}")
        return {"status": "complete"}
    except Exception as e:
        logger.error(f"Error in collect_youtube_data for user_id {payload.user_id}: {str(e)}", exc_info=True)
        return {"status": "error", "error": str(e)}

