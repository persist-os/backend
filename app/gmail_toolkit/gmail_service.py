"""
Core Gmail processing service for Cloud Run.

Provides high-level Gmail processing operations with caching, error handling,
and optimized batch processing for partnership opportunity discovery.
"""

import os
import logging
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from googleapiclient.discovery import build

from .credentials import get_gmail_credentials
from .fetch_threads import fetch_threads
from .gmail_labeling import (
    filter_unprocessed_messages,
    mark_messages_as_processed,
    add_labels_to_messages,
    ensure_category_label_exists,
    learn_from_user_behavior
)
from ..convex_toolkit.api.gmail_profile import store_all_gmail_data
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona
from ..utility.gmail_ai_filter import filter_relevant_gmail_messages_with_gemini
from ..rate_limiter.gmail_cache import (
    get_cached_gmail_data,
    cache_gmail_data, 
    clear_gmail_cache
)

logger = logging.getLogger(__name__)


class GmailService:
    """Core Gmail processing service with caching and error handling."""
    
    def __init__(self):
        self.max_threads = int(os.environ.get("GMAIL_BATCH_MAX_THREADS", 200))
        self.batch_size = 50  # For AI classification batching
    
    async def get_gmail_data_with_fallback(self, user_id: str, max_threads: int = None, refresh_mode: bool = False) -> Dict[str, Any]:
        """
        Get Gmail data with Redis caching and fallback for Cloud Run resilience.
        If cache miss or Redis unavailable, fetches fresh data.
        """
        logger.info(f"[GMAIL SERVICE] Getting Gmail data for user {user_id}")
        
        # Try cache first
        cached_data = await get_cached_gmail_data(user_id)
        if cached_data:
            logger.info(f"[GMAIL SERVICE] Using cached data for user {user_id}")
            return cached_data
        
        # Cache miss - fetch fresh data
        logger.info(f"[GMAIL SERVICE] Cache miss for user {user_id}, fetching fresh data")
        
        # Get Gmail credentials
        credentials = await get_gmail_credentials(user_id)
        
        # Get Gmail profile
        service = build('gmail', 'v1', credentials=credentials)
        account = service.users().getProfile(userId='me').execute()
        if 'emailAddress' in account and 'email' not in account:
            account['email'] = account['emailAddress']
        
        # Fetch latest threads with Cloud Run optimized limits
        effective_max_threads = min(max_threads or self.max_threads, self.max_threads)
        threads = await fetch_threads(user_id, max_results=effective_max_threads, refresh_mode=refresh_mode)
        
        # Flatten all messages from threads
        all_messages = []
        for thread in threads:
            all_messages.extend(thread.get("messages", []))
        
        # Filter out already processed messages
        unprocessed_messages = await filter_unprocessed_messages(service, all_messages)
        
        # Prepare data for caching
        gmail_data = {
            "credentials": credentials,
            "service": service,
            "account": account,
            "threads": threads,
            "all_messages": all_messages,
            "unprocessed_messages": unprocessed_messages,
            "max_threads": effective_max_threads
        }
        
        # Cache the data for subsequent API calls (fire and forget)
        asyncio.create_task(cache_gmail_data(user_id, gmail_data))
        
        logger.info(f"[GMAIL SERVICE] Fetched fresh data: {len(threads)} threads, {len(unprocessed_messages)} unprocessed")
        return gmail_data
    
    async def classify_messages_batch(
        self, 
        messages: List[Dict], 
        persona: str = None
    ) -> Dict[str, str]:
        """
        Classify messages in batches optimized for Cloud Run.
        Handles large volumes efficiently with memory management.
        """
        if not messages:
            return {}
        
        logger.info(f"[GMAIL SERVICE] Classifying {len(messages)} messages in batches of {self.batch_size}")
        
        # For large datasets, process in smaller batches
        if len(messages) > self.batch_size:
            all_results = {}
            for i in range(0, len(messages), self.batch_size):
                batch = messages[i:i+self.batch_size]
                batch_num = i//self.batch_size + 1
                total_batches = (len(messages) + self.batch_size - 1)//self.batch_size
                
                logger.info(f"[GMAIL SERVICE] Processing batch {batch_num}/{total_batches}")
                
                try:
                    batch_results = await filter_relevant_gmail_messages_with_gemini(batch, persona=persona)
                    all_results.update(batch_results)
                except Exception as e:
                    logger.error(f"[GMAIL SERVICE] Error processing batch {batch_num}: {e}")
                    # Continue with other batches rather than failing completely
                    continue
            
            return all_results
        else:
            return await filter_relevant_gmail_messages_with_gemini(messages, persona=persona)
    
    async def process_user_learning(self, user_id: str) -> Dict[str, Any]:
        """Learn from user label changes to improve future classifications."""
        try:
            logger.info(f"[GMAIL SERVICE] Learning from user behavior for {user_id}")
            credentials = await get_gmail_credentials(user_id)
            service = build('gmail', 'v1', credentials=credentials)
            return await learn_from_user_behavior(service, user_id)
        except Exception as e:
            logger.warning(f"[GMAIL SERVICE] Learning failed for {user_id}: {e}")
            return {"status": "error", "feedback_count": 0, "error": str(e)}
    
    async def store_processed_data(
        self, 
        user_id: str,
        account: Dict,
        threads: List[Dict],
        category_mapping: Dict[str, str]
    ) -> Tuple[List[Dict], List[Dict], Any]:
        """
        Store categorized emails and their complete threads in Convex.
        Returns stored messages, stored threads, and Convex result.
        """
        categorized_message_ids = [
            msg_id for msg_id, category in category_mapping.items() 
            if category != "none"
        ]
        
        stored_messages = []
        stored_threads = []
        
        if categorized_message_ids:
            # Find threads containing categorized messages
            for thread in threads:
                thread_message_ids = set(m["id"] for m in thread.get("messages", []))
                if thread_message_ids & set(categorized_message_ids):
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
                    
                    stored_threads.append({**thread, "category": thread_category})
                    
                    # Include ALL messages from threads with categorized content
                    for m in thread.get("messages", []):
                        if m["id"] in categorized_message_ids:
                            # New categorized message
                            message_with_category = {**m, "category": category_mapping.get(m["id"], "none")}
                            stored_messages.append(message_with_category)
                        else:
                            # Context message from same thread
                            message_with_context = {**m, "category": "thread_context"}
                            stored_messages.append(message_with_context)
            
            # Store in Convex
            result = await store_all_gmail_data(user_id, account, stored_messages, stored_threads, categories=category_mapping)
            logger.info(f"[GMAIL SERVICE] Stored {len(stored_messages)} messages and {len(stored_threads)} threads")
        else:
            result = None
        
        return stored_messages, stored_threads, result
    
    async def apply_category_labels(
        self, 
        service: Any,
        category_mapping: Dict[str, str]
    ) -> int:
        """
        Apply category-specific labels to Gmail messages.
        Returns count of labeled messages.
        """
        labeled_count = 0
        
        if not category_mapping:
            return labeled_count
        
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
                await add_labels_to_messages(service, message_ids, [category_label_id])
                labeled_count += len(message_ids)
                
                category_label_name = f"HeyContent-{category.title()}"
                logger.info(f"[GMAIL SERVICE] Added {category_label_name} label to {len(message_ids)} messages")
            except Exception as e:
                logger.error(f"[GMAIL SERVICE] Error applying {category} labels: {e}")
        
        return labeled_count
    
    async def mark_as_processed(
        self, 
        service: Any,
        message_ids: List[str]
    ) -> None:
        """Mark messages as processed with HeyContent label."""
        if message_ids:
            await mark_messages_as_processed(service, message_ids)
            logger.info(f"[GMAIL SERVICE] Marked {len(message_ids)} messages as processed")
    
    async def get_user_persona(self, user_id: str) -> Optional[str]:
        """Get user persona for personalized classification."""
        try:
            user_info = await get_user_info_and_persona(user_id)
            return user_info.get("persona") if user_info else None
        except Exception as e:
            logger.warning(f"[GMAIL SERVICE] Failed to get persona for {user_id}: {e}")
            return None
    
    async def cleanup_cache(self, user_id: str) -> None:
        """Clean up cache for user to free memory."""
        await clear_gmail_cache(user_id) 