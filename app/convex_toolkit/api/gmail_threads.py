import os
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api
from .gmail_utils import (
    extract_sender,
    extract_subject,
    normalize_gmail_message,
    validate_message
)

logger = logging.getLogger(__name__)
CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

async def store_gmail_thread(
    user_id: str,
    email: str,
    thread_id: str,
    snippet: str = None,
    historyId: str = None,
    labelIds: list = None,
    message_count: int = None,
    messages: List[Dict[str, Any]] = None,
    threadData: Dict[str, Any] = None,
    category: str = None,  # <-- Accept category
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
        messages (List[Dict], optional): List of messages in the thread
        threadData (Dict, optional): Full thread data
        
    Returns:
        Dict[str, Any]: Response from Convex with success/error information
    """
    start_time = datetime.utcnow()
    metrics = {
        "thread_id": thread_id,
        "message_count": message_count or 0,
        "start_time": start_time.isoformat(),
    }
    
    try:
        # Validate inputs
        if not CONVEX_HTTP_URL:
            error_msg = "CONVEX_HTTP_URL environment variable not set"
            logger.error(error_msg)
            return format_api_response(False, error=error_msg)
            
        if not email or not user_id or not thread_id:
            error_msg = "Email, user_id, and thread_id are required"
            logger.error(error_msg)
            return format_api_response(False, error=error_msg)
        
        # Normalize messages if provided
        normalized_messages = []
        filtered_count = 0
        if messages and isinstance(messages, list):
            for msg in messages:
                try:
                    normalized = normalize_gmail_message(msg)
                    
                    # Check if message was filtered out
                    if normalized is None:
                        filtered_count += 1
                        logger.debug(f"Message filtered out in thread {thread_id}: {msg.get('id', 'unknown')}")
                        continue
                    
                    normalized["userId"] = user_id
                    normalized["email"] = email
                    
                    # Validate required fields
                    is_valid, error_msg = validate_message(normalized)
                    if not is_valid:
                        logger.warning(f"Skipping invalid message in thread {thread_id}: {error_msg}")
                        continue
                        
                    normalized_messages.append(normalized)
                except Exception as e:
                    logger.error(f"Error normalizing message in thread {thread_id}: {str(e)}", exc_info=True)
                    continue
        
        # Log filtering statistics for this thread
        if messages and len(messages) > 0:
            logger.info(f"Thread {thread_id} filtering completed", extra={
                "thread_id": thread_id,
                "total_messages": len(messages),
                "messages_stored": len(normalized_messages),
                "messages_filtered": filtered_count,
                "filter_rate": f"{(filtered_count / len(messages)) * 100:.1f}%" if len(messages) > 0 else "0%"
            })
        
        # Prepare thread data for Convex
        first_msg = normalized_messages[0] if normalized_messages else {}
        thread_data = {
            "threadId": thread_id,
            "messageCount": len(normalized_messages) if normalized_messages else (message_count or 0),
            "messages": normalized_messages,
            "snippet": snippet or "",
            "subject": first_msg.get("data", {}).get("subject", ""),
            "from": first_msg.get("data", {}).get("from", ""),
            "historyId": historyId or "",
            "labelIds": labelIds or [],
            "threadData": threadData or {},
        }
        thread_payload = {
            "userId": user_id,
            "email": email,
            "threadId": thread_id,
            "updatedAt": int(datetime.utcnow().timestamp() * 1000),
            "data": thread_data
        }
        if category is not None:
            thread_payload["category"] = category
        # Call Convex API
        path = f"/api/users/{user_id}/gmail/thread"
        response = await call_convex_api(path, method="POST", args=thread_payload)
        
        # Update metrics
        metrics.update({
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": response.get("success", False)
        })
        
        logger.info(f"Stored thread {thread_id}", extra={"metrics": metrics})
        
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
            
        if not response.get("success") and "error" not in response:
            response["error"] = "Unknown error from Convex API"
            
        return response
        
    except Exception as e:
        error_msg = f"Error storing Gmail thread {thread_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        # Update metrics with error
        metrics.update({
            "error": str(e),
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": False
        })
        
        logger.error(f"Failed to store thread {thread_id}", extra={"metrics": metrics})
        return format_api_response(False, error=error_msg)

async def get_unreviewed_gmail_threads(user_id: str, limit: int = 25) -> Dict[str, Any]:
    """
    Fetch a batch of unreviewed Gmail threads for spam review from Convex.
    
    Args:
        user_id (str): The user's ID in our system
        limit (int): Maximum number of threads to return
        
    Returns:
        Dict[str, Any]: Response containing unreviewed threads or error information
    """
    start_time = datetime.utcnow()
    metrics = {
        "user_id": user_id,
        "limit": limit,
        "start_time": start_time.isoformat(),
    }
    
    try:
        if not CONVEX_HTTP_URL:
            error_msg = "CONVEX_HTTP_URL environment variable not set"
            logger.error(error_msg)
            return format_api_response(False, error=error_msg)
            
        path = "/api/query/getUnreviewedGmailThreads"
        args = {"userId": user_id, "limit": limit}
        
        response = await call_convex_api(path, method="POST", args=args)
        
        # Update metrics
        metrics.update({
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": response.get("success", False)
        })
        
        logger.info(f"Fetched {len(response.get('data', []))} unreviewed threads", 
                   extra={"metrics": metrics})
        
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
            
        if not response.get("success") and "error" not in response:
            response["error"] = "Unknown error from Convex API"
            
        return response
        
    except Exception as e:
        error_msg = f"Error fetching unreviewed threads: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        # Update metrics with error
        metrics.update({
            "error": str(e),
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": False
        })
        
        logger.error("Failed to fetch unreviewed threads", extra={"metrics": metrics})
        return format_api_response(False, error=error_msg)

async def update_gmail_thread_spam_status(
    user_id: str, 
    thread_id: str, 
    spam_status: str, 
    spam_score: float = None, 
    reviewed_by_user: bool = False, 
    reviewed_at: int = None
) -> Dict[str, Any]:
    """
    Update the spam status of a Gmail thread in Convex.
    
    Args:
        user_id (str): The user's ID in our system
        thread_id (str): The Gmail thread ID to update
        spam_status (str): The new spam status (e.g., 'spam', 'not_spam', 'reviewed')
        spam_score (float, optional): Spam confidence score (0-1)
        reviewed_by_user (bool, optional): Whether the status was set by the user
        reviewed_at (int, optional): Timestamp when the review was performed
        
    Returns:
        Dict[str, Any]: Response from Convex with success/error information
    """
    start_time = datetime.utcnow()
    metrics = {
        "user_id": user_id,
        "thread_id": thread_id,
        "spam_status": spam_status,
        "start_time": start_time.isoformat(),
    }
    
    try:
        if not CONVEX_HTTP_URL:
            error_msg = "CONVEX_HTTP_URL environment variable not set"
            logger.error(error_msg)
            return format_api_response(False, error=error_msg)
            
        path = "/api/mutation/updateGmailThreadSpamStatus"
        args = {
            "userId": user_id,
            "threadId": thread_id,
            "spamStatus": spam_status,
            "spamScore": spam_score,
            "reviewedByUser": reviewed_by_user,
            "reviewedAt": reviewed_at or int(datetime.utcnow().timestamp() * 1000),
        }
        
        response = await call_convex_api(path, method="POST", args=args)
        
        # Update metrics
        metrics.update({
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": response.get("success", False)
        })
        
        logger.info(f"Updated spam status for thread {thread_id} to {spam_status}", 
                   extra={"metrics": metrics})
        
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
            
        if not response.get("success") and "error" not in response:
            response["error"] = "Unknown error from Convex API"
            
        return response
        
    except Exception as e:
        error_msg = f"Error updating spam status for thread {thread_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        # Update metrics with error
        metrics.update({
            "error": str(e),
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": False
        })
        
        logger.error(f"Failed to update spam status for thread {thread_id}", 
                    extra={"metrics": metrics})
        return format_api_response(False, error=error_msg)
