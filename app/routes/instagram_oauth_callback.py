from fastapi import APIRouter, Request, HTTPException, status
from fastapi.responses import RedirectResponse
import logging
import base64
import json
from typing import Dict, Any, Optional
from app.instagram_toolkit.instagram_api import exchange_code_for_token
from app.convex_toolkit.api.insta_convex import update_instagram_token, store_instagram_profile_data
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.utility.task_enqueue import enqueue_task
from app.config import (
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI,
    FRONTEND_URL
)

router = APIRouter(tags=["Instagram"])
logger = logging.getLogger(__name__)

from fastapi import Query

@router.get("/instagram/oauth/callback")
async def instagram_oauth_callback(
    code: str = Query(..., description="OAuth code returned from Instagram"),
    state: str = Query(..., description="Opaque state for CSRF/user tracking"),
    request: Request = None
):
    """
    Handles Instagram OAuth callback:
    - Exchanges code for tokens
    - Stores tokens in Convex
    - Fetches and stores Instagram profile and media data
    - Enqueues background task for full data collection
    Returns clear JSON success or error.
    """
    logger.info("=== Instagram OAuth Callback Received ===")
    
    # Log the full request URL and query parameters
    logger.info("[instagram_oauth_callback] Full request URL: %s", request.url)
    logger.info("[instagram_oauth_callback] Query parameters: %s", request.query_params)
    
    # Get code and state from query parameters
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    
    logger.info("[instagram_oauth_callback] Received code length: %d", len(code) if code else 0)
    logger.info("[instagram_oauth_callback] Received state length: %d", len(state) if state else 0)
    logger.info("[instagram_oauth_callback] Using redirect URI: %s", INSTAGRAM_REDIRECT_URI)
    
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
        try:
            token_result = await exchange_code_for_token(
                code=code,
                client_id=INSTAGRAM_CLIENT_ID,
                client_secret=INSTAGRAM_CLIENT_SECRET,
                redirect_uri=INSTAGRAM_REDIRECT_URI
            )
            
            logger.info(f"Token exchange result for user_id={user_id}: {token_result}")
            
            # Validate token result
            if not token_result or isinstance(token_result, dict) and token_result.get("error"):
                error_msg = token_result.get("error") if isinstance(token_result, dict) else "Invalid token response"
                logger.error(f"Token exchange failed for user_id={user_id}: {error_msg}")
                return {"success": False, "error": f"Token exchange failed: {error_msg}"}
            
            # Extract token info
            access_token = token_result.get("access_token")
            user_instagram_id = token_result.get("user_id")
            
            if not access_token or not user_instagram_id:
                logger.error(f"Missing required token data for user_id={user_id}. Access token: {bool(access_token)}, Instagram ID: {bool(user_instagram_id)}")
                return {"success": False, "error": "Missing required token data"}
            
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
            
            token_store_result = await update_instagram_token(
                user_id=user_id,
                account_id=user_instagram_id,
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
            profile_data = await fetch_user_data(access_token)
            logger.info(f"Fetched profile data for user_id={user_id}: {profile_data}")

            # Validate profile data before storing
            if not profile_data or not isinstance(profile_data, dict):
                logger.error(f"Invalid profile data format for user_id={user_id}: {profile_data}")
                return {"success": False, "error": "Invalid profile data format"}

            if not profile_data.get("id"):
                logger.error(f"Missing profile ID in data for user_id={user_id}: {profile_data}")
                return {"success": False, "error": "Missing profile ID in data"}

            if not profile_data.get("username"):
                logger.error(f"Missing username in profile data for user_id={user_id}: {profile_data}")
                return {"success": False, "error": "Missing username in profile data"}

            # Store profile data in Convex for quick reference (new contract)
            profile_store_result = await store_instagram_profile_data(
                user_id=user_id,
                instagram_id=user_instagram_id,
                profile_data=profile_data,
                username=profile_data.get("username")
            )
            if not profile_store_result.get("success", False):
                logger.error(f"Failed to store Instagram profile: {profile_store_result.get('error')}")
                return {"success": False, "error": f"Failed to store profile: {profile_store_result.get('error')}"}
            logger.info(f"Successfully stored Instagram profile for user_id={user_id}")
            
            # 6. Enqueue background task for full data collection
            logger.info(f"Enqueuing Instagram background task for user_id={user_id}")

            enqueue_result = enqueue_task(
                user_id=user_id,
                platform="instagram"
            )
            
            task_name = getattr(enqueue_result, "name", None)
            if task_name:
                logger.info(f"Successfully enqueued Instagram task: {task_name}")
            
            # 7. Redirect to frontend /settings on success
            redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings"
            return RedirectResponse(url=redirect_url, status_code=302)

        except Exception as e:
            logger.exception(f"Error in Instagram OAuth callback for user_id={user_id}: {e}")
            return {"success": False, "error": str(e)}

    except Exception as e:
        logger.exception(f"Error in Instagram OAuth callback for user_id={user_id}: {e}")
        return {"success": False, "error": str(e)}