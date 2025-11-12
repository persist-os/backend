import os
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import call_convex_api
from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
import logging

logger = logging.getLogger(__name__)

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def save_gmail_token(
    user_id: str,
    access_token: str,
    refresh_token: str,
    expiry_date: str,
    scope: str = "",
    token_type: str = "Bearer",
) -> ConvexResponse[Dict[str, Any]]:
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
        ConvexResponse[Dict[str, Any]]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return ConvexResponse(success=False, error="CONVEX_HTTP_URL environment variable not set")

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
        return unwrap_convex_response(response, context="save_gmail_token")
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(f"save_gmail_token failed: {error_msg}", exc_info=True)
        return ConvexResponse(success=False, error=error_msg)

async def get_gmail_token(
    user_id: str,
) -> ConvexResponse[Dict[str, Any]]:
    """
    Get Gmail OAuth tokens from Convex.
    Args:
        user_id (str): The user's ID in our system
    Returns:
        ConvexResponse[Dict[str, Any]]: Response containing the tokens
    """
    if not CONVEX_HTTP_URL:
        return ConvexResponse(success=False, error="CONVEX_HTTP_URL environment variable not set")
    
    path = f"/api/users/{user_id}/gmail/tokens"
    try:
        response = await call_convex_api(path, method="GET", args=None)
        logger.info(f"get_gmail_token response for user_id={user_id}: {response}")
        return unwrap_convex_response(response, context="get_gmail_token")
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        logger.error(f"get_gmail_token failed: {error_msg}", exc_info=True)
        return ConvexResponse(success=False, error=error_msg) 