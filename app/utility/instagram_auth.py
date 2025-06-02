import logging
from typing import Dict, Any, Optional
from fastapi import Form, Body, HTTPException, status
from app.instagram_toolkit.instagram_api import exchange_code_for_token
from app.config import (
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI,
    BACKEND_URL
)

logger = logging.getLogger(__name__)

# Instagram Authentication Constants
INSTAGRAM_GRAPH_URL = "https://graph.instagram.com"
INSTAGRAM_API_URL = "https://www.instagram.com"

# Instagram Business Scopes - Required for business account integration
INSTAGRAM_SCOPES = [
    "instagram_business_basic",          # Access basic business profile info
    "instagram_business_manage_messages", # Read and respond to messages
    "instagram_business_manage_comments", # Manage comments
    "instagram_business_content_publish", # Publish content
    "instagram_business_manage_insights"  # Access insights and metrics
]

def create_instagram_auth_url(user_id: str) -> str:
    logger.info(f"[create_instagram_auth_url] Called with user_id={user_id}")
    """
    Creates an Instagram authentication URL with required scopes and state.
    
    Args:
        user_id: The user ID to include in the state parameter
        
    Returns:
        URL to redirect the user to for Instagram OAuth
    """
    import base64
    import json
    
    # Create state parameter with user ID
    state_data = {"userId": user_id}
    state = base64.b64encode(json.dumps(state_data).encode()).decode()

    logger.info(f"[create_instagram_auth_url] Using INSTAGRAM_CLIENT_ID={INSTAGRAM_CLIENT_ID}")
    logger.info(f"[create_instagram_auth_url] Using INSTAGRAM_REDIRECT_URI={INSTAGRAM_REDIRECT_URI}")
    logger.info("[create_instagram_auth_url] INSTAGRAM_REDIRECT_URI type: %s", 
             type(INSTAGRAM_REDIRECT_URI))
    logger.info("[create_instagram_auth_url] INSTAGRAM_REDIRECT_URI length: %d", 
                len(INSTAGRAM_REDIRECT_URI) if INSTAGRAM_REDIRECT_URI else 0)
    # Build authentication URL
    scopes = ",".join(INSTAGRAM_SCOPES)
    auth_url = (
        f"{INSTAGRAM_API_URL}/oauth/authorize"
        f"?enable_fb_login=0"
        f"&force_authentication=1"
        f"&client_id={INSTAGRAM_CLIENT_ID}"
        f"&redirect_uri={INSTAGRAM_REDIRECT_URI}"
        f"&response_type=code"
        f"&scope={scopes}"
        f"&state={state}"
    )
    logger.info(f"[create_instagram_auth_url] Generated auth_url: {auth_url}")
    return auth_url

async def get_instagram_token(
    code: Optional[str] = Form(None),
    code_json: Optional[Dict[str, Any]] = Body(None)
):
    """
    Exchanges the Instagram code for a long-lived access token and fetches user data.
    This endpoint accepts both form data and JSON requests.
    """
    actual_code = code
    if not actual_code and code_json:
        actual_code = code_json.get("code")
    if not actual_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Code is required"
        )
    
    logger.info("[get_instagram_token] Received code type: %s", type(actual_code))
    logger.info("[get_instagram_token] Received code length: %d", 
            len(actual_code) if actual_code else 0)
    logger.info("[get_instagram_token] Using redirect URI: %s", INSTAGRAM_REDIRECT_URI)
    
    try:
        logger.info("Processing Instagram code")
        result = await exchange_code_for_token(
            actual_code,
            INSTAGRAM_CLIENT_ID,
            INSTAGRAM_CLIENT_SECRET,
            INSTAGRAM_REDIRECT_URI
        )
        
        # Result should contain access_token and other relevant data
        logger.info("Successfully exchanged Instagram code for token")
        return result
    except Exception as e:
        logger.error(f"Error processing Instagram token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )

