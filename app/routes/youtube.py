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
        # Normalize Convex keys (camelCase) to expected snake_case
        normalized_tokens = {
            'access_token': tokens.get('access_token') or tokens.get('accessToken'),
            'refresh_token': tokens.get('refresh_token') or tokens.get('refreshToken'),
            'expiry_date': tokens.get('expiry_date') or tokens.get('expiryDate'),
            'scope': tokens.get('scope', ''),
            'token_type': tokens.get('token_type') or tokens.get('tokenType', 'Bearer'),
        }
        if not normalized_tokens['access_token'] or not normalized_tokens['refresh_token']:
            logger.error(f"Token data missing required keys: {normalized_tokens}")
            return {"status": "error", "error": "Youtube token data missing required fields from Convex. User may need to re-authorize Gmail access."}
        # Create credentials from tokens
        logger.info(f"Creating credentials from tokens for user_id={payload.user_id}")
        creds = get_credentials_from_tokens(
            access_token=normalized_tokens['access_token'],
            refresh_token=normalized_tokens['refresh_token']
        )
        logger.info(f"Fetching YouTube data for user_id: {payload.user_id}")
        youtube_channel = fetch_youtube_profile(creds)
        if not youtube_channel:
            return {"status": "error", "error": "No channel data found"}
        youtube_videos = fetch_all_channel_videos(creds, payload.user_id, max_results=None)
        if isinstance(youtube_videos, str) and youtube_videos.startswith("Error"):
            return {"status": "error", "error": youtube_videos}
        logger.info(f"Storing YouTube data for user_id: {payload.user_id}")
        # Store all data in Convex via toolkit
        store_result_str = await store_youtube_all_data(payload.user_id, youtube_channel, youtube_videos)
        store_result = json.loads(store_result_str) if isinstance(store_result_str, str) else store_result_str
        if not store_result.get('success', True):
            return {"status": "error", "error": f"Failed to store YouTube data: {store_result.get('error')}"}
        logger.info(f"Successfully stored YouTube data for user_id: {payload.user_id}")
        return {"status": "complete"}
    except Exception as e:
        logger.error(f"Error in collect_youtube_data for user_id {payload.user_id}: {str(e)}")
        return {"status": "error", "error": str(e)}

