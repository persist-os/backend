"""
Gmail Thread Fetching - Pure thread fetching functionality.

This module provides focused thread fetching from the Gmail API with:
- Optimized batch fetching with threading
- Smart query building with time-based filtering  
- Content filtering for partnership discovery
- Clean thread data processing

Follows main.md architecture patterns:
- Single responsibility (only fetches threads)
- No business logic duplication
- Pure function approach where possible
"""
from typing import Any, Dict, List, Optional, Tuple
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from app.gmail_toolkit.credentials import get_gmail_credentials
from app.gmail_toolkit.clean_threads import clean_threads, get_cleaning_stats
from app.convex_toolkit.api.users import get_last_gmail_fetch, update_last_gmail_fetch
import base64
import asyncio
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import datetime, timedelta
import json
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request

async def refresh_credentials_if_needed(user_id: str, credentials: Credentials) -> Credentials:
    """
    Refresh credentials if they are expired or about to expire.
    
    Args:
        user_id: User ID for logging
        credentials: Current credentials object
        
    Returns:
        Refreshed credentials or original if refresh not needed
    """
    try:
        # Check if token is expired or expiring soon (within 5 minutes)
        if credentials.expired or (
            credentials.expiry and 
            credentials.expiry < datetime.utcnow() + timedelta(minutes=5)
        ):
            logger.info(f"Refreshing expired/expiring credentials for user {user_id}")
            
            # Create a request object for refresh
            request = Request()
            
            # Refresh the credentials
            credentials.refresh(request)
            logger.info(f"Successfully refreshed credentials for user {user_id}")
            
            # TODO: Update tokens in Convex with new credentials
            # This would require a function to save refreshed tokens back to Convex
            
        return credentials
        
    except RefreshError as e:
        logger.error(f"Failed to refresh credentials for user {user_id}: {e}")
        raise ValueError(f"Token refresh failed for user {user_id}. User may need to re-authenticate.")
    except Exception as e:
        logger.error(f"Unexpected error refreshing credentials for user {user_id}: {e}")
        raise

def safe_extract_body(payload):
    """
    Safely extract email body with better error handling.
    """
    try:
        # Try the main body
        if payload.get("body", {}).get("data"):
            data = payload["body"]["data"]
            try:
                return base64.urlsafe_b64decode(data + '==').decode("utf-8", errors="replace")
            except Exception:
                return data
        # Try parts (for multipart emails)
        if "parts" in payload:
            for part in payload["parts"]:
                if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
                    data = part["body"]["data"]
                    try:
                        return base64.urlsafe_b64decode(data + '==').decode("utf-8", errors="replace")
                    except Exception:
                        return data
        return ""
    except Exception as e:
        logger.warning(f"Error extracting email body: {e}")
        return ""

extract_body = safe_extract_body

def is_email_useful_for_content_analysis(
    subject: str, 
    sender: str, 
    snippet: str, 
    label_ids: List[str] = None
) -> Tuple[bool, str]:
    """
    Determine if an email is useful for content analysis.
    Returns a tuple of (is_useful, reason).
    """
    try:
        if label_ids is None:
            label_ids = []
            
        # Normalize strings for checking
        normalized_subject = (subject or '').strip().lower()
        normalized_sender = (sender or '').strip().lower()
        normalized_snippet = (snippet or '').strip().lower()
        
        # 0. Filter out no-reply, noreply, notification, and security senders
        no_reply_patterns = ['no-reply', 'noreply', 'notification', 'security']
        if any(pattern in normalized_sender for pattern in no_reply_patterns):
            matched_pattern = next(pattern for pattern in no_reply_patterns if pattern in normalized_sender)
            return False, f"Sender contains filtered pattern: {matched_pattern}"
        
        # 1. Only filter out SPAM and TRASH - keep promotions/social for AI analysis
        hard_spam_labels = ['SPAM', 'TRASH']
        matched_spam_labels = [label for label in hard_spam_labels if label in label_ids]
        if matched_spam_labels:
            return False, f"Hard spam/trash: {', '.join(matched_spam_labels)}"
        
        # 2. Only filter completely empty emails (no content at all)
        has_no_content = (
            (not normalized_subject or len(normalized_subject) <= 1) and
            (not normalized_sender or len(normalized_sender) <= 1) and
            (not normalized_snippet or len(normalized_snippet) <= 5)
        )
        
        if has_no_content:
            return False, "Completely empty email (no subject, sender, or content)"
        
        # 3. Only filter obvious automated system emails (much more restrictive)
        system_patterns = [
            'mailer-daemon', 'postmaster', 'delivery-failure', 'mail-delivery-subsystem'
        ]
        
        matched_system_pattern = next(
            (pattern for pattern in system_patterns 
             if pattern in normalized_sender or pattern in normalized_subject), 
            None
        )
        
        if matched_system_pattern:
            return False, f"System email detected: {matched_system_pattern}"
        
        # Email passed minimal filters - allow it for AI analysis
        # AI can decide if it's a partnership opportunity or not
        return True, "Passed minimal quality filters - AI will analyze"
        
    except Exception as error:
        logger.error(f'Error in email filtering: {error}')
        # On error, err on the side of inclusion
        return True, f"Error in filtering (included): {error}"

def filter_threads_for_content_analysis(threads: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    Filter threads and their messages for content analysis.
    Returns filtered threads and filtering statistics.
    """
    filtered_threads = []
    stats = {
        "total_threads": len(threads),
        "total_messages": 0,
        "filtered_messages": 0,
        "kept_messages": 0,
        "filtered_threads": 0,
        "kept_threads": 0
    }
    
    for thread in threads:
        messages = thread.get("messages", [])
        stats["total_messages"] += len(messages)
        
        # Filter messages in this thread
        filtered_messages = []
        thread_filter_reasons = []
        
        for msg in messages:
            # Extract fields for filtering
            subject = msg.get("subject", "")
            sender = msg.get("from", "")
            snippet = msg.get("snippet", "")
            label_ids = msg.get("labelIds", [])
            
            # Apply filtering
            is_useful, reason = is_email_useful_for_content_analysis(subject, sender, snippet, label_ids)
            
            if is_useful:
                filtered_messages.append(msg)
                stats["kept_messages"] += 1
            else:
                stats["filtered_messages"] += 1
                thread_filter_reasons.append(f"Message {msg.get('id', 'unknown')}: {reason}")
        
        # Keep thread if it has any useful messages
        if filtered_messages:
            # Update thread with filtered messages
            filtered_thread = thread.copy()
            filtered_thread["messages"] = filtered_messages
            filtered_thread["message_count"] = len(filtered_messages)
            filtered_threads.append(filtered_thread)
            stats["kept_threads"] += 1
        else:
            stats["filtered_threads"] += 1
            logger.debug(f"Filtered out entire thread {thread.get('id', 'unknown')}: {'; '.join(thread_filter_reasons[:3])}")
    
    return filtered_threads, stats


async def build_smart_gmail_query(
    user_id: str,
    base_query: Optional[str] = None,
    refresh_mode: bool = False
) -> str:
    """
    Build smart Gmail query with time-based filtering for quota optimization.
    
    Args:
        user_id: The user's ID
        base_query: Base query string to combine with date filtering
        refresh_mode: If True, adds time-based filtering
    
    Returns:
        Complete Gmail query string
    """
    # Base exclusions for server-side filtering
    base_exclusions = [
        "-from:noreply",
        "-from:notification", 
        "-label:ProcessedByHeyContent"
    ]
    
    query_parts = []
    
    # Add base query if provided
    if base_query and base_query.strip():
        query_parts.append(base_query.strip())
    
    # Add time-based filtering if in refresh mode
    if refresh_mode:
        try:
            # Get last fetch timestamp
            response = await get_last_gmail_fetch(user_id)
            last_fetch_timestamp = None
            
            # Robust parsing of Convex response
            if response and isinstance(response, dict):
                if response.get("success") and response.get("data") is not None:
                    # Handle getLastGmailFetch response: { success: true, data: timestamp }
                    timestamp_value = response["data"]
                    if isinstance(timestamp_value, (int, float)):
                        last_fetch_timestamp = timestamp_value
                    elif isinstance(timestamp_value, dict) and "timestamp" in timestamp_value:
                        # Handle nested timestamp structure
                        last_fetch_timestamp = timestamp_value["timestamp"]
                elif response.get("success") and response.get("timestamp") is not None:
                    # Handle updateLastGmailFetch response: { success: true, timestamp: timestamp }
                    timestamp_value = response["timestamp"]
                    if isinstance(timestamp_value, (int, float)):
                        last_fetch_timestamp = timestamp_value
                elif isinstance(response, (int, float)):
                    # Handle raw timestamp response
                    last_fetch_timestamp = response
            
            # Calculate since_date with fallback logic
            if last_fetch_timestamp and isinstance(last_fetch_timestamp, (int, float)):
                # Check if timestamp is stale (older than 20 days)
                twenty_days_ago = datetime.now() - timedelta(days=20)
                
                # Safely convert timestamp to datetime
                try:
                    last_fetch_date = datetime.fromtimestamp(last_fetch_timestamp / 1000)
                except (ValueError, OSError) as e:
                    logger.warning(f"Invalid timestamp {last_fetch_timestamp} for user {user_id}: {e}. Using 20-day window.")
                    last_fetch_date = None
                
                if last_fetch_date and last_fetch_date < twenty_days_ago:
                    # Stale timestamp - use 20-day window
                    since_date = twenty_days_ago
                    logger.info(f"Stale timestamp detected for user {user_id}, using 20-day window")
                elif last_fetch_date:
                    # Add 1-hour buffer to avoid missing recent emails due to timezone issues
                    since_date = last_fetch_date - timedelta(hours=1)
                    logger.info(f"Using incremental fetch for user {user_id} since {since_date}")
                else:
                    # Invalid timestamp - use 20-day window
                    since_date = datetime.now() - timedelta(days=20)
                    logger.info(f"Invalid timestamp for user {user_id}, using 20-day window")
            else:
                # No timestamp - use 20-day window for first connection
                since_date = datetime.now() - timedelta(days=20)
                logger.info(f"No timestamp found for user {user_id}, using 20-day window")
            
            # Format date for Gmail API (YYYY/MM/DD)
            date_filter = since_date.strftime("after:%Y/%m/%d")
            query_parts.append(date_filter)
            
        except Exception as e:
            logger.error(f"Error building date filter for user {user_id}: {e}")
            # On error, don't add date filter (graceful degradation)
    
    # Add server-side exclusions
    query_parts.extend(base_exclusions)
    
    # Combine all parts
    final_query = " ".join(query_parts)
    
    logger.info(f"Built Gmail query for user {user_id}: {final_query}")
    return final_query


async def fetch_threads(
    user_id: str,
    max_results: int = 100, 
    label_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
    refresh_mode: bool = False,
) -> List[Dict[str, Any]]:
    """
    Fetch threads for a user using the Gmail API with improved error handling and quota optimization.
    Returns a list of threads with thread_id, message_count, and messages (id, subject, from, snippet, label_ids, body, etc.).
    Now fetches thread details in parallel for speed, using a new service per thread for thread safety.
    
    Args:
        user_id: The user's ID
        max_results: Maximum number of threads to fetch
        label_ids: Label IDs to filter by
        query: Base query string
        refresh_mode: If True, applies time-based filtering for quota optimization
    """
    try:
        logger.info(f"Starting Gmail fetch for user {user_id} with max_results={max_results}, refresh_mode={refresh_mode}")
        
        # Get and refresh credentials if needed
        credentials = await get_gmail_credentials(user_id)
        credentials = await refresh_credentials_if_needed(user_id, credentials)
        
        # Build Gmail service with timeout
        service = build('gmail', 'v1', credentials=credentials)
        
        # Build smart query with time-based filtering if in refresh mode
        smart_query = await build_smart_gmail_query(
            user_id=user_id,
            base_query=query,
            refresh_mode=refresh_mode
        )
        
        logger.info(f"Executing Gmail threads list query for user {user_id}")
        
        # List threads with error handling
        try:
            request = service.users().threads().list(
                userId='me',
                maxResults=max_results,
                labelIds=label_ids,
                q=smart_query
            )
            response = request.execute()
            thread_ids = [thread['id'] for thread in response.get('threads', [])]
            
            if not thread_ids:
                logger.info(f"No threads found for user {user_id} with query: {smart_query}")
                return []
                
            logger.info(f"Found {len(thread_ids)} threads for user {user_id}")
            
        except HttpError as e:
            if e.resp.status == 401:
                logger.warning(f"401 error for user {user_id}, attempting credential refresh")
                # Try to refresh credentials and retry once
                credentials = await refresh_credentials_if_needed(user_id, credentials)
                service = build('gmail', 'v1', credentials=credentials)
                
                request = service.users().threads().list(
                    userId='me',
                    maxResults=max_results,
                    labelIds=label_ids,
                    q=smart_query
                )
                response = request.execute()
                thread_ids = [thread['id'] for thread in response.get('threads', [])]
            else:
                raise

        def fetch_thread_sync_with_timeout(credentials, thread_id, timeout=30):
            """Fetch thread with timeout and better error handling."""
            try:
                from googleapiclient.discovery import build
                service = build('gmail', 'v1', credentials=credentials)
                
                # Add timeout to the request
                thread_data = service.users().threads().get(
                    userId='me',
                    id=thread_id,
                    format='full'
                ).execute()
                
                # Enrich each message in the thread with safe extraction
                enriched_messages = []
                for msg in thread_data.get('messages', []):
                    try:
                        payload = msg.get('payload', {})
                        headers = {h["name"].lower(): h["value"] for h in payload.get("headers", []) if "name" in h and "value" in h}
                        enriched_messages.append({
                            "id": msg.get("id"),
                            "threadId": msg.get("threadId"),
                            "from": headers.get("from", ""),
                            "to": headers.get("to", ""),
                            "subject": headers.get("subject", ""),
                            "date": headers.get("date", ""),
                            "snippet": msg.get("snippet", ""),
                            "body": extract_body(payload),
                            "labelIds": msg.get("labelIds", []),
                            "payload": payload,
                        })
                    except Exception as msg_error:
                        logger.warning(f"Error processing message {msg.get('id', 'unknown')} in thread {thread_id}: {msg_error}")
                        # Continue with partial data
                        enriched_messages.append({
                            "id": msg.get("id", "unknown"),
                            "threadId": thread_id,
                            "error": str(msg_error)
                        })
                
                thread_data["messages"] = enriched_messages
                return thread_data
                
            except Exception as e:
                logger.error(f"Error fetching thread {thread_id}: {e}")
                return {
                    "id": thread_id,
                    "error": str(e),
                    "messages": []
                }

        # Fetch threads in parallel with timeout and error handling
        loop = asyncio.get_event_loop()
        threads = []
        
        if thread_ids:
            logger.info(f"Fetching thread details for {len(thread_ids)} threads")
            
            # Use smaller worker pool and timeout to prevent resource exhaustion
            max_workers = min(6, len(thread_ids))
            
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                try:
                    # Submit all tasks with timeout
                    tasks = [
                        loop.run_in_executor(
                            executor, 
                            fetch_thread_sync_with_timeout, 
                            credentials, 
                            thread_id
                        ) 
                        for thread_id in thread_ids
                    ]
                    
                    # Wait for all tasks with overall timeout
                    threads = await asyncio.wait_for(
                        asyncio.gather(*tasks, return_exceptions=True), 
                        timeout=120  # 2 minute overall timeout
                    )
                    
                    # Filter out exceptions and log them
                    valid_threads = []
                    for i, thread in enumerate(threads):
                        if isinstance(thread, Exception):
                            logger.error(f"Exception fetching thread {thread_ids[i]}: {thread}")
                        elif thread and not thread.get("error"):
                            valid_threads.append(thread)
                        else:
                            logger.warning(f"Failed to fetch thread {thread_ids[i]}: {thread.get('error', 'Unknown error')}")
                    
                    threads = valid_threads
                    
                except asyncio.TimeoutError:
                    logger.error(f"Timeout fetching threads for user {user_id}")
                    return [{"error": "Timeout fetching email threads"}]
                except Exception as e:
                    logger.error(f"Error in parallel thread fetching for user {user_id}: {e}")
                    return [{"error": f"Error fetching threads: {str(e)}"}]

        # Clean the threads before filtering
        logger.info(f"Cleaning {len(threads)} threads for user {user_id}")
        cleaned_threads = clean_threads(threads)
        
        # Log cleaning statistics
        cleaning_stats = get_cleaning_stats(threads, cleaned_threads)
        logger.info(f"Thread cleaning completed for user {user_id}", extra={
            "cleaning_stats": cleaning_stats,
            "user_id": user_id
        })
        
        # Filter threads and messages for content analysis
        logger.info(f"Filtering {len(cleaned_threads)} cleaned threads for content analysis")
        filtered_threads, filtering_stats = filter_threads_for_content_analysis(cleaned_threads)
        
        # Log filtering statistics
        filter_rate = (filtering_stats["filtered_messages"] / max(filtering_stats["total_messages"], 1)) * 100
        logger.info(f"Thread filtering completed for user {user_id}", extra={
            "filtering_stats": filtering_stats,
            "filter_rate_percentage": round(filter_rate, 1),
            "user_id": user_id
        })
        
        # Update timestamp after successful fetch (quota optimization)
        if refresh_mode:
            try:
                await update_last_gmail_fetch(user_id)
                logger.info(f"Updated lastGmailFetch timestamp for user {user_id}")
            except Exception as e:
                logger.error(f"Failed to update lastGmailFetch timestamp for user {user_id}: {e}")
                # Don't fail the whole request if timestamp update fails
        
        logger.info(f"Successfully completed Gmail fetch for user {user_id}: {len(filtered_threads)} threads returned")
        return filtered_threads
        
    except HttpError as e:
        try:
            error_details = json.loads(e.content.decode())
            error_message = error_details.get('error', {}).get('message', str(e))
        except:
            error_message = str(e)
        logger.error(f"Gmail API error in fetch_threads for user {user_id}: {error_message}")
        return [{"error": error_message}]
    except Exception as e:
        logger.error(f"Error in fetch_threads for user {user_id}: {e}", exc_info=True)
        return [{"error": str(e)}]