import os
from typing import Dict, Any
from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api
import json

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

async def store_gmail_profile(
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
        response = await call_convex_api(path, method="POST", args=args)
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
        # Ensure error key is present if success is False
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
    
    # Build the outgoing account payload strictly following the guide
    formatted_account = {"email": email}
    # Only include allowed fields if present
    for k in ("messagesTotal", "threadsTotal", "historyId", "labelsTotal"):
        v = account.get(k)
        if v is not None:
            formatted_account[k] = v
    # Add any additional fields from account, except forbidden/legacy keys
    for k, v in account.items():
        if k not in ("email", "messagesTotal", "threadsTotal", "historyId", "labelsTotal", "resourceType", "resourceId", "userId"):
            formatted_account[k] = v

    # Format messages array (never skip, always normalize threadId)
    formatted_messages = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        msg_id = message.get("id") or message.get("messageId")
        # Normalize threadId: prefer 'threadId', else 'thread_id', else synthesize
        thread_id = message.get("threadId")
        if not thread_id and "thread_id" in message:
            thread_id = message["thread_id"]
            message["threadId"] = thread_id
            logger.info(f"Normalized thread_id to threadId for message {msg_id}")
        # Synthesize threadId if still missing
        if not thread_id and formatted_threads:
            for thread in formatted_threads:
                if "messages" in thread and isinstance(thread["messages"], list):
                    for tmsg in thread["messages"]:
                        if tmsg is message or tmsg.get("id") == msg_id:
                            thread_id = thread.get("id")
                            break
                if thread_id:
                    break
            if not thread_id and formatted_threads:
                thread_id = formatted_threads[0].get("id")
                logger.warning(f"Assigned message {msg_id} to first thread {thread_id}")
            if thread_id:
                message["threadId"] = thread_id
        if not thread_id:
            thread_id = "unknown"
            message["threadId"] = thread_id
            logger.warning(f"Synthesized fallback threadId for message {msg_id}")
        # Remove any top-level 'thread_id' field
        if "thread_id" in message:
            del message["thread_id"]
            logger.info(f"Removed top-level thread_id from message {msg_id}")
        snippet = message.get("snippet")
        payload = message.get("payload")
        if not msg_id:
            msg_id = str(uuid.uuid4())
            message["id"] = msg_id
            logger.warning(f"Synthesized fallback message id: {msg_id}")
        if not snippet:
            snippet = ""
            message["snippet"] = snippet
            logger.warning(f"Synthesized empty snippet for message {msg_id}")
        if not payload:
            payload = {"headers": []}
            message["payload"] = payload
            logger.warning(f"Synthesized empty payload for message {msg_id}")
        headers = payload.get("headers", []) if isinstance(payload, dict) else []
        header_names = {h["name"] for h in headers if "name" in h}
        if not ("From" in header_names and "Subject" in header_names):
            if "From" not in header_names:
                headers.append({"name": "From", "value": "unknown"})
                logger.warning(f"Synthesized From header for message {msg_id}")
            if "Subject" not in header_names:
                headers.append({"name": "Subject", "value": ""})
                logger.warning(f"Synthesized Subject header for message {msg_id}")
            payload["headers"] = headers
        print("RAW GMAIL MESSAGE:", json.dumps(message, indent=2))
        formatted_messages.append(message)

    # --- Normalize all messages: set 'from' and 'subject' ---
    for msg in formatted_messages:
        msg['from'] = extract_sender(msg)
        msg['subject'] = extract_subject(msg)

    # Format threads array (robust, never skip)
    formatted_threads = []
    thread_id_set = set()
    for i, thread in enumerate(threads):
        if not isinstance(thread, dict):
            continue
        # Normalize all top-level keys to camelCase
        norm_thread = {}
        for k, v in thread.items():
            ck = to_camel_case(k)
            # Convert label_ids to labelIds, etc.
            if ck == 'labelIds' and isinstance(v, list):
                norm_thread['labelIds'] = v
            elif ck == 'messages' and isinstance(v, list):
                norm_thread['messages'] = v
            elif ck not in ('resourceType', 'resourceId'):
                norm_thread[ck] = v
        # Always set id
        thread_id = norm_thread.get('id') or norm_thread.get('threadId')
        if not thread_id and 'thread_id' in thread:
            thread_id = thread['thread_id']
            norm_thread['id'] = thread_id
            logger.info(f"Normalized thread_id to id for thread {i}")
        if not thread_id and 'messages' in norm_thread and norm_thread['messages']:
            first_msg = norm_thread['messages'][0]
            thread_id = first_msg.get('threadId') or first_msg.get('thread_id') or first_msg.get('id')
            if thread_id:
                norm_thread['id'] = thread_id
                logger.info(f"Synthesized thread id from first message: {thread_id}")
        if not thread_id:
            thread_id = f"thread_{i}_{uuid.uuid4().hex[:8]}"
            norm_thread['id'] = thread_id
            logger.warning(f"Synthesized fallback thread id: {thread_id}")
        # Always set snippet
        snippet = norm_thread.get('snippet')
        if not snippet and 'messages' in norm_thread and norm_thread['messages']:
            first_msg = norm_thread['messages'][0]
            snippet = first_msg.get('snippet')
            if snippet:
                norm_thread['snippet'] = snippet
                logger.info(f"Synthesized thread snippet from first message: {snippet}")
        if not snippet:
            norm_thread['snippet'] = ''
            logger.warning(f"Synthesized empty snippet for thread id: {thread_id}")
        # Ensure uniqueness
        if thread_id in thread_id_set:
            thread_id = f"thread_{i}_{uuid.uuid4().hex[:8]}"
            norm_thread['id'] = thread_id
            logger.warning(f"De-duplicated thread id: {thread_id}")
        thread_id_set.add(thread_id)
        formatted_threads.append(norm_thread)
        logger.info(f"Normalized thread for Convex: {list(norm_thread.keys())}")

    # --- Normalize all threads: set 'from', 'subject', 'snippet' from first message ---
    for thread in formatted_threads:
        thread_messages = thread.get('messages', [])
        first_msg = thread_messages[0] if thread_messages else None
        if first_msg:
            thread['from'] = first_msg.get('from', 'Unknown Sender')
            thread['subject'] = first_msg.get('subject', 'No Subject')
            thread['snippet'] = first_msg.get('snippet', '')
        else:
            thread['from'] = 'Unknown Sender'
            thread['subject'] = 'No Subject'
            thread['snippet'] = ''

    logger.info(f"Outgoing Gmail full profile payload: account: {formatted_account}, messages: {len(formatted_messages)}, threads: {len(formatted_threads)}")
    print("Sample normalized message:", json.dumps(formatted_messages[0], indent=2) if formatted_messages else 'None')
    print("Sample normalized thread:", json.dumps(formatted_threads[0], indent=2) if formatted_threads else 'None')

    path = f"/api/users/{user_id}/gmail/full_profile"
    args = {
        "account": formatted_account,
        "messages": formatted_messages,
        "threads": formatted_threads
    }

    try:
        logger.info(f"Sending full Gmail profile to Convex for user_id={user_id}, email={email}")
        response = await call_convex_api(path, method="POST", args=args)
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
        # Ensure error key is present if success is False
        if not response.get("success", True) and "error" not in response:
            response["error"] = "Unknown error from Convex API"
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail full profile: {str(e)}"
        logger.error(error_msg)
        return format_api_response(False, error=error_msg)

async def store_gmail_thread(
    user_id: str,
    email: str,
    thread_id: str,
    snippet: str = None,
    historyId: str = None,
    labelIds: list = None,
    message_count: int = None,
    messages: list = None,
    threadData: dict = None,
) -> Dict[str, Any]:
    """
    Store or update a single Gmail thread in Convex.
    Args:
        user_id (str): The user's ID in our system
        email (str): The user's Gmail email address
        thread_id (str): The Gmail thread ID
        snippet (str, optional): Thread snippet
        historyId (str, optional): Gmail history ID
        labelIds (list, optional): List of label IDs
        message_count (int, optional): Number of messages in the thread
        messages (list, optional): List of messages in the thread
        threadData (dict, optional): Full thread data
    Returns:
        Dict[str, Any]: Response from Convex
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    if not email:
        return format_api_response(False, error="Email is required")
    path = f"/api/users/{user_id}/gmail/thread"
    args = {
        "email": email,
        "threadId": thread_id,
        "snippet": snippet,
        "historyId": historyId,
        "labelIds": labelIds,
        "message_count": message_count,
        "messages": messages,
        "threadData": threadData,
    }
    try:
        response = await call_convex_api(path, method="POST", args=args)
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
        if not response.get("success", True) and "error" not in response:
            response["error"] = "Unknown error from Convex API"
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail thread: {str(e)}"
        return format_api_response(False, error=error_msg)

async def get_unreviewed_gmail_threads(user_id: str, limit: int = 25):
    """
    Fetch a batch of unreviewed Gmail threads for spam review from Convex.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    path = f"/api/query/getUnreviewedGmailThreads"
    args = {"userId": user_id, "limit": limit}
    try:
        response = await call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error fetching unreviewed threads: {str(e)}")

async def update_gmail_thread_spam_status(user_id: str, thread_id: str, spam_status: str, spam_score: float = None, reviewed_by_user: bool = False, reviewed_at: int = None):
    """
    Update the spam status of a Gmail thread in Convex.
    """
    if not CONVEX_HTTP_URL:
        return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
    path = f"/api/mutation/updateGmailThreadSpamStatus"
    args = {
        "userId": user_id,
        "threadId": thread_id,
        "spamStatus": spam_status,
        "spamScore": spam_score,
        "reviewedByUser": reviewed_by_user,
        "reviewedAt": reviewed_at,
    }
    try:
        response = await call_convex_api(path, method="POST", args=args)
        return response
    except Exception as e:
        return format_api_response(False, error=f"Error updating spam status: {str(e)}")

def extract_sender(message):
    payload = message.get('payload', {})
    # 1. payload.headers
    headers = payload.get('headers', [])
    if isinstance(headers, list):
        for h in headers:
            if h.get('name', '').lower() == 'from' and h.get('value'):
                return h['value']
    # 2. payload.from
    if 'from' in payload and payload['from']:
        return payload['from']
    # 3. top-level from
    if 'from' in message and message['from']:
        return message['from']
    return 'Unknown Sender'

def extract_subject(message):
    payload = message.get('payload', {})
    # 1. payload.headers
    headers = payload.get('headers', [])
    if isinstance(headers, list):
        for h in headers:
            if h.get('name', '').lower() == 'subject' and h.get('value'):
                return h['value']
    # 2. payload.subject
    if 'subject' in payload and payload['subject']:
        return payload['subject']
    # 3. top-level subject
    if 'subject' in message and message['subject']:
        return message['subject']
    return 'No Subject'