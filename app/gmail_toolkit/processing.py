"""
Gmail processing orchestration utilities.

Provides high-level workflows that orchestrate Gmail service operations,
caching, classification, and storage for different processing scenarios.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from .gmail_service import GmailService

logger = logging.getLogger(__name__)


class GmailProcessor:
    """High-level Gmail processing orchestrator."""
    
    def __init__(self):
        self.service = GmailService()
    
    async def smart_refresh_workflow(
        self, 
        user_id: str, 
        max_threads: int = None
    ) -> Dict[str, Any]:
        """
        Optimized single-workflow Gmail processing:
        1. Learn from user behavior
        2. Fetch only unprocessed emails (with caching)
        3. Classify using AI + persona
        4. Store categorized emails
        5. Apply labels and mark as processed
        """
        try:
            logger.info(f"[GMAIL PROCESSOR] Starting smart refresh for {user_id}")
            
            # Step 1: Learn from user behavior first
            learning_result = await self.service.process_user_learning(user_id)
            learned_count = learning_result.get("feedback_count", 0)
            
            # Step 2: Get Gmail data with caching
            gmail_data = await self.service.get_gmail_data_with_fallback(user_id, max_threads)
            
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
            
            # Step 3: Get persona and classify
            persona = await self.service.get_user_persona(user_id)
            category_mapping = await self.service.classify_messages_batch(unprocessed_messages, persona)
            
            # Step 4: Store categorized data
            stored_messages, stored_threads, convex_result = await self.service.store_processed_data(
                user_id, gmail_data["account"], gmail_data["threads"], category_mapping
            )
            
            # Step 5: Apply labels
            labeled_count = await self.service.apply_category_labels(gmail_data["service"], category_mapping)
            
            # Step 6: Mark all as processed
            all_processed_ids = [msg["id"] for msg in unprocessed_messages]
            await self.service.mark_as_processed(gmail_data["service"], all_processed_ids)
            
            # Step 7: Generate response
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
            logger.exception(f"[GMAIL PROCESSOR] Smart refresh failed for {user_id}")
            await self.service.cleanup_cache(user_id)
            raise e
    
    async def sequential_fetch_workflow(self, user_id: str) -> Dict[str, Any]:
        """Step 1: Fetch and cache Gmail data for sequential processing."""
        try:
            gmail_data = await self.service.get_gmail_data_with_fallback(user_id)
            
            return {
                "status": "success",
                "step": "fetch_complete",
                "thread_count": len(gmail_data["threads"]),
                "message_count": len(gmail_data["all_messages"]),
                "unprocessed_count": len(gmail_data["unprocessed_messages"]),
                "account_email": gmail_data["account"].get('email'),
                "message": f"🔍 Discovered {len(gmail_data['threads'])} email threads with {len(gmail_data['all_messages'])} messages. Filtered out spam and system emails, keeping {len(gmail_data['unprocessed_messages'])} quality messages for analysis!"
            }
        except Exception as e:
            logger.exception(f"[GMAIL PROCESSOR] Fetch workflow failed for {user_id}")
            await self.service.cleanup_cache(user_id)
            raise e
    
    async def sequential_analyze_workflow(self, user_id: str) -> Dict[str, Any]:
        """Step 2: Analyze cached Gmail data with AI classification."""
        try:
            # Get cached data
            from ..rate_limiter.gmail_cache import get_cached_gmail_data
            cached_data = await get_cached_gmail_data(user_id)
            
            if not cached_data:
                raise ValueError("No cached Gmail data found. Please run fetch-emails first.")
            
            unprocessed_messages = cached_data["unprocessed_messages"]
            
            # Get persona and classify
            persona = await self.service.get_user_persona(user_id)
            category_mapping = await self.service.classify_messages_batch(unprocessed_messages, persona)
            
            # Count results
            relevant_message_ids = [msg_id for msg_id, category in category_mapping.items() if category != "none"]
            category_counts = self._get_category_counts(category_mapping)
            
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
            logger.exception(f"[GMAIL PROCESSOR] Analyze workflow failed for {user_id}")
            raise e
    
    async def sequential_store_workflow(self, user_id: str) -> Dict[str, Any]:
        """Step 3: Store analyzed data in Convex."""
        try:
            # Get cached data
            from ..rate_limiter.gmail_cache import get_cached_gmail_data
            cached_data = await get_cached_gmail_data(user_id)
            
            if not cached_data:
                raise ValueError("No cached Gmail data found. Please run fetch-emails first.")
            
            # Re-classify to get category mapping
            persona = await self.service.get_user_persona(user_id)
            category_mapping = await self.service.classify_messages_batch(
                cached_data["unprocessed_messages"], persona
            )
            
            # Store data
            stored_messages, stored_threads, convex_result = await self.service.store_processed_data(
                user_id, cached_data["account"], cached_data["threads"], category_mapping
            )
            
            return {
                "status": "success",
                "step": "store_complete",
                "stored_messages": len(stored_messages),
                "stored_threads": len(stored_threads),
                "convex_result": convex_result,
                "message": f"💾 Safely stored {len(stored_messages)} partnership opportunities for you to explore!"
            }
        except Exception as e:
            logger.exception(f"[GMAIL PROCESSOR] Store workflow failed for {user_id}")
            raise e
    
    async def sequential_finalize_workflow(self, user_id: str) -> Dict[str, Any]:
        """Step 4: Finalize processing with labels and cleanup."""
        try:
            # Get cached data
            from ..rate_limiter.gmail_cache import get_cached_gmail_data
            cached_data = await get_cached_gmail_data(user_id)
            
            if not cached_data:
                raise ValueError("No cached Gmail data found. Please run fetch-emails first.")
            
            # Re-classify to get category mapping
            persona = await self.service.get_user_persona(user_id)
            category_mapping = await self.service.classify_messages_batch(
                cached_data["unprocessed_messages"], persona
            )
            
            # Apply labels
            labeled_count = await self.service.apply_category_labels(cached_data["service"], category_mapping)
            
            # Mark as processed
            all_processed_ids = [msg["id"] for msg in cached_data["unprocessed_messages"]]
            await self.service.mark_as_processed(cached_data["service"], all_processed_ids)
            
            # Clean up cache
            await self.service.cleanup_cache(user_id)
            
            category_counts = self._get_category_counts(category_mapping)
            
            return {
                "status": "success",
                "step": "finalize_complete",
                "processed_count": len(all_processed_ids),
                "labeled_count": labeled_count,
                "category_breakdown": category_counts,
                "message": f"🎉 Partnership Hub setup complete! {labeled_count} amazing opportunities are ready for you to explore!"
            }
        except Exception as e:
            logger.exception(f"[GMAIL PROCESSOR] Finalize workflow failed for {user_id}")
            await self.service.cleanup_cache(user_id)
            raise e
    
    async def reprocess_workflow(
        self, 
        user_id: str, 
        max_threads: int = None,
        force_reprocess: bool = False,
        category_filter: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Reprocess workflow with learning and optional filtering."""
        try:
            logger.info(f"[GMAIL PROCESSOR] Starting reprocess for {user_id} (force={force_reprocess})")
            
            # Step 1: Learn from user behavior (if not force reprocessing)
            learning_result = {}
            if not force_reprocess:
                learning_result = await self.service.process_user_learning(user_id)
            
            # Step 2: Get Gmail data
            gmail_data = await self.service.get_gmail_data_with_fallback(user_id, max_threads)
            
            # Step 3: Determine messages to process
            if force_reprocess:
                messages_to_process = gmail_data["all_messages"]
                logger.info(f"[GMAIL PROCESSOR] Force reprocessing {len(messages_to_process)} messages")
            else:
                messages_to_process = gmail_data["unprocessed_messages"]
                logger.info(f"[GMAIL PROCESSOR] Smart reprocessing {len(messages_to_process)} unprocessed messages")
            
            if not messages_to_process:
                learned_count = learning_result.get("feedback_count", 0)
                return {
                    "status": "success",
                    "step": "reprocess_complete",
                    "processed_count": 0,
                    "learned_signals": learned_count,
                    "message": f"✨ All caught up! {f'Learned from {learned_count} of your label changes.' if learned_count > 0 else 'No new emails to process.'}"
                }
            
            # Step 4: Classify
            persona = await self.service.get_user_persona(user_id)
            category_mapping = await self.service.classify_messages_batch(messages_to_process, persona)
            
            # Apply category filter if specified
            if category_filter:
                original_mapping = category_mapping.copy()
                category_mapping = {
                    msg_id: category for msg_id, category in category_mapping.items()
                    if category in category_filter
                }
                logger.info(f"[GMAIL PROCESSOR] Filtered by categories {category_filter}: {len(original_mapping)} -> {len(category_mapping)} messages")
            
            # Step 5: Store and label
            stored_messages, stored_threads, _ = await self.service.store_processed_data(
                user_id, gmail_data["account"], gmail_data["threads"], category_mapping
            )
            
            labeled_count = await self.service.apply_category_labels(gmail_data["service"], category_mapping)
            
            # Step 6: Mark as processed (if not force reprocessing)
            if not force_reprocess:
                processed_ids = [msg["id"] for msg in messages_to_process]
                await self.service.mark_as_processed(gmail_data["service"], processed_ids)
            
            # Generate response
            learned_count = learning_result.get("feedback_count", 0)
            category_counts = self._get_category_counts(category_mapping)
            message = self._generate_reprocess_message(learned_count, labeled_count)
            
            return {
                "status": "success",
                "step": "reprocess_complete",
                "processed_count": len(messages_to_process),
                "labeled_count": labeled_count,
                "learned_signals": learned_count,
                "stored_messages": len(stored_messages),
                "stored_threads": len(stored_threads),
                "category_breakdown": category_counts,
                "force_reprocess": force_reprocess,
                "message": message
            }
            
        except Exception as e:
            logger.exception(f"[GMAIL PROCESSOR] Reprocess failed for {user_id}")
            await self.service.cleanup_cache(user_id)
            raise e
    
    def _get_category_counts(self, category_mapping: Dict[str, str]) -> Dict[str, int]:
        """Get count breakdown by category."""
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
    
    def _generate_reprocess_message(self, learned_count: int, labeled_count: int) -> str:
        """Generate user-friendly reprocess message."""
        message_parts = []
        if learned_count > 0:
            message_parts.append(f"✅ Learned from {learned_count} of your label changes")
        if labeled_count > 0:
            message_parts.append(f"🔍 Found {labeled_count} new opportunities")
        else:
            message_parts.append("📧 Searched for new opportunities")
        
        return " • ".join(message_parts) if message_parts else "✨ All up to date!" 