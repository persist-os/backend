"""
Gmail processing orchestration utilities.

Provides high-level workflows that orchestrate Gmail service operations,
caching, classification, and storage for different processing scenarios.
"""

import logging
from typing import Dict, Any, List, Tuple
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
            
            # Step 2: Get Gmail data with caching and quota optimization
            gmail_data = await self.service.get_gmail_data_with_fallback(user_id, max_threads, refresh_mode=True)
            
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
    
