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
        # Make the API call
        response = call_convex_api(path, method="GET", args=None)
        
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
    import logging
    logger = logging.getLogger(__name__)
    
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    
    # ======= DIRECT FIX FOR SCHEMA VALIDATION ERROR =======
    # Looking at the error, we're seeing resourceId inside the data field
    # Instead, we'll create properly formatted objects with the required structure
    # that matches exactly what the Convex mutation expects
    
    # Set up account
    email = None
    if isinstance(account, dict):
        email = account.get("email") or account.get("emailAddress")
        if not email:
            return format_api_response(False, error="Account must have an email field")
    else:
        return format_api_response(False, error="Account must be a dictionary")
    
    # Create a clean, properly formatted account object
    formatted_account = {
        "email": email,
        "resourceType": "account",
        "resourceId": email,  # This is what the Convex mutation expects
        "userId": user_id,
        # Copy other account fields that might be needed
        "messagesTotal": account.get("messagesTotal"),
        "threadsTotal": account.get("threadsTotal"),
        "historyId": account.get("historyId"),
        "labelsTotal": account.get("labelsTotal"),
    }
    
    # Format threads to match exactly what Convex mutation expects
    formatted_threads = []
    for thread in threads:
        if not isinstance(thread, dict):
            continue
            
        # Find a valid ID for the thread
        thread_id = None
        for id_field in ["id", "threadId", "thread_id"]:
            if id_field in thread and thread[id_field]:
                thread_id = thread[id_field]
                break
                
        if not thread_id:
            logger.warning(f"Thread missing ID, skipping: {thread}")
            continue
            
        # Create a properly formatted thread object for Convex
        formatted_thread = {
            "email": email,  # Required by Convex
            "userId": user_id,  # Required by Convex
            "resourceType": "thread",  # Required by Convex
            "resourceId": thread_id,  # Required by Convex and at the top level
            "data": thread  # All original thread data goes here
        }
        formatted_threads.append(formatted_thread)
    
    # Format messages to match exactly what Convex mutation expects
    formatted_messages = []
    for message in messages:
        if not isinstance(message, dict):
            continue
            
        # Find a valid ID for the message
        message_id = None
        for id_field in ["id", "messageId"]:
            if id_field in message and message[id_field]:
                message_id = message[id_field]
                break
                
        if not message_id:
            logger.warning(f"Message missing ID, skipping: {message}")
            continue
            
        # Create a properly formatted message object for Convex
        formatted_message = {
            "email": email,  # Required by Convex
            "userId": user_id,  # Required by Convex
            "resourceType": "message",  # Required by Convex
            "resourceId": message_id,  # Required by Convex and at the top level
            "data": message  # All original message data goes here
        }
        formatted_messages.append(formatted_message)
    
    logger.info(f"Formatted {len(formatted_messages)} messages and {len(formatted_threads)} threads")
    
    # Instead of sending them all at once, which may be causing issues, let's
    # first try sending just the account data
    
    path = f"/api/users/{user_id}/gmail/full_profile"
    args = {
        "account": formatted_account,
        "messages": [],  # Empty initially
        "threads": []   # Empty initially
    }
    
    try:
        # First try a minimal request with just the account
        logger.info(f"Sending account-only data to Convex for user_id={user_id}, email={email}")
        response = call_convex_api(path, method="POST", args=args)
        if response and response.get("success"):
            # Now send messages and threads separately if account worked
            args = {
                "account": formatted_account,
                "messages": formatted_messages,
                "threads": []
            }
            logger.info(f"Sending {len(formatted_messages)} messages to Convex")
            response = call_convex_api(path, method="POST", args=args)
            
            args = {
                "account": formatted_account,
                "messages": [],
                "threads": formatted_threads
            }
            logger.info(f"Sending {len(formatted_threads)} threads to Convex")
            response = call_convex_api(path, method="POST", args=args)
        
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail full profile: {str(e)}"
        logger.error(error_msg)
        return format_api_response(False, error=error_msg)