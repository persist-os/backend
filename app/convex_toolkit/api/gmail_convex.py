import os
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api
import urllib.parse


async def save_gmail_token(
    user_id: str,
    access_token: str,
    refresh_token: str,
    expiry_date: str,
    scope: str = "",
    token_type: str = "Bearer",
) -> Dict[str, Any]:
    """
    Save Gmail OAuth tokens to Convex using the new HTTP Action endpoint.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")

    path = "/updateGmailToken"
    args = {
        "userId": user_id,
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
    Get Gmail OAuth tokens from Convex using the new HTTP Action endpoint.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    # Use urllib.parse.urlencode to safely encode the user_id parameter
    query = urllib.parse.urlencode({'userId': user_id})
    path = f"/getGmailTokens?{query}"
    try:
        response = await call_convex_api(path, method="GET", args=None)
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

async def store_gmail_profile(
    user_id: str,
    email: str,
    messages_total: int = None,
    threads_total: int = None,
    labels_total: int = None,
    history_id: str = None,
) -> Dict[str, Any]:
    """
    Store Gmail profile data for a user using the new HTTP Action endpoint.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    if not email:
        return format_api_response(False, error="Email is required")
    path = "/saveGmailAccount"
    args = {
        "userId": user_id,
        "email": email,
        "messagesTotal": messages_total,
        "threadsTotal": threads_total,
        "labelsTotal": labels_total,
        "historyId": history_id,
    }
    # Remove None values
    args = {k: v for k, v in args.items() if v is not None}
    try:
        response = await call_convex_api(path, method="POST", args=args)
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
        if not response.get("success", True) and "error" not in response:
            response["error"] = "Unknown error from Convex API"
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail profile data: {str(e)}"
        return format_api_response(False, error=error_msg)

async def store_all_gmail_data(
    user_id: str,
    account: Dict[str, Any],
    messages: list,
    threads: list
) -> Dict[str, Any]:
    """
    Store full Gmail profile (account + messages + threads) for a user using the new HTTP Action endpoint.
    """
    import logging
    logger = logging.getLogger(__name__)
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    email = None
    if isinstance(account, dict):
        email = account.get("email") or account.get("emailAddress")
        if not email:
            return format_api_response(False, error="Account must have an email field")
    else:
        return format_api_response(False, error="Account must be a dictionary")
    path = "/storeGmailFullProfile"
    args = {
        "userId": user_id,
        "account": account,
        "messages": messages,
        "threads": threads
    }
    try:
        logger.info(f"Sending full Gmail profile to Convex for user_id={user_id}, email={email}")
        response = await call_convex_api(path, method="POST", args=args)
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
        if not response.get("success", True) and "error" not in response:
            response["error"] = "Unknown error from Convex API"
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail full profile: {str(e)}"
        logger.error(error_msg)
        return format_api_response(False, error=error_msg)