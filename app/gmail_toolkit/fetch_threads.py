"""
Fetch threads from Gmail API for a user.
"""
from typing import Any, Dict, List, Optional
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from agno.utils.log import logger
from app.gmail_toolkit.credentials import get_gmail_credentials
from app.gmail_toolkit.clean_threads import clean_threads, get_cleaning_stats
import base64
import asyncio
from concurrent.futures import ThreadPoolExecutor

def extract_body(payload):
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

async def fetch_threads(
    user_id: str,
    max_results: int = 100, 
    label_ids: Optional[List[str]] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch threads for a user using the Gmail API.
    Returns a list of threads with thread_id, message_count, and messages (id, subject, from, snippet, label_ids, body, etc.).
    Now fetches thread details in parallel for speed, using a new service per thread for thread safety.
    """
    try:
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        request = service.users().threads().list(
            userId='me',
            maxResults=max_results,
            labelIds=label_ids,
            q=query
        )
        response = request.execute()
        thread_ids = [thread['id'] for thread in response.get('threads', [])]

        def fetch_thread_sync(credentials, thread_id):
            from googleapiclient.discovery import build
            service = build('gmail', 'v1', credentials=credentials)
            thread_data = service.users().threads().get(
                userId='me',
                id=thread_id,
                format='full'
            ).execute()
            # Enrich each message in the thread
            enriched_messages = []
            for msg in thread_data.get('messages', []):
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
                    "payload": payload,
                })
            thread_data["messages"] = enriched_messages
            return thread_data

        loop = asyncio.get_event_loop()
        threads = []
        if thread_ids:
            with ThreadPoolExecutor(max_workers=8) as executor:
                tasks = [loop.run_in_executor(executor, fetch_thread_sync, credentials, thread_id) for thread_id in thread_ids]
                threads = await asyncio.gather(*tasks)

        # Clean the threads before returning them
        logger.info(f"Cleaning {len(threads)} threads for user {user_id}")
        cleaned_threads = clean_threads(threads)
        
        # Log cleaning statistics
        stats = get_cleaning_stats(threads, cleaned_threads)
        logger.info(f"Thread cleaning completed for user {user_id}", extra={
            "cleaning_stats": stats,
            "user_id": user_id
        })
        
        return cleaned_threads
    except HttpError as e:
        import json
        error_details = json.loads(e.content.decode())
        error_message = error_details.get('error', {}).get('message', str(e))
        logger.error(f"Gmail API error in fetch_threads for user {user_id}: {error_message}")
        return [{"error": error_message}]
    except Exception as e:
        logger.error(f"Error in fetch_threads for user {user_id}: {e}")
        return [{"error": str(e)}]