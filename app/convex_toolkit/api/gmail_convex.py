import os
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api

CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

def save_gmail_token(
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
        response = call_convex_api(path, method="POST", args=args)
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

    path = f"/api/users/{user_id}/gmail/tokens"
    try:
        response = call_convex_api(path, method="GET", args=None)
        return response
    except Exception as e:
        error_msg = f"Error calling Convex API: {str(e)}"
        return format_api_response(False, error=error_msg)

def store_gmail_profile(
    user_id: str,
    email: str,
    messages_total: int = None,
    threads_total: int = None,
    labels_total: int = None,
    history_id: str = None,
) -> Dict[str, Any]:
    """
    Store Gmail profile data for a user.
    
    Args:
        user_id (str): The user's ID in our system
        email (str): The user's Gmail email address
        messages_total (int, optional): Total number of messages
        threads_total (int, optional): Total number of threads
        labels_total (int, optional): Total number of labels
        history_id (str, optional): Gmail history ID
        
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not email:
        return format_api_response(False, error="Email is required")
    
    path = f"/api/users/{user_id}/gmail/account"
    
    # Build profile data object with only the provided values
    profile_data = {}
    if messages_total is not None:
        profile_data["messagesTotal"] = messages_total
    if threads_total is not None:
        profile_data["threadsTotal"] = threads_total
    if labels_total is not None:
        profile_data["labelsTotal"] = labels_total
    if history_id is not None:
        profile_data["historyId"] = history_id
    
    args = {
        "email": email,
        "profileData": profile_data
    }
    
    try:
        response = call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail profile data: {str(e)}"
        return format_api_response(False, error=error_msg)

def store_all_gmail_data(
    user_id: str,
    account: Dict[str, Any],
    messages: list,
    threads: list
) -> Dict[str, Any]:
    """
    Store full Gmail profile (account + messages + threads) for a user.
    
    Args:
        user_id (str): The user's ID in our system
        account (Dict[str, Any]): The user's Gmail account information
        messages (list): List of Gmail messages
        threads (list): List of Gmail threads
        
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    if not account or not account.get("email"):
        return format_api_response(False, error="Account and email are required")
    
    path = f"/api/users/{user_id}/gmail/full_profile"
    args = {
        "account": account,
        "messages": messages,
        "threads": threads
    }
    
    try:
        response = call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail full profile: {str(e)}"
        return format_api_response(False, error=error_msg) 