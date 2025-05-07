from fastapi import APIRouter, Request, HTTPException, status
from fastapi.responses import RedirectResponse
import logging
import base64
import json
from typing import Dict, Any, Optional
from app.instagram_toolkit.instagram_api import exchange_code_for_token
from app.convex_toolkit.api.insta_convex import update_instagram_token, store_instagram_full_profile
from app.instagram_toolkit.channel import fetch_instagram_profile
from app.utility.task_enqueue import enqueue_task
from app.config import (
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI,
    FRONTEND_URL
)

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("/instagram/oauth/callback")
async def instagram_oauth_callback(request: Request):
    """
    Handles Instagram OAuth callback:
    - Exchanges code for tokens
    - Stores tokens in Convex
    - Fetches and stores Instagram profile and media data
    - Enqueues background task for full data collection
    Returns clear JSON success or error.
    """
    # Get code and state from query parameters
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    
    if not code or not state:
        logger.info("Missing code or state in query params")
        return {"success": False, "error": "Missing code or state in query params"}
    
    # Decode state to extract userId
    try:
        state_data = json.loads(base64.b64decode(state).decode())
        user_id = state_data.get("userId")
        
        if not user_id:
            logger.error("No userId found in state parameter")
            return {"success": False, "error": "Invalid state parameter: missing userId"}
    except Exception as e:
        logger.exception(f"Failed to decode state param: {e}")
        return {"success": False, "error": "Invalid state parameter format"}
    
    logger.info(f"Received Instagram OAuth callback for user_id={user_id}")
    
    try:
        # 1. Exchange code for tokens
        token_result = await exchange_code_for_token(
            code=code,
            client_id=INSTAGRAM_CLIENT_ID,
            client_secret=INSTAGRAM_CLIENT_SECRET,
            redirect_uri=INSTAGRAM_REDIRECT_URI
        )
        
        # Extract token info
        access_token = token_result["access_token"]
        user_instagram_id = token_result["user_id"]
        expires_in = token_result.get("expires_in")
        
        # Calculate expires_at from expires_in (if available)
        expires_at = None
        if expires_in:
            import time
            expires_at = int(time.time()) + int(expires_in)
        
        logger.info(f"Successfully exchanged code for token for user_id={user_id}")
        
        # 2. Store token in Convex
        # Extract scope from token_result or use empty array
        scope = token_result.get("scope", "").split(" ") if isinstance(token_result.get("scope"), str) else []
        refresh_token = token_result.get("refresh_token", "")
        
        token_store_result = update_instagram_token(
            user_id=user_id,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at or 0,
            scope=scope
        )
        
        if not token_store_result.get("success", False):
            logger.error(f"Failed to store Instagram token: {token_store_result.get('error')}")
            return {"success": False, "error": f"Failed to store token: {token_store_result.get('error')}"}
        
        logger.info(f"Successfully stored Instagram token for user_id={user_id}")
        
        # 3. Fetch basic profile data
        credentials = {"access_token": access_token}
        profile_data = await fetch_instagram_profile(credentials)
        
        # 4. Store profile data
        user_profile = profile_data.get("user", {})
        media_posts = profile_data.get("media", [])
        
        profile_store_result = store_instagram_all_data(
            user_id=user_id,
            profile=user_profile,
            posts=media_posts,
            stories=None,  # Currently not fetched
            reels=None     # Currently not fetched
        )
        
        if not profile_store_result.get("success", False):
            logger.warning(f"Failed to store Instagram profile: {profile_store_result.get('error')}")
            # Continue despite this error
        else:
            logger.info(f"Successfully stored Instagram profile for user_id={user_id}")
        
        # 5. Prepare credentials dict for background task
        creds_dict = {
            "access_token": access_token,
            "user_id": user_instagram_id,
            "expires_at": expires_at
        }
        
        # 6. Enqueue background task for full data collection
        logger.info(f"Enqueuing Instagram background task for user_id={user_id}")
        
        enqueue_result = enqueue_task(
            user_id=user_id,
            credentials=creds_dict,
            platform="instagram"
        )
        
        task_name = getattr(enqueue_result, "name", None)
        if task_name:
            logger.info(f"Successfully enqueued Instagram task: {task_name}")
        
        # 7. Redirect to frontend /settings on success
        redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings"
        return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)

    except Exception as e:
        logger.exception(f"Error in Instagram OAuth callback for user_id={user_id}: {e}")
        return {"success": False, "error": str(e)}