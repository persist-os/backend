from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
import os
from typing import Any, Dict
from app.convex_toolkit.api.youtube_convex import store_youtube_token, store_youtube_channel_data
from app.utility.task_enqueue import enqueue_task

from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials

router = APIRouter()

# Load config from environment
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET")
YOUTUBE_REDIRECT_URI = os.environ.get("YOUTUBE_REDIRECT_URI")
REQUIRED_SCOPES = os.environ.get("YOUTUBE_REQUIRED_SCOPES", "https://www.googleapis.com/auth/youtube.readonly").split(",")

class YouTubeOAuthPayload(BaseModel):
    code: str
    userId: str

def exchange_code_for_tokens(code: str, redirect_uri: str) -> Credentials:
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "redirect_uris": [redirect_uri],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token"
            }
        },
        scopes=REQUIRED_SCOPES
    )
    flow.redirect_uri = redirect_uri
    flow.fetch_token(code=code)
    return flow.credentials

def fetch_channel_info(credentials: Credentials) -> Dict[str, Any]:
    youtube = build('youtube', 'v3', credentials=credentials)
    request = youtube.channels().list(part='snippet,statistics', mine=True)
    response = request.execute()
    return response['items'][0] if response.get('items') else None

# Save access_token, refresh_token, expires_at, scope, and channel info linked to user_id using Convex API

@router.post("/youtube/oauth/callback")
async def youtube_oauth_callback(payload: YouTubeOAuthPayload, request: Request):
    """
    Handles YouTube OAuth callback:
    - Exchanges code for tokens
    - Validates required scopes
    - Fetches channel info
    - Stores tokens and channel data in Convex
    Returns clear JSON success or error.
    """
    try:
        # 1. Exchange code for tokens
        credentials = exchange_code_for_tokens(payload.code, redirect_uri=YOUTUBE_REDIRECT_URI)
        # 2. Validate required scopes
        if not all(scope in credentials.scopes for scope in REQUIRED_SCOPES):
            return {"success": False, "error": "Missing required scopes"}
        # 3. Fetch channel info
        channel = fetch_channel_info(credentials)
        if not channel:
            return {"success": False, "error": "No channel found"}
        # 4. Store tokens in Convex
        expires_at = int(credentials.expiry.timestamp()) if hasattr(credentials.expiry, 'timestamp') else int(credentials.expiry)
        token_result = store_youtube_token(
            user_id=payload.userId,
            access_token=credentials.token,
            refresh_token=credentials.refresh_token,
            expires_at=expires_at,
            token_type=getattr(credentials, 'token_type', None),
            scope=" ".join(credentials.scopes)
        )
        if not token_result.get('success', True):
            return {"success": False, "error": f"Failed to store YouTube token: {token_result.get('error')}"}
        # 5. Store channel data in Convex
        channel_result = store_youtube_channel_data(
            user_id=payload.userId,
            channel_data=channel
        )
        if not channel_result.get('success', True):
            return {"success": False, "error": f"Failed to store YouTube channel data: {channel_result.get('error')}"}
        # 6. Prepare credentials dict for enqueue_task
        creds_dict = {
            "access_token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "expires_at": expires_at,
            "token_type": getattr(credentials, 'token_type', None),
            "scope": " ".join(credentials.scopes)
        }
        # 7. Enqueue background task
        enqueue_result = enqueue_task(user_id=payload.userId, credentials=creds_dict, platform="youtube")
        # Successfully stored tokens and channel data, return success
        return {"success": True, "enqueue_result": str(enqueue_result)}
    except Exception as e:
        return {"success": False, "error": str(e)}