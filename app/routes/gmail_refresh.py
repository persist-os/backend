"""
Gmail Refresh API

This module provides endpoints for Gmail processing and partnership opportunity discovery.

OPTIMIZED FLOW (RECOMMENDED):
- `/smart-refresh` - Single optimized endpoint that handles everything:
  * Only processes emails without ProcessedByHeyContent label
  * Learns from existing user label changes
  * Classifies new emails using AI + persona
  * Marks ALL processed emails with ProcessedByHeyContent label
  * Saves only emails with category labels to Convex

LEGACY MULTI-STEP FLOW (DEPRECATED):
- `/fetch-emails` - Step 1: Fetch Gmail threads and filter processed messages
- `/analyze-emails` - Step 2: Run AI classification on fetched emails
- `/store-emails` - Step 3: Store significant emails and threads in Convex
- `/finalize-emails` - Step 4: Mark messages as processed and add labels
- `/reprocess-emails` - Legacy reprocessing with learning

The new smart-refresh endpoint combines all steps into one optimized call,
reducing API overhead and improving performance.
"""
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
import logging
from app.gmail_toolkit.fetch_threads import fetch_threads
from app.gmail_toolkit.credentials import get_gmail_credentials
from app.gmail_toolkit.gmail_labeling import (
    filter_unprocessed_messages,
    mark_messages_as_processed,
    ensure_significant_label_exists,
    add_significant_label_to_messages,
    add_category_labels_to_messages,
    ensure_all_category_labels_exist,
    ensure_category_label_exists,
    detect_user_label_feedback,
    learn_from_user_behavior
)
from app.convex_toolkit.api.gmail_profile import store_all_gmail_data
from googleapiclient.discovery import build
from app.utility.gmail_ai_filter import filter_relevant_gmail_messages_with_gemini
from app.agents.chat_engine.user_info_fetcher import get_user_info
import os
import asyncio
from datetime import datetime
import time
from typing import Dict, Any, Optional

router = APIRouter(prefix="/gmail", tags=["Gmail"])

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# ==============================================================================
# CACHE TO PREVENT REDUNDANT GMAIL API CALLS
# ==============================================================================

# Simple in-memory cache to store Gmail data between sequential API calls
gmail_refresh_cache: Dict[str, Dict[str, Any]] = {}
CACHE_TTL = 300  # 5 minutes TTL

def get_cached_gmail_data(user_id: str) -> Optional[Dict[str, Any]]:
    """Get cached Gmail data for a user if still valid."""
    if user_id not in gmail_refresh_cache:
        return None
    
    cache_entry = gmail_refresh_cache[user_id]
    if time.time() - cache_entry.get("timestamp", 0) > CACHE_TTL:
        # Cache expired, remove it
        del gmail_refresh_cache[user_id]
        return None
    
    logger.info(f"[CACHE HIT] Using cached Gmail data for user {user_id}")
    return cache_entry["data"]

def cache_gmail_data(user_id: str, data: Dict[str, Any]) -> None:
    """Cache Gmail data for a user."""
    gmail_refresh_cache[user_id] = {
        "data": data,
        "timestamp": time.time()
    }
    logger.info(f"[CACHE SET] Cached Gmail data for user {user_id}")

def clear_gmail_cache(user_id: str) -> None:
    """Clear cached Gmail data for a user."""
    if user_id in gmail_refresh_cache:
        del gmail_refresh_cache[user_id]
        logger.info(f"[CACHE CLEAR] Cleared Gmail cache for user {user_id}")

# ==============================================================================
# NEW SEQUENTIAL ROUTES FOR PROGRESS TRACKING
# ==============================================================================

@router.post("/fetch-emails")
async def fetch_emails(request: Request):
    """
    Step 1: Fetch Gmail threads and filter out already processed messages.
    Returns thread and message counts for progress tracking.
    """
    try:
        # Get user_id from request state (set by authentication middleware)
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            # Fallback to reading from request body if not in state
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception as e:
                logger.warning(f"[GMAIL FETCH EMAILS] Could not parse JSON body: {e}")
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL FETCH EMAILS] Starting step 1: fetch emails for user_id={user_id}")
        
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
        logger.info(f"[GMAIL FETCH EMAILS] Filtered {len(all_messages)} messages -> {len(unprocessed_messages)} unprocessed")
        
        # Cache the data for subsequent API calls to avoid redundant fetching
        cache_gmail_data(user_id, {
            "credentials": credentials,
            "service": service,
            "account": account,
            "threads": threads,
            "all_messages": all_messages,
            "unprocessed_messages": unprocessed_messages,
            "max_threads": max_threads
        })
        
        # Calculate original counts before filtering (for display purposes)
        original_thread_count = len(threads) if threads else 0
        original_message_count = len(all_messages) if all_messages else 0
        
        return {
            "status": "success",
            "step": "fetch_complete",
            "thread_count": len(threads),
            "message_count": len(all_messages),
            "unprocessed_count": len(unprocessed_messages),
            "account_email": account.get('email'),
            "message": f"🔍 Discovered {original_thread_count} email threads with {original_message_count} messages. Filtered out spam and system emails, keeping {len(threads)} quality threads for analysis!"
        }
        
    except Exception as e:
        logger.exception("[GMAIL FETCH EMAILS] Error in fetch emails step")
        # Clear cache on error to prevent memory leaks (if user_id is available)
        user_id = getattr(request.state, "user_id", None)
        if user_id:
            clear_gmail_cache(user_id)
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/analyze-emails")  
async def analyze_emails(request: Request):
    """
    Step 2: Run AI significance classification on fetched emails using user persona.
    Returns count of significant emails detected.
    """
    try:
        # Get user_id from request state (set by authentication middleware)
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            # Fallback to reading from request body if not in state
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception as e:
                logger.warning(f"[GMAIL ANALYZE EMAILS] Could not parse JSON body: {e}")
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL ANALYZE EMAILS] Starting step 2: analyze emails for user_id={user_id}")
        
        # Try to get cached data first to avoid redundant Gmail API calls
        cached_data = get_cached_gmail_data(user_id)
        if cached_data:
            threads = cached_data["threads"]
            all_messages = cached_data["all_messages"]
            unprocessed_messages = cached_data["unprocessed_messages"]
        else:
            # Fallback to re-fetching if cache miss (shouldn't happen in normal flow)
            logger.warning(f"[GMAIL ANALYZE EMAILS] Cache miss for user {user_id}, re-fetching data")
            credentials = await get_gmail_credentials(user_id)
            service = build('gmail', 'v1', credentials=credentials)
            
            max_threads = int(os.environ.get("GMAIL_BATCH_MAX_THREADS", 200))
            threads = await fetch_threads(user_id, max_results=max_threads)
            
            all_messages = []
            for thread in threads:
                all_messages.extend(thread.get("messages", []))
            
            unprocessed_messages = await filter_unprocessed_messages(service, all_messages)
        
        # 5. Fetch persona for this user
        user_info = await get_user_info(user_id)
        persona = user_info.get("persona") if user_info else None
        
        # 6. Use Gemini AI filter utility to get relevant message IDs (persona-aware)
        category_mapping = await filter_relevant_gmail_messages_with_gemini(unprocessed_messages, persona=persona)
        
        # Extract relevant message IDs (excluding "none" category)
        relevant_message_ids = [msg_id for msg_id, category in category_mapping.items() if category != "none"]
        
        # Count messages by category
        category_counts = {}
        for category in category_mapping.values():
            category_counts[category] = category_counts.get(category, 0) + 1
        
        logger.info(f"[GMAIL ANALYZE EMAILS] Found {len(relevant_message_ids)} significant emails from {len(unprocessed_messages)} unprocessed messages")
        logger.info(f"[GMAIL ANALYZE EMAILS] Category breakdown: {category_counts}")
        
        return {
            "status": "success",
            "step": "analyze_complete",
            "significant_count": len(relevant_message_ids),
            "total_analyzed": len(unprocessed_messages),
            "category_breakdown": category_counts,
            "persona_applied": persona is not None,
            "message": f"✨ Found {len(relevant_message_ids)} amazing partnership opportunities from {len(unprocessed_messages)} quality emails that match your creator style!"
        }
        
    except Exception as e:
        logger.exception("[GMAIL ANALYZE EMAILS] Error in analyze emails step")
        # Don't clear cache on error - keep it for potential retries
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/store-emails")
async def store_emails(request: Request):
    """
    Step 3: Store significant emails and threads in Convex.
    Returns count of stored items.
    """
    try:
        # Get user_id from request state (set by authentication middleware)
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            # Fallback to reading from request body if not in state
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception as e:
                logger.warning(f"[GMAIL STORE EMAILS] Could not parse JSON body: {e}")
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL STORE EMAILS] Starting step 3: store emails for user_id={user_id}")
        
        # Try to get cached data first to avoid redundant Gmail API calls
        cached_data = get_cached_gmail_data(user_id)
        if cached_data:
            threads = cached_data["threads"]
            all_messages = cached_data["all_messages"]
            unprocessed_messages = cached_data["unprocessed_messages"]
            account = cached_data["account"]
        else:
            # Fallback to re-fetching if cache miss (shouldn't happen in normal flow)
            logger.warning(f"[GMAIL STORE EMAILS] Cache miss for user {user_id}, re-fetching data")
            credentials = await get_gmail_credentials(user_id)
            service = build('gmail', 'v1', credentials=credentials)
            account = service.users().getProfile(userId='me').execute()
            if 'emailAddress' in account and 'email' not in account:
                account['email'] = account['emailAddress']
            
            max_threads = int(os.environ.get("GMAIL_BATCH_MAX_THREADS", 200))
            threads = await fetch_threads(user_id, max_results=max_threads)
            
            all_messages = []
            for thread in threads:
                all_messages.extend(thread.get("messages", []))
            
            unprocessed_messages = await filter_unprocessed_messages(service, all_messages)
        
        # Get persona and classify
        user_info = await get_user_info(user_id)
        persona = user_info.get("persona") if user_info else None
        category_mapping = await filter_relevant_gmail_messages_with_gemini(unprocessed_messages, persona=persona)
        
        # Extract relevant message IDs (excluding "none" category)
        relevant_message_ids = [msg_id for msg_id, category in category_mapping.items() if category != "none"]
        
        logger.info(f"[GMAIL STORE EMAILS] Category mapping: {category_mapping}")
        logger.info(f"[GMAIL STORE EMAILS] Relevant message IDs: {relevant_message_ids}")
        
        # 7. For any thread that contains a relevant new message, include the entire thread for storage
        filtered_threads = []
        filtered_messages = []
        for thread in threads:
            thread_message_ids = set(m["id"] for m in thread.get("messages", []))
            # If any message in this thread is both unprocessed and relevant, include the whole thread for storage
            if thread_message_ids & set(relevant_message_ids):
                # Determine the thread category from the relevant messages (prioritize highest-value category)
                thread_category = None
                thread_categories = []
                for m in thread.get("messages", []):
                    if m["id"] in category_mapping:
                        msg_category = category_mapping[m["id"]]
                        if msg_category != "none":
                            thread_categories.append(msg_category)
                
                # Pick the highest-priority category for this thread
                if thread_categories:
                    category_priority = {"partnership": 1, "media": 2, "business": 3, "community": 4}
                    thread_category = min(thread_categories, key=lambda x: category_priority.get(x, 999))
                
                filtered_threads.append({**thread, "category": thread_category})
                
                # Add all relevant messages from this thread with their categories
                for m in thread.get("messages", []):
                    if m["id"] in relevant_message_ids:
                        message_with_category = {**m, "category": category_mapping.get(m["id"], "none")}
                        filtered_messages.append(message_with_category)

        # 8. Store all relevant messages and full threads for preservation
        result = await store_all_gmail_data(user_id, account, filtered_messages, filtered_threads)
        
        logger.info(f"[GMAIL STORE EMAILS] Stored {len(filtered_messages)} messages and {len(filtered_threads)} threads")
        
        return {
            "status": "success",
            "step": "store_complete",
            "stored_messages": len(filtered_messages),
            "stored_threads": len(filtered_threads),
            "convex_result": result,
            "message": f"💾 Safely stored {len(filtered_messages)} partnership opportunities for you to explore!"
        }
        
    except Exception as e:
        logger.exception("[GMAIL STORE EMAILS] Error in store emails step")
        # Don't clear cache on error - keep it for potential retries
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/finalize-emails")
async def finalize_emails(request: Request):
    """
    Step 4: Mark messages as processed and add HeyContent-Significant labels.
    Returns final processing counts.
    """
    try:
        # Get user_id from request state (set by authentication middleware)
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            # Fallback to reading from request body if not in state
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception as e:
                logger.warning(f"[GMAIL FINALIZE EMAILS] Could not parse JSON body: {e}")
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL FINALIZE EMAILS] Starting step 4: finalize emails for user_id={user_id}")
        
        # Try to get cached data first to avoid redundant Gmail API calls
        cached_data = get_cached_gmail_data(user_id)
        if cached_data:
            threads = cached_data["threads"]
            all_messages = cached_data["all_messages"]
            unprocessed_messages = cached_data["unprocessed_messages"]
            service = cached_data["service"]
        else:
            # Fallback to re-fetching if cache miss (shouldn't happen in normal flow)
            logger.warning(f"[GMAIL FINALIZE EMAILS] Cache miss for user {user_id}, re-fetching data")
            credentials = await get_gmail_credentials(user_id)
            service = build('gmail', 'v1', credentials=credentials)
            
            max_threads = int(os.environ.get("GMAIL_BATCH_MAX_THREADS", 200))
            threads = await fetch_threads(user_id, max_results=max_threads)
            
            all_messages = []
            for thread in threads:
                all_messages.extend(thread.get("messages", []))
            
            unprocessed_messages = await filter_unprocessed_messages(service, all_messages)
        
        # Get persona and classify
        user_info = await get_user_info(user_id)
        persona = user_info.get("persona") if user_info else None
        category_mapping = await filter_relevant_gmail_messages_with_gemini(unprocessed_messages, persona=persona)
        
        # Extract relevant message IDs (excluding "none" category)
        relevant_message_ids = [msg_id for msg_id, category in category_mapping.items() if category != "none"]
        
        logger.info(f"[GMAIL FINALIZE EMAILS] Category mapping: {category_mapping}")
        logger.info(f"[GMAIL FINALIZE EMAILS] Relevant message IDs: {relevant_message_ids}")
        
        # 9. Mark only the new (unprocessed) messages as processed
        all_processed_ids = [msg["id"] for msg in unprocessed_messages]
        if all_processed_ids:
            await mark_messages_as_processed(service, all_processed_ids)
            logger.info(f"[GMAIL FINALIZE EMAILS] Marked {len(all_processed_ids)} messages as processed")

        # Add category-specific labels to relevant messages
        labeled_count = 0
        if category_mapping:
            # Group messages by category for efficient labeling
            category_groups = {}
            for msg_id, category in category_mapping.items():
                if category != "none":
                    if category not in category_groups:
                        category_groups[category] = []
                    category_groups[category].append(msg_id)
            
            # Create and apply category-specific labels
            for category, message_ids in category_groups.items():
                try:
                    # Ensure category label exists (function expects category key, not full label name)
                    category_label_id = await ensure_category_label_exists(service, category)
                    
                    # Apply category label to messages
                    await add_significant_label_to_messages(service, message_ids, category_label_id)
                    labeled_count += len(message_ids)
                    
                    category_label_name = f"HeyContent-{category.title()}"
                    logger.info(f"[GMAIL FINALIZE EMAILS] Added {category_label_name} label to {len(message_ids)} messages")
                except Exception as e:
                    logger.error(f"[GMAIL FINALIZE EMAILS] Error applying {category} labels: {e}")
                    
            logger.info(f"[GMAIL FINALIZE EMAILS] Total labeled messages: {labeled_count}")

        # Clear cache after successful completion to free memory
        clear_gmail_cache(user_id)

        return {
            "status": "success",
            "step": "finalize_complete",
            "processed_count": len(all_processed_ids),
            "labeled_count": labeled_count,
            "category_breakdown": {category: len(msgs) for category, msgs in category_groups.items()} if 'category_groups' in locals() else {},
            "message": f"🎉 Partnership Hub setup complete! {labeled_count} amazing opportunities are ready for you to explore!"
        }
        
    except Exception as e:
        logger.exception("[GMAIL FINALIZE EMAILS] Error in finalize emails step")
        # Clear cache on error to prevent memory leaks (if user_id is available)
        user_id = getattr(request.state, "user_id", None)
        if user_id:
            clear_gmail_cache(user_id)
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/reprocess-emails")
async def reprocess_emails(request: Request):
    """
    Reprocess emails ignoring previous processing labels.
    This allows users to re-analyze their emails with updated AI or persona.
    """
    try:
        # Get user_id from request state
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
                # Get optional parameters
                max_threads = body.get("max_threads", 200)
                force_reprocess = body.get("force_reprocess", False)
                category_filter = body.get("category_filter", None)  # Optional: only reprocess specific categories
            except Exception as e:
                logger.warning(f"[GMAIL REPROCESS] Could not parse JSON body: {e}")
                user_id = None
                max_threads = 200
                force_reprocess = False
                category_filter = None
        else:
            max_threads = 200
            force_reprocess = False
            category_filter = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL REPROCESS] Starting smart reprocessing for user_id={user_id}, max_threads={max_threads}, force_reprocess={force_reprocess}")
        
        # 1. Get Gmail credentials and service
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        account = service.users().getProfile(userId='me').execute()
        if 'emailAddress' in account and 'email' not in account:
            account['email'] = account['emailAddress']
        
        # 2. FIRST: Learn from user label changes (if not force reprocessing)
        learning_signals = {}
        if not force_reprocess:
            try:
                logger.info(f"[GMAIL REPROCESS] Learning from user label changes...")
                learning_result = await learn_from_user_behavior(service, user_id)
                learning_signals = learning_result
                logger.info(f"[GMAIL REPROCESS] Learning complete: {learning_result}")
            except Exception as e:
                logger.warning(f"[GMAIL REPROCESS] Learning failed (continuing anyway): {e}")
                learning_signals = {"status": "error", "feedback_count": 0}
        
        # 3. Fetch threads (ignoring processed labels if force_reprocess)
        threads = await fetch_threads(user_id, max_results=max_threads)
        
        # 4. Flatten messages
        all_messages = []
        for thread in threads:
            all_messages.extend(thread.get("messages", []))
        
        # 5. Filter messages based on reprocessing mode
        if force_reprocess:
            # Reprocess all messages regardless of processed labels
            messages_to_process = all_messages
            logger.info(f"[GMAIL REPROCESS] Force reprocessing {len(messages_to_process)} messages")
        else:
            # Only reprocess unprocessed messages
            messages_to_process = await filter_unprocessed_messages(service, all_messages)
            logger.info(f"[GMAIL REPROCESS] Smart reprocessing {len(messages_to_process)} unprocessed messages")
        
        if not messages_to_process:
            learned_count = learning_signals.get("feedback_count", 0) if learning_signals else 0
            return {
                "status": "success",
                "step": "reprocess_complete",
                "processed_count": 0,
                "learned_signals": learned_count,
                "message": f"✨ All caught up! {f'Learned from {learned_count} of your label changes.' if learned_count > 0 else 'No new emails to process.'}"
            }
        
        # 6. Get user persona
        user_info = await get_user_info(user_id)
        persona = user_info.get("persona") if user_info else None
        
        # 7. Re-classify messages to find missed opportunities
        logger.info(f"[GMAIL REPROCESS] Finding missed opportunities in {len(messages_to_process)} messages")
        category_mapping = await filter_relevant_gmail_messages_with_gemini(messages_to_process, persona=persona)
        
        # 8. Filter by category if specified
        if category_filter:
            original_mapping = category_mapping.copy()
            category_mapping = {
                msg_id: category for msg_id, category in category_mapping.items()
                if category in category_filter
            }
            logger.info(f"[GMAIL REPROCESS] Filtered by categories {category_filter}: {len(original_mapping)} -> {len(category_mapping)} messages")
        
        # Extract relevant message IDs
        relevant_message_ids = [msg_id for msg_id, category in category_mapping.items() if category != "none"]
        
        # 9. Store reprocessed data
        filtered_threads = []
        filtered_messages = []
        
        if relevant_message_ids:
            # Find threads containing relevant messages
            for thread in threads:
                thread_message_ids = set(m["id"] for m in thread.get("messages", []))
                if thread_message_ids & set(relevant_message_ids):
                    # Determine thread category
                    thread_categories = []
                    for m in thread.get("messages", []):
                        if m["id"] in category_mapping:
                            msg_category = category_mapping[m["id"]]
                            if msg_category != "none":
                                thread_categories.append(msg_category)
                    
                    # Pick highest-priority category
                    thread_category = None
                    if thread_categories:
                        category_priority = {"partnership": 1, "media": 2, "business": 3, "community": 4}
                        thread_category = min(thread_categories, key=lambda x: category_priority.get(x, 999))
                    
                    filtered_threads.append({**thread, "category": thread_category})
                    
                    # Add relevant messages with categories
                    for m in thread.get("messages", []):
                        if m["id"] in relevant_message_ids:
                            message_with_category = {**m, "category": category_mapping.get(m["id"], "none")}
                            filtered_messages.append(message_with_category)
            
            # Store in Convex
            result = await store_all_gmail_data(user_id, account, filtered_messages, filtered_threads)
            logger.info(f"[GMAIL REPROCESS] Stored {len(filtered_messages)} messages and {len(filtered_threads)} threads")
        
        # 10. Apply updated category labels
        labeled_count = 0
        category_groups = {}
        
        if category_mapping:
            # Group messages by category
            for msg_id, category in category_mapping.items():
                if category != "none":
                    if category not in category_groups:
                        category_groups[category] = []
                    category_groups[category].append(msg_id)
            
            # Apply labels
            for category, message_ids in category_groups.items():
                try:
                    category_label_id = await ensure_category_label_exists(service, category)
                    await add_significant_label_to_messages(service, message_ids, category_label_id)
                    labeled_count += len(message_ids)
                    
                    category_label_name = f"HeyContent-{category.title()}"
                    logger.info(f"[GMAIL REPROCESS] Added {category_label_name} label to {len(message_ids)} messages")
                except Exception as e:
                    logger.error(f"[GMAIL REPROCESS] Error applying {category} labels: {e}")
        
        # 11. Mark messages as processed if not force reprocessing
        if not force_reprocess:
            processed_ids = [msg["id"] for msg in messages_to_process]
            if processed_ids:
                await mark_messages_as_processed(service, processed_ids)
                logger.info(f"[GMAIL REPROCESS] Marked {len(processed_ids)} messages as processed")
        
        # Count breakdown and prepare user-friendly message
        category_counts = {}
        for category in category_mapping.values():
            category_counts[category] = category_counts.get(category, 0) + 1
        
        learned_count = learning_signals.get("feedback_count", 0) if learning_signals else 0
        
        # Create user-friendly message
        message_parts = []
        if learned_count > 0:
            message_parts.append(f"✅ Learned from {learned_count} of your label changes")
        if labeled_count > 0:
            message_parts.append(f"🔍 Found {labeled_count} new opportunities")
        else:
            message_parts.append("📧 Searched for new opportunities")
        
        final_message = " • ".join(message_parts) if message_parts else "✨ All up to date!"
        
        logger.info(f"[GMAIL REPROCESS] Smart reprocessing complete. Learned: {learned_count}, Found: {labeled_count}")
        
        return {
            "status": "success",
            "step": "reprocess_complete",
            "processed_count": len(messages_to_process),
            "labeled_count": labeled_count,
            "learned_signals": learned_count,
            "stored_messages": len(filtered_messages),
            "stored_threads": len(filtered_threads),
            "category_breakdown": category_counts,
            "force_reprocess": force_reprocess,
            "message": final_message
        }
        
    except Exception as e:
        logger.exception("[GMAIL REPROCESS] Error in reprocess emails")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/learn-from-user-behavior")
async def learn_from_user_behavior_endpoint(request: Request):
    """
    Analyze user label modifications to learn from their corrections.
    This detects when users add/remove/change category labels and stores signals for future improvements.
    """
    try:
        # Get user_id from request state
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception as e:
                logger.warning(f"[GMAIL LEARNING] Could not parse JSON body: {e}")
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL LEARNING] Starting user behavior analysis for user_id={user_id}")
        
        # 1. Get Gmail credentials and service
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        
        # 2. Run comprehensive user behavior learning
        learning_result = await learn_from_user_behavior(service, user_id)
        
        logger.info(f"[GMAIL LEARNING] Learning result: {learning_result}")
        
        return {
            "status": "success",
            "step": "learning_complete",
            "learning_result": learning_result,
            "message": f"📚 Analyzed user behavior and detected {learning_result.get('feedback_count', 0)} learning signals!"
        }
        
    except Exception as e:
        logger.exception("[GMAIL LEARNING] Error in learning from user behavior")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/detect-user-feedback")
async def detect_user_feedback_endpoint(request: Request):
    """
    Detect specific user feedback on processed messages.
    This is a more targeted analysis for debugging or real-time feedback detection.
    """
    try:
        # Get user_id from request state
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
                message_ids = body.get("message_ids", [])  # Optional: specific messages to check
            except Exception as e:
                logger.warning(f"[GMAIL FEEDBACK] Could not parse JSON body: {e}")
                user_id = None
                message_ids = []
        else:
            message_ids = []
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL FEEDBACK] Detecting user feedback for user_id={user_id}")
        
        # 1. Get Gmail credentials and service
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        
        # 2. If no specific message IDs provided, get all processed messages
        if not message_ids:
            from app.gmail_toolkit.gmail_labeling import ensure_processed_label_exists, get_processed_message_ids
            processed_label_id = await ensure_processed_label_exists(service)
            processed_message_ids = list(await get_processed_message_ids(service, processed_label_id))
        else:
            processed_message_ids = message_ids
        
        # 3. Detect user feedback
        feedback = await detect_user_label_feedback(service, processed_message_ids)
        
        logger.info(f"[GMAIL FEEDBACK] Detected feedback: {feedback}")
        
        return {
            "status": "success",
            "step": "feedback_detected",
            "processed_messages_checked": len(processed_message_ids),
            "feedback": feedback,
            "feedback_summary": {k: len(v) for k, v in feedback.items()},
            "message": f"🔍 Checked {len(processed_message_ids)} messages and found {sum(len(v) for v in feedback.values())} feedback signals!"
        }
        
    except Exception as e:
        logger.exception("[GMAIL FEEDBACK] Error in detecting user feedback")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/smart-refresh")
async def smart_refresh_emails(request: Request):
    """
    Optimized single-endpoint Gmail processing that:
    1. Fetches only emails without ProcessedByHeyContent label
    2. Learns from existing user label changes 
    3. Classifies new emails using AI + persona
    4. Marks ALL processed emails with ProcessedByHeyContent label
    5. Saves only emails with category labels to Convex
    
    This replaces the multi-step fetch/analyze/store/finalize flow with one optimized call.
    """
    try:
        # Get user_id from request state (set by authentication middleware)
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            # Fallback to reading from request body if not in state
            try:
                body = await request.json()
                user_id = body.get("user_id")
                max_threads = body.get("max_threads", 200)
            except Exception as e:
                logger.warning(f"[GMAIL SMART REFRESH] Could not parse JSON body: {e}")
                user_id = None
                max_threads = 200
        else:
            max_threads = 200
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        logger.info(f"[GMAIL SMART REFRESH] Starting optimized refresh for user_id={user_id}")
        
        # 1. Get Gmail credentials and service
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        account = service.users().getProfile(userId='me').execute()
        if 'emailAddress' in account and 'email' not in account:
            account['email'] = account['emailAddress']
        
        # 2. FIRST: Learn from existing user label changes (this helps improve future classifications)
        learning_signals = {}
        try:
            logger.info(f"[GMAIL SMART REFRESH] Learning from user label changes...")
            learning_result = await learn_from_user_behavior(service, user_id)
            learning_signals = learning_result
            logger.info(f"[GMAIL SMART REFRESH] Learning result: {learning_result}")
        except Exception as e:
            logger.warning(f"[GMAIL SMART REFRESH] Learning failed (continuing anyway): {e}")
            learning_signals = {"status": "error", "feedback_count": 0}
        
        # 3. Fetch threads and extract messages
        max_threads = int(os.environ.get("GMAIL_BATCH_MAX_THREADS", max_threads))
        threads = await fetch_threads(user_id, max_results=max_threads)
        
        # Flatten all messages from threads
        all_messages = []
        for thread in threads:
            all_messages.extend(thread.get("messages", []))
        
        # 4. Filter to ONLY unprocessed messages (this is the key optimization)
        unprocessed_messages = await filter_unprocessed_messages(service, all_messages)
        logger.info(f"[GMAIL SMART REFRESH] Filtered {len(all_messages)} total messages -> {len(unprocessed_messages)} unprocessed")
        
        if not unprocessed_messages:
            learned_count = learning_signals.get("feedback_count", 0) if learning_signals else 0
            return {
                "status": "success", 
                "step": "complete",
                "processed_count": 0,
                "labeled_count": 0,
                "stored_count": 0,
                "learned_signals": learned_count,
                "message": f"✨ All caught up! {f'Learned from {learned_count} of your label changes.' if learned_count > 0 else 'No new emails to process.'}"
            }
        
        # 5. Get user persona for personalized classification
        user_info = await get_user_info(user_id)
        persona = user_info.get("persona") if user_info else None
        
        # 6. Classify ONLY the new/unprocessed emails
        logger.info(f"[GMAIL SMART REFRESH] Classifying {len(unprocessed_messages)} new emails")
        category_mapping = await filter_relevant_gmail_messages_with_gemini(unprocessed_messages, persona=persona)
        
        # Extract messages with category labels (excluding "none")
        categorized_message_ids = [msg_id for msg_id, category in category_mapping.items() if category != "none"]
        
        # Count by category for reporting
        category_counts = {}
        for category in category_mapping.values():
            category_counts[category] = category_counts.get(category, 0) + 1
        
        logger.info(f"[GMAIL SMART REFRESH] Found {len(categorized_message_ids)} categorized emails from {len(unprocessed_messages)} new messages")
        logger.info(f"[GMAIL SMART REFRESH] Category breakdown: {category_counts}")
        
        # 7. Store ONLY categorized emails and their COMPLETE threads in Convex
        stored_messages = []
        stored_threads = []
        
        if categorized_message_ids:
            # Find threads containing categorized messages
            for thread in threads:
                thread_message_ids = set(m["id"] for m in thread.get("messages", []))
                if thread_message_ids & set(categorized_message_ids):
                    # Determine thread category from the categorized messages
                    thread_categories = []
                    for m in thread.get("messages", []):
                        if m["id"] in category_mapping:
                            msg_category = category_mapping[m["id"]]
                            if msg_category != "none":
                                thread_categories.append(msg_category)
                    
                    # Pick highest-priority category
                    thread_category = None
                    if thread_categories:
                        category_priority = {"partnership": 1, "media": 2, "business": 3, "community": 4}
                        thread_category = min(thread_categories, key=lambda x: category_priority.get(x, 999))
                    
                    stored_threads.append({**thread, "category": thread_category})
                    
                    # IMPORTANT: Include ALL messages from this thread (even previously processed ones)
                    # This ensures thread context is preserved and updated even if some messages were already processed
                    for m in thread.get("messages", []):
                        # For new categorized messages, add the category
                        if m["id"] in categorized_message_ids:
                            message_with_category = {**m, "category": category_mapping.get(m["id"], "none")}
                            stored_messages.append(message_with_category)
                        # For existing messages in threads with new content, include them without category 
                        # (they may already have been categorized in previous runs)
                        else:
                            # Check if this message already has a category from previous processing
                            # If not, mark as "thread_context" to indicate it's included for thread completeness
                            message_with_context = {**m, "category": "thread_context"}
                            stored_messages.append(message_with_context)
            
            # Store in Convex
            result = await store_all_gmail_data(user_id, account, stored_messages, stored_threads)
            logger.info(f"[GMAIL SMART REFRESH] Stored {len(stored_messages)} messages (including thread context) and {len(stored_threads)} threads in Convex")
        
        # 8. Apply category labels to Gmail for categorized messages
        labeled_count = 0
        if category_mapping:
            # Group messages by category
            category_groups = {}
            for msg_id, category in category_mapping.items():
                if category != "none":
                    if category not in category_groups:
                        category_groups[category] = []
                    category_groups[category].append(msg_id)
            
            # Apply category labels
            for category, message_ids in category_groups.items():
                try:
                    category_label_id = await ensure_category_label_exists(service, category)
                    await add_significant_label_to_messages(service, message_ids, category_label_id)
                    labeled_count += len(message_ids)
                    
                    category_label_name = f"HeyContent-{category.title()}"
                    logger.info(f"[GMAIL SMART REFRESH] Added {category_label_name} label to {len(message_ids)} messages")
                except Exception as e:
                    logger.error(f"[GMAIL SMART REFRESH] Error applying {category} labels: {e}")
        
        # 9. Mark ALL processed messages (not just categorized ones) with ProcessedByHeyContent label
        all_processed_ids = [msg["id"] for msg in unprocessed_messages]
        if all_processed_ids:
            await mark_messages_as_processed(service, all_processed_ids)
            logger.info(f"[GMAIL SMART REFRESH] Marked {len(all_processed_ids)} messages as processed")
        
        # 10. Prepare user-friendly response
        learned_count = learning_signals.get("feedback_count", 0) if learning_signals else 0
        
        # Create user-friendly message
        message_parts = []
        if learned_count > 0:
            message_parts.append(f"✅ Learned from {learned_count} of your label changes")
        if labeled_count > 0:
            message_parts.append(f"🔍 Found {labeled_count} new opportunities")
        if len(stored_messages) > 0:
            message_parts.append(f"💾 Saved {len(stored_messages)} partnership emails")
        
        if not message_parts:
            message_parts.append("📧 Analyzed new emails")
        
        final_message = " • ".join(message_parts)
        
        logger.info(f"[GMAIL SMART REFRESH] Smart refresh complete. Processed: {len(all_processed_ids)}, Labeled: {labeled_count}, Stored: {len(stored_messages)}")
        
        return {
            "status": "success",
            "step": "complete", 
            "processed_count": len(all_processed_ids),
            "labeled_count": labeled_count,
            "stored_count": len(stored_messages),
            "learned_signals": learned_count,
            "category_breakdown": category_counts,
            "account_email": account.get('email'),
            "message": final_message
        }
        
    except Exception as e:
        logger.exception("[GMAIL SMART REFRESH] Error in smart refresh")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})
