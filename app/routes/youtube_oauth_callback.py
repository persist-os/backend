from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
import logging
from typing import Any, Dict
from app.convex_toolkit.api.youtube_convex import store_youtube_token, store_youtube_channel_data
from app.utility.task_enqueue import enqueue_task
from app.utility.google_credentials import get_credentials
from app.utility.collision_detection import check_youtube_collision, CollisionDetectionError
from app.config import YOUTUBE_SCOPES, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, BACKEND_URL
from app.utility.youtube_auth import exchange_code_for_youtube_tokens
from app.youtube_toolkit.channel import fetch_youtube_profile

from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
import base64, json
from app.config import FRONTEND_URL

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

router = APIRouter(tags=["Youtube"])

# Load config from environment
YOUTUBE_REDIRECT_URI = f"{BACKEND_URL.rstrip('/')}/youtube/oauth/callback"


class YouTubeOAuthPayload(BaseModel):
    code: str
    userId: str

# Save access_token, refresh_token, expires_at, scope, and channel info linked to user_id using Convex API

from fastapi import Query

@router.get("/youtube/oauth/callback")
async def youtube_oauth_callback(
    code: str = Query(..., description="OAuth code returned from YouTube"),
    state: str = Query(..., description="Opaque state for CSRF/user tracking"),
    request: Request = None
):
    """
    Handles YouTube OAuth callback:
    - Exchanges code for tokens
    - Validates required scopes
    - Fetches channel info
    - Stores tokens and channel data in Convex
    Returns clear JSON success or error.
    """
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    if not code or not state:
        logger.info("Missing code or state in query params.")
        return {"success": False, "error": "Missing code or state in query params."}
    # Decode state to extract userId
    try:
        state_data = json.loads(base64.b64decode(state).decode())
        user_id = state_data.get("userId")
    except Exception as e:
        logger.exception("Failed to decode state param: %s", str(e))
        return {"success": False, "error": "Invalid state parameter."}
    logger.info("Entered /youtube/oauth/callback endpoint for user_id=%s", user_id)
    try:
        # 1. Exchange code for tokens
        credentials = exchange_code_for_youtube_tokens(code, redirect_uri=YOUTUBE_REDIRECT_URI)
        logger.info("Successfully exchanged code for tokens for user_id=%s", user_id)
        # 2. Validate required scopes
        if not all(scope in credentials.scopes for scope in YOUTUBE_SCOPES):
            logger.info("Missing required scopes for user_id=%s. Provided scopes: %s", user_id, credentials.scopes)
            return {"success": False, "error": "Missing required scopes"}
        # 3. Fetch channel info
        channel = fetch_youtube_profile(credentials)
        if not channel:
            logger.info("No channel found for user_id=%s", user_id)
            return {"success": False, "error": "No channel found"}
        
        # 4. Check for collision before proceeding
        channel_id = channel.get('id')
        if not channel_id:
            logger.error("No channel ID found in channel data for user_id=%s", user_id)
            return {"success": False, "error": "Invalid channel data: missing channel ID"}
        
        logger.info(f"Checking YouTube collision for channel ID: {channel_id}")
        try:
            await check_youtube_collision(channel_id)
            logger.info(f"No collision detected for YouTube channel: {channel_id}")
        except CollisionDetectionError as e:
            logger.warning(f"YouTube collision detected for user_id={user_id}: {str(e)}")
            # Redirect to frontend with collision error
            error_message = str(e).replace(" ", "%20")
            redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings?error=account_already_connected&platform=youtube&message={error_message}&tab=integrations"
            return RedirectResponse(url=redirect_url, status_code=302)
        
        # 5. Store tokens in Convex
        expires_at = int(credentials.expiry.timestamp()) if hasattr(credentials.expiry, 'timestamp') else int(credentials.expiry)
        token_result = await store_youtube_token(
            user_id=user_id,
            access_token=credentials.token,
            refresh_token=credentials.refresh_token,
            expires_at=expires_at,
            token_type=getattr(credentials, 'token_type', None),
            scope=" ".join(credentials.scopes)
        )
        if not token_result.get('success', True):
            logger.info("Failed to store YouTube token for user_id=%s. Error: %s", user_id, token_result.get('error'))
            return {"success": False, "error": f"Failed to store YouTube token: {token_result.get('error')}"}
        logger.info("Successfully stored YouTube token for user_id=%s", user_id)
        # 6. Store channel data in Convex
        channel_result = await store_youtube_channel_data(
            user_id=user_id,
            channel_data=channel
        )
        if not channel_result.get('success', True):
            logger.info("Failed to store YouTube channel data for user_id=%s. Error: %s", user_id, channel_result.get('error'))
            return {"success": False, "error": f"Failed to store YouTube channel data: {channel_result.get('error')}"}
        logger.info("Successfully stored YouTube channel data for user_id=%s", user_id)
        # 7. Prepare credentials dict for enqueue_task
        # Get service account email for OIDC (from service account credentials)
        service_creds = get_credentials()
        client_email = getattr(service_creds, "service_account_email", None)
        if not client_email:
            logger.error("Service account email is missing in service credentials.")
            return {"success": False, "error": "Service account email is required but missing."}
        creds_dict = {
            "access_token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "expires_at": expires_at,
            "token_type": getattr(credentials, 'token_type', None),
            "scope": " ".join(credentials.scopes),
            "client_email": client_email
        }
        # 8. Enqueue background task with logging
        logger.info(f"Enqueuing YouTube background task for user_id={user_id} with credentials keys: {list(creds_dict.keys())}")
        enqueue_result = enqueue_task(user_id=user_id, platform="youtube")
        # Log the result in detail (task name/id if available)
        task_name = getattr(enqueue_result, 'name', None)
        logger.info(f"Enqueue result: {enqueue_result!r}")
        if task_name:
            logger.info(f"Cloud Task successfully enqueued with name: {task_name}")
        else:
            logger.warning("Cloud Task enqueued, but no task name found in response.")
        # Successfully stored tokens and channel data, return success
        logger.info("OAuth flow and enqueue completed successfully for user_id=%s", user_id)
        # 9. Redirect to frontend/settings integrations tab on success
        redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings?success=youtube_connected&tab=integrations"
        return RedirectResponse(url=redirect_url, status_code=302)
    except Exception as e:
        # Use user_id if available, else log without
        if 'user_id' in locals():
            logger.exception("Exception in /youtube/oauth/callback for user_id=%s: %s", user_id, str(e))
        else:
            logger.exception("Exception in /youtube/oauth/callback: %s", str(e))
        return {"success": False, "error": str(e)}