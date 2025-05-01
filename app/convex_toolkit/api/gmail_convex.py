import os
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def save_gmail_token(
    user_id: str,
    email: str,
    access_token: str,
    refresh_token: str,
) -> Dict[str, Any]:
    """
    Save Gmail OAuth tokens to Convex.
    Args:
        user_id (str): The user's ID in our system
        email (str): The user's Gmail address
        access_token (str): The OAuth access token
        refresh_token (str): The OAuth refresh token
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    args = {
        "userId": user_id,
        "email": email,
        "accessToken": access_token,
        "refreshToken": refresh_token,
    }
    try:
        response = call_convex_api("api/saveGmailToken", method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

def get_gmail_token(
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

    path = f"/api/users/{user_id}/gmail/credentials"
    try:
        response = call_convex_api(path, method="GET", args=None)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg) 