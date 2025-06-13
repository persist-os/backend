import os
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def save_gmail_token(
    user_id: str,
    access_token: str,
    refresh_token: str,
    expiry_date: str,
    scope: str = "",
    token_type: str = "Bearer",
) -> Dict[str, Any]:
    """
    Save Gmail OAuth tokens to Convex.
    Args:
        user_id (str): The user's ID in our system
        access_token (str): The OAuth access token
        refresh_token (str): The OAuth refresh token
        expiry_date (str): The token expiry date
        scope (str, optional): The OAuth scope. Defaults to "".
        token_type (str, optional): The token type. Defaults to "Bearer".
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    path = f"/api/users/{user_id}/gmail/token"
    args = {
        "accessToken": access_token,
        "refreshToken": refresh_token,
        "expiryDate": expiry_date,
        "scope": scope,
        "tokenType": token_type,
    }
    
    try:
        response = await call_convex_api(path, method="POST", args=args)
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
        # Ensure error key is present if success is False
        if not response.get("success", True) and "error" not in response:
            response["error"] = "Unknown error from Convex API"
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

async def get_gmail_token(
    user_id: str,
) -> Dict[str, Any]:
    """
    Get Gmail OAuth tokens from Convex.
    Args:
        user_id (str): The user's ID in our system
    Returns:
        Dict[str, Any]: Response containing the tokens
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"/api/users/{user_id}/gmail/tokens"
    try:
        # Make the API call
        response = await call_convex_api(path, method="GET", args=None)
        # Log the complete raw response for debugging
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"FULL CONVEX RESPONSE for user_id={user_id}: {response}")
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"EXCEPTION in get_gmail_token for user_id={user_id}: {error_msg}")
        return format_api_response(False, error=error_msg) 