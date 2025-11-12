import os
import json
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple

from app.config import CONVEX_HTTP_URL
from .base import format_api_response, call_convex_api
from .gmail_utils import (
    extract_sender,
    extract_subject,
    normalize_gmail_message,
    validate_message,
    link_messages_to_threads
)

logger = logging.getLogger(__name__)
CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")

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
    # 🔍 LOG FUNCTION ENTRY
    logger.info(f"🔍 store_gmail_profile ENTRY:")
    logger.info(f"🔍   user_id: {user_id}")
    logger.info(f"🔍   email: {email}")
    logger.info(f"🔍   messages_total: {messages_total} (type: {type(messages_total)})")
    logger.info(f"🔍   threads_total: {threads_total} (type: {type(threads_total)})")
    logger.info(f"🔍   labels_total: {labels_total} (type: {type(labels_total)})")
    logger.info(f"🔍   history_id: {history_id} (type: {type(history_id)})")
    
    if not CONVEX_HTTP_URL:
        error_msg = "CONVEX_HTTP_URL environment variable not set"
        logger.error(f"🔍 ERROR: {error_msg}")
        return format_api_response(False, error=error_msg)
    if not email:
        error_msg = "Email is required"
        logger.error(f"🔍 ERROR: {error_msg}")
        return format_api_response(False, error=error_msg)
        
    path = f"/api/users/{user_id}/gmail/account"
    args = {
        "email": email,
    }
    # Add profile data fields directly to args (not nested under "profileData")
    if messages_total is not None:
        args["messagesTotal"] = messages_total
    if threads_total is not None:
        args["threadsTotal"] = threads_total
    if labels_total is not None:
        args["labelsTotal"] = labels_total
    if history_id is not None:
        args["historyId"] = history_id
    
    # 🔍 LOG WHAT WE'RE SENDING TO CONVEX
    logger.info(f"🔍 SENDING TO CONVEX:")
    logger.info(f"🔍   CONVEX_HTTP_URL: {CONVEX_HTTP_URL}")
    logger.info(f"🔍   path: {path}")
    logger.info(f"🔍   args: {json.dumps(args, default=str, indent=2)}")
    
    try:
        response = await call_convex_api(path, method="POST", args=args)
        
        # 🔍 LOG THE RAW RESPONSE FROM CONVEX
        logger.info(f"🔍 RAW CONVEX RESPONSE: {json.dumps(response, default=str, indent=2)}")
        
        if not response or not isinstance(response, dict):
            error_msg = "No response or invalid response from Convex API"
            logger.error(f"🔍 ERROR: {error_msg}")
            return format_api_response(False, error=error_msg)
        if not response.get("success", True) and "error" not in response:
            response["error"] = "Unknown error from Convex API"
        
        # 🔍 LOG FINAL RESPONSE
        logger.info(f"🔍 FINAL RESPONSE: {json.dumps(response, default=str, indent=2)}")
        return response
    except Exception as e:
        error_msg = f"Error storing Gmail profile data: {str(e)}"
        logger.error(f"🔍 EXCEPTION: {error_msg}")
        return format_api_response(False, error=error_msg)

async def store_all_gmail_data(
    user_id: str,
    account: Dict[str, Any],
    messages: List[Dict[str, Any]],
    threads: List[Dict[str, Any]],
    categories: Dict[str, str] = None
) -> Dict[str, Any]:
    """
    Store full Gmail profile (account + messages + threads) for a user.
    
    Args:
        user_id (str): The user's ID in our system
        account (Dict[str, Any]): The user's Gmail account information
        messages (List[Dict]): List of Gmail messages
        threads (List[Dict]): List of Gmail threads
        categories (Dict[str, str], optional): Mapping of message IDs to categories
        
    Returns:
        Dict[str, Any]: Response from Convex with success/error information
    """
    start_time = datetime.utcnow()
    metrics = {
        "total_messages": len(messages),
        "valid_messages": 0,
        "invalid_messages": 0,
        "filtered_messages": 0,  # New metric for filtered emails
        "total_threads": len(threads),
        "category_breakdown": {},
        "start_time": start_time.isoformat(),
    }
    
    try:
        if not CONVEX_HTTP_URL:
            return format_api_response(False, error="CONVEX_HTTP_URL environment variable not set")
            
        if not account or not account.get("email"):
            return format_api_response(False, error="Account and email are required")
        
        # Initialize categories if not provided
        if categories is None:
            categories = {}
        
        # Normalize and filter messages
        normalized_messages = []
        for msg in messages:
            try:
                normalized = normalize_gmail_message(msg)
                
                # Check if message was filtered out
                if normalized is None:
                    metrics["filtered_messages"] += 1
                    logger.debug(f"Message filtered out during normalization: {msg.get('id', 'unknown')}")
                    continue
                
                # Set user and email info
                normalized["userId"] = user_id
                normalized["email"] = account["email"]
                
                # Add category if available
                message_id = msg.get('id')
                if message_id and message_id in categories:
                    normalized["category"] = categories[message_id]
                    # Track category breakdown
                    category = categories[message_id]
                    metrics["category_breakdown"][category] = metrics["category_breakdown"].get(category, 0) + 1
                
                # Validate required fields
                is_valid, error_msg = validate_message(normalized)
                if not is_valid:
                    metrics["invalid_messages"] += 1
                    logger.warning(f"Skipping invalid message {msg.get('id', 'unknown')}: {error_msg}")
                    continue
                    
                normalized_messages.append(normalized)
                metrics["valid_messages"] += 1
                
            except Exception as e:
                metrics["invalid_messages"] += 1
                logger.error(f"Error processing message {msg.get('id', 'unknown')}: {str(e)}", exc_info=True)
                continue
        
        # Link messages to threads and update thread data
        updated_threads = link_messages_to_threads(normalized_messages, threads)
        
        # Add category information to threads based on their messages
        for thread in updated_threads:
            thread_id = thread.get('id') or thread.get('threadId')
            if thread_id:
                # Find messages in this thread and determine thread category
                thread_messages = [msg for msg in normalized_messages if msg.get('threadId') == thread_id]
                if thread_messages:
                    # Use the category of the first categorized message in the thread
                    for msg in thread_messages:
                        if msg.get('category') and msg['category'] != 'none':
                            thread['category'] = msg['category']
                            break
                    else:
                        # If no non-'none' category found, use 'none'
                        thread['category'] = 'none'
        
        # Log filtering and categorization statistics
        logger.info(f"Gmail data processing completed for user {user_id}", extra={
            "total_messages_received": metrics["total_messages"],
            "messages_stored": metrics["valid_messages"],
            "messages_filtered": metrics["filtered_messages"],
            "messages_invalid": metrics["invalid_messages"],
            "category_breakdown": metrics["category_breakdown"],
            "filter_rate": f"{(metrics['filtered_messages'] / max(metrics['total_messages'], 1)) * 100:.1f}%",
            "user_id": user_id,
            "email": account.get("email", "unknown")
        })
        
        # Prepare data for Convex
        data = {
            "account": account,
            "messages": normalized_messages,
            "threads": updated_threads
        }
        
        # Call Convex API
        path = f"/api/users/{user_id}/gmail/full-sync"
        response = await call_convex_api(path, method="POST", args={"data": data})
        
        # Update metrics
        metrics.update({
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": response.get("success", False)
        })
        
        logger.info("Gmail data ingestion completed", extra={"metrics": metrics})
        
        if not response or not isinstance(response, dict):
            return format_api_response(False, error="No response or invalid response from Convex API")
            
        if not response.get("success") and "error" not in response:
            response["error"] = "Unknown error from Convex API"
            
        return response
        
    except Exception as e:
        error_msg = f"Error in store_all_gmail_data: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        # Update metrics with error
        metrics.update({
            "error": str(e),
            "processing_time_seconds": (datetime.utcnow() - start_time).total_seconds(),
            "success": False
        })
        
        logger.error("Gmail data ingestion failed", extra={"metrics": metrics})
        return format_api_response(False, error=error_msg)
