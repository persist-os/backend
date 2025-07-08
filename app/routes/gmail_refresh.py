from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
import logging
from app.gmail_toolkit.fetch_threads import fetch_threads
from app.gmail_toolkit.credentials import get_gmail_credentials
from app.gmail_toolkit.gmail_labeling import filter_unprocessed_messages, mark_messages_as_processed, ensure_significant_label_exists, add_significant_label_to_messages
from app.convex_toolkit.api.gmail_profile import store_all_gmail_data
from googleapiclient.discovery import build
from app.utility.gmail_ai_filter import filter_relevant_gmail_messages_with_gemini
from app.agents.chat_engine.user_info_fetcher import get_user_info
import os

router = APIRouter(prefix="/gmail", tags=["Gmail"])

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@router.post("/batch-refresh")
async def refresh_gmail_batch(request: Request):
    """
    Fetches the user's Gmail profile and latest threads, then stores only relevant emails (as judged by Gemini) in Convex.
    Returns a status dict with counts and storage result.
    """
    try:
        logger.info(f"[GMAIL BATCH REFRESH] Incoming request: {request.method} {request.url.path}")
        logger.info(f"[GMAIL BATCH REFRESH] Headers: {dict(request.headers)}")
        # Try to read the body for logging (non-blocking for GET, safe for POST)
        body_bytes = await request.body()
        logger.info(f"[GMAIL BATCH REFRESH] Raw body: {body_bytes}")
        # Reset the stream for downstream consumers (FastAPI handles this for JSON parsing)

        user_id = getattr(request.state, "user_id", None)
        if user_id:
            logger.info(f"[GMAIL BATCH REFRESH] user_id found in request.state: {user_id}")
        else:
            logger.info("[GMAIL BATCH REFRESH] user_id not found in request.state, trying JSON body...")
            try:
                body = await request.json()
                user_id = body.get("user_id")
                logger.info(f"[GMAIL BATCH REFRESH] user_id found in JSON body: {user_id}")
            except Exception as e:
                logger.warning(f"[GMAIL BATCH REFRESH] Could not parse JSON body or user_id missing: {e}")
                user_id = None
        if not user_id:
            logger.warning("[GMAIL BATCH REFRESH] No user_id found, returning early.")
            return {"status": "success", "message": "Batch refresh enqueued (no user_id provided)"}
        logger.info(f"Received Gmail batch refresh request for user_id={user_id}")
        # 1. Get Gmail credentials
        credentials = await get_gmail_credentials(user_id)
        # 2. Get Gmail profile (for email address)
        service = build('gmail', 'v1', credentials=credentials)
        account = service.users().getProfile(userId='me').execute()
        if 'emailAddress' in account and 'email' not in account:
            account['email'] = account['emailAddress']
        # 3. Fetch latest threads 
        max_threads = int(os.environ.get("GMAIL_BATCH_MAX_THREADS", 200))
        threads = await fetch_threads(user_id, max_results=max_threads)
        # 4. Flatten all messages from threads
        all_messages = []
        for thread in threads:
            all_messages.extend(thread.get("messages", []))
        
        # 4.5. Filter out already processed messages
        unprocessed_messages = await filter_unprocessed_messages(service, all_messages)
        logger.info(f"Filtered {len(all_messages)} messages -> {len(unprocessed_messages)} unprocessed")

        # Build a set of IDs for unprocessed messages
        unprocessed_message_ids = set(msg["id"] for msg in unprocessed_messages)

        # 5. Fetch persona for this user
        user_info = await get_user_info(user_id)
        persona = user_info.get("persona") if user_info else None

        # 6. Use Gemini AI filter utility to get relevant message IDs (persona-aware)
        relevant_message_ids = await filter_relevant_gmail_messages_with_gemini(unprocessed_messages, persona=persona)

        # 7. For any thread that contains a relevant new message, include the entire thread for storage
        filtered_threads = []
        filtered_messages = []
        for thread in threads:
            thread_message_ids = set(m["id"] for m in thread.get("messages", []))
            # If any message in this thread is both unprocessed and relevant, include the whole thread
            if thread_message_ids & set(relevant_message_ids):
                filtered_threads.append(thread)
                # Only add relevant messages from this thread
                filtered_messages.extend([m for m in thread.get("messages", []) if m["id"] in relevant_message_ids])

        # 8. Store all relevant messages and full threads for preservation
        result = await store_all_gmail_data(user_id, account, filtered_messages, filtered_threads)

        # 9. Mark only the new (unprocessed) messages as processed
        all_processed_ids = [msg["id"] for msg in unprocessed_messages]
        if all_processed_ids:
            await mark_messages_as_processed(service, all_processed_ids)
            logger.info(f"Marked {len(all_processed_ids)} messages as processed")

        # Add HeyContent-Significant label to all relevant messages
        if relevant_message_ids:
            significant_label_id = await ensure_significant_label_exists(service)
            await add_significant_label_to_messages(service, list(relevant_message_ids), significant_label_id)
            logger.info(f"Added HeyContent-Significant label to {len(relevant_message_ids)} relevant messages")

        return {
            "status": "success",
            "threads_fetched": len(threads),
            "total_messages": len(all_messages),
            "unprocessed_messages": len(unprocessed_messages),
            "relevant_threads": len(filtered_threads),
            "relevant_messages": len(filtered_messages),
            "account_email": account.get('email'),
            "convex_result": result
        }
    except Exception as e:
        logger.exception("Error in Gmail batch refresh endpoint")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})
