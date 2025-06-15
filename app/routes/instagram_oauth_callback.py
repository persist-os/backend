from fastapi import APIRouter, Request, HTTPException, status, Body
from fastapi.responses import RedirectResponse
import logging
import base64
import json
from typing import Dict, Any, Optional
from app.instagram_toolkit.instagram_api import exchange_code_for_token
from app.utility.task_enqueue import enqueue_task
from app.utility.instagram_auth import create_instagram_auth_url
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
    - Enqueues background task for data collection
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
            
            # 2. Enqueue background task for data collection
            logger.info(f"Enqueuing Instagram background task for user_id={user_id}")

            enqueue_result = enqueue_task(
                user_id=user_id,
                platform="instagram",
                token_data={
                    "access_token": access_token,
                    "instagram_id": user_instagram_id,
                    "token_result": token_result
                }
            )
            
            task_name = getattr(enqueue_result, "name", None)
            if task_name:
                logger.info(f"Successfully enqueued Instagram task: {task_name}")
            
            # 3. Redirect to frontend /settings on success
            redirect_url = f"{FRONTEND_URL.rstrip('/')}/settings"
            return RedirectResponse(url=redirect_url, status_code=302)

        except Exception as e:
            logger.exception(f"Error in Instagram OAuth callback for user_id={user_id}: {e}")
            return {"success": False, "error": str(e)}

    except Exception as e:
        logger.exception(f"Error in Instagram OAuth callback for user_id={user_id}: {e}")
        return {"success": False, "error": str(e)}

@router.post("/instagram/auth-url")
async def get_instagram_auth_url(request: Dict[str, Any] = Body(...)):
    """
    Generate an Instagram OAuth URL for the user to authenticate with.
    
    Request body should include:
    {
        "userId": "convex-user-id"
    }
    """
    logger.info(f"[/instagram/auth-url] Incoming request body: {request}")
    try:
        user_id = request.get("userId")
        logger.info(f"[/instagram/auth-url] user_id: {user_id}")
        if not user_id:
            logger.error(f"[/instagram/auth-url] Missing userId in request: {request}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="userId is required"
            )
        # Generate Instagram auth URL
        auth_url = create_instagram_auth_url(user_id)
        logger.info(f"[/instagram/auth-url] Returning auth_url: {auth_url}")
        return {
            "status": "success",
            "auth_url": auth_url
        }
    except Exception as e:
        logger.exception(f"[/instagram/auth-url] Error generating Instagram auth URL. Request: {request} Exception: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )