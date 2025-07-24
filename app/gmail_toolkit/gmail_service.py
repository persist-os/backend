"""
Gmail Service - Core Gmail processing and orchestration.

This module provides the main Gmail service for processing emails, including:
- Email fetching with caching and quota optimization
- AI-powered message classification 
- Gmail labeling and organization
- Email sending capabilities
- User behavior learning

Follows the main.md architecture guidelines:
- Modular design with clear separation of concerns
- Proper error handling and logging
- Reusable components that avoid code duplication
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
    
    async def smart_refresh_workflow(
        self, 
        user_id: str, 
        max_threads: int = None
    ) -> Dict[str, Any]:
        """
        Complete Gmail processing workflow for partnership opportunity discovery.
        
        This is the main orchestration method that:
        1. Learns from user behavior and label changes
        2. Fetches only unprocessed emails (with caching and quota optimization)
        3. Classifies messages using AI + user persona
        4. Stores categorized emails in Convex
        5. Applies Gmail labels and marks messages as processed
        
        Args:
            user_id: The user's ID
            max_threads: Maximum number of threads to process (uses default if None)
            
        Returns:
            Dict with processing results and statistics
        """
        try:
            logger.info(f"[GMAIL SERVICE] Starting smart refresh workflow for {user_id}")
            
            # Step 1: Learn from user behavior first
            learning_result = await self.process_user_learning(user_id)
            learned_count = learning_result.get("feedback_count", 0)
            
            # Step 2: Get Gmail data with caching and quota optimization
            gmail_data = await self.get_gmail_data_with_fallback(user_id, max_threads, refresh_mode=True)
            
            unprocessed_messages = gmail_data["unprocessed_messages"]
            if not unprocessed_messages:
                return {
                    "status": "success",
                    "step": "complete",
                    "processed_count": 0,
                    "labeled_count": 0,
                    "stored_count": 0,
                    "learned_signals": learned_count,
                    "message": f"✨ All caught up! {f'Learned from {learned_count} of your label changes.' if learned_count > 0 else 'No new emails to process.'}"
                }
            
            # Step 3: Get persona and classify messages
            persona = await self.get_user_persona(user_id)
            category_mapping = await self.classify_messages_batch(unprocessed_messages, persona)
            
            # Step 4: Store categorized data in Convex
            stored_messages, stored_threads, convex_result = await self.store_processed_data(
                user_id, gmail_data["account"], gmail_data["threads"], category_mapping
            )
            
            # Step 5: Apply Gmail labels
            labeled_count = await self.apply_category_labels(gmail_data["service"], category_mapping)
            
            # Step 6: Mark all messages as processed
            all_processed_ids = [msg["id"] for msg in unprocessed_messages]
            await self.mark_as_processed(gmail_data["service"], all_processed_ids)
            
            # Step 7: Generate response with statistics
            category_counts = self._get_category_counts(category_mapping)
            message = self._generate_completion_message(learned_count, labeled_count, len(stored_messages))
            
            return {
                "status": "success",
                "step": "complete",
                "processed_count": len(all_processed_ids),
                "labeled_count": labeled_count,
                "stored_count": len(stored_messages),
                "learned_signals": learned_count,
                "category_breakdown": category_counts,
                "account_email": gmail_data["account"].get('email'),
                "message": message
            }
            
        except Exception as e:
            logger.exception(f"[GMAIL SERVICE] Smart refresh workflow failed for {user_id}")
            await self.cleanup_cache(user_id)
            raise e
    
    def _get_category_counts(self, category_mapping: Dict[str, str]) -> Dict[str, int]:
        """Get count breakdown by category for statistics."""
        category_counts = {}
        for category in category_mapping.values():
            category_counts[category] = category_counts.get(category, 0) + 1
        return category_counts
    
    def _generate_completion_message(self, learned_count: int, labeled_count: int, stored_count: int) -> str:
        """Generate user-friendly completion message."""
        message_parts = []
        if learned_count > 0:
            message_parts.append(f"✅ Learned from {learned_count} of your label changes")
        if labeled_count > 0:
            message_parts.append(f"🔍 Found {labeled_count} new opportunities")
        if stored_count > 0:
            message_parts.append(f"💾 Saved {stored_count} partnership emails")
        
        if not message_parts:
            message_parts.append("📧 Analyzed new emails")
        
        return " • ".join(message_parts)
    
    async def send_email(self, user_id: str, to: str, subject: str, body: str, thread_id: Optional[str] = None, is_html: bool = True) -> Dict[str, Any]:
        """
        Send an email using Gmail API via the modular email sender.
        
        Args:
            user_id: User ID
            to: Recipient email address
            subject: Email subject line
            body: Email body content
            thread_id: Thread ID to reply to (currently not supported by endpoint)
            is_html: Whether the body contains HTML content
            
        Returns:
            Dict with success status and email send result
        """
        try:
            logger.info(f"[GMAIL SERVICE] Sending email for user {user_id} to {to}")
            
            # Use the new modular email sender directly
            from .email_sender import send_gmail_message
            from app.models.gmail import EmailMessage
            
            # Create email message
            email_message = EmailMessage(
                to=to,
                subject=subject,
                body=body,
                is_html=is_html
            )
            
            # Send email using the modular sender
            result = await send_gmail_message(user_id, email_message)
            
            if result["success"]:
                data = result["data"]
                logger.info(f"[GMAIL SERVICE] Email sent successfully: message_id={data.get('id')}, thread_id={data.get('thread_id')}")
                
                return {
                    "status": "success",
                    "message": "Email sent successfully",
                    "data": {
                        "message_id": data.get("id"),
                        "thread_id": data.get("thread_id"),
                        "label_ids": data.get("label_ids", []),
                        "recipient": to,
                        "subject": subject
                    }
                }
            else:
                logger.error(f"[GMAIL SERVICE] Error sending email for user {user_id}: {result['error']}")
                return {
                    "status": "error",
                    "message": f"Failed to send email: {result['error']}",
                    "error": result['error']
                }
                    
        except Exception as e:
            logger.error(f"[GMAIL SERVICE] Exception sending email for user {user_id}: {e}")
            return {
                "status": "error", 
                "message": f"Failed to send email: {str(e)}",
                "error": str(e)
            } 