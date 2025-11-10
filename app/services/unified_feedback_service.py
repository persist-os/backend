"""
Unified Feedback Service - Extract feedback signals from user interactions.

Extracts feedback signals from existing LLM calls without requiring new LLM calls.
Uses simple pattern matching to extract sentiment from user input.

Follows singleton pattern (like adaptive_model_selector).
"""

import re
import logging
from typing import Optional, Dict, Any, List

from app.models.feedback_models import FeedbackSignals
from app.services.model_reward_calculator import normalize_rating
from app.services.adaptive_model_selector import adaptive_model_selector
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


class UnifiedFeedbackService:
    """Unified feedback extraction and processing service.
    
    Extracts feedback signals from user interactions and feeds them to
    MAB rewards, prompt learning, and cognitive fields.
    """
    
    # Negative feedback keywords (case-insensitive)
    NEGATIVE_KEYWORDS = [
        "no", "don't", "dont", "stop", "wrong", "incorrect", "bad", "terrible",
        "awful", "horrible", "hate", "dislike", "not good", "doesn't work",
        "broken", "error", "fail", "failed", "useless", "waste"
    ]
    
    # Positive feedback keywords (case-insensitive)
    POSITIVE_KEYWORDS = [
        "yes", "good", "great", "perfect", "excellent", "amazing", "love",
        "like", "awesome", "fantastic", "wonderful", "brilliant", "correct",
        "right", "works", "helpful", "useful", "thanks", "thank you"
    ]
    
    # Todo: Remove this, handled in a2a notes now
    def _extract_sentiment(self, user_input: str) -> str:
        """
        Extract sentiment from user input using pattern matching.
        
        NO NEW LLM CALLS - uses simple keyword matching.
        
        Args:
            user_input: User's message text
        
        Returns:
            "positive", "negative", or "neutral"
        """
        if not user_input or not isinstance(user_input, str):
            return "neutral"
        
        user_input_lower = user_input.lower()
        
        # Count negative and positive keywords
        negative_count = sum(1 for keyword in self.NEGATIVE_KEYWORDS if keyword in user_input_lower)
        positive_count = sum(1 for keyword in self.POSITIVE_KEYWORDS if keyword in user_input_lower)
        
        # Determine sentiment
        if negative_count > positive_count:
            return "negative"
        elif positive_count > negative_count:
            return "positive"
        else:
            return "neutral"
    
    def _calculate_implicit_reward(
        self,
        sentiment: str,
        explicit_rating: Optional[int] = None,
        user_actions: Optional[List[str]] = None
    ) -> float:
        """
        Calculate implicit reward from sentiment and actions.
        
        Args:
            sentiment: Sentiment string ("positive", "negative", "neutral")
            explicit_rating: Optional explicit rating (1-5)
            user_actions: Optional list of user actions (e.g., ["edit", "delete"])
        
        Returns:
            Implicit reward (0.0-1.0)
        """
        # If explicit rating provided, use it (normalized)
        if explicit_rating is not None:
            return normalize_rating(explicit_rating)
        
        # Map sentiment to reward
        sentiment_rewards = {
            "positive": 0.8,
            "neutral": 0.5,
            "negative": 0.2
        }
        base_reward = sentiment_rewards.get(sentiment, 0.5)
        
        # Adjust based on user actions
        if user_actions:
            if "delete" in user_actions or "remove" in user_actions:
                base_reward = 0.1  # Very negative
            elif "edit" in user_actions:
                base_reward = max(0.2, base_reward - 0.2)  # Somewhat negative
            elif "re-run" in user_actions or "regenerate" in user_actions:
                base_reward = min(0.9, base_reward + 0.1)  # Somewhat positive
        
        return base_reward
    
    async def extract_feedback_signals(
        self,
        user_input: str,
        llm_response: Optional[str] = None,
        explicit_rating: Optional[int] = None,
        user_actions: Optional[List[str]] = None
    ) -> FeedbackSignals:
        """
        Extract feedback signals from user interaction context.
        
        NO NEW LLM CALLS - uses pattern matching and action analysis.
        
        Args:
            user_input: User's message text
            llm_response: Optional LLM response (for future enhancement)
            explicit_rating: Optional explicit star rating (1-5)
            user_actions: Optional list of user actions
        
        Returns:
            FeedbackSignals object with extracted signals
        """
        # Extract sentiment from user input
        sentiment = self._extract_sentiment(user_input)
        
        # Calculate implicit reward
        implicit_reward = self._calculate_implicit_reward(
            sentiment=sentiment,
            explicit_rating=explicit_rating,
            user_actions=user_actions
        )
        
        # Build learning signals
        learning_signals = {
            "sentiment": sentiment,
            "user_input_length": len(user_input) if user_input else 0,
            "has_explicit_rating": explicit_rating is not None,
            "user_actions": user_actions or []
        }
        
        logger.debug(
            f"[UnifiedFeedback] Extracted signals - sentiment={sentiment}, "
            f"implicit_reward={implicit_reward:.3f}, explicit_rating={explicit_rating}"
        )
        
        return FeedbackSignals(
            sentiment=sentiment,
            explicit_rating=explicit_rating,
            implicit_reward=implicit_reward,
            learning_signals=learning_signals
        )
    
    async def update_mab_reward(
        self,
        decision_id: str,
        feedback_signals: FeedbackSignals,
        user_id: str,
        agent_type: str = "chat"
    ) -> bool:
        """
        Update MAB reward using extracted feedback signals.
        
        Args:
            decision_id: MAB decision ID
            feedback_signals: Extracted feedback signals
            user_id: User ID
            agent_type: Agent type (default: "chat")
        
        Returns:
            True if update successful, False otherwise
        """
        try:
            # Use implicit_reward as the reward signal
            reward = feedback_signals.implicit_reward
            
            # Update MAB via adaptive_model_selector
            success = await adaptive_model_selector.update_reward(
                decision_id=decision_id,
                signals={"explicit_rating": reward},  # Pass as explicit_rating for compatibility
                user_id=user_id,
                agent_type=agent_type,
                metadata={
                    "sentiment": feedback_signals.sentiment,
                    "explicit_rating": feedback_signals.explicit_rating,
                    "implicit_reward": reward,
                    "source": "unified_feedback_service"
                }
            )
            
            if success:
                logger.info(
                    f"[UnifiedFeedback] ✅ MAB reward updated - decision={decision_id}, "
                    f"reward={reward:.3f}, sentiment={feedback_signals.sentiment}"
                )
            else:
                logger.warning(
                    f"[UnifiedFeedback] ⚠️ MAB reward update failed - decision={decision_id}"
                )
            
            return success
            
        except Exception as e:
            logger.error(
                f"[UnifiedFeedback] Error updating MAB reward - decision={decision_id}: {e}",
                exc_info=True
            )
            return False
    
    async def store_general_feedback(
        self,
        entity_type: str,
        entity_id: str,
        feedback_signals: FeedbackSignals,
        user_id: str,
        project_id: Optional[str] = None,
        widget_id: Optional[str] = None,
        content_snapshot: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Store general feedback for any entity (chat, artifact, widget) in the feedback table.
        
        This is separate from prompt_feedback - this is for general feedback tracking.
        
        Args:
            entity_type: Entity type ("chat_message", "widget_output", "artifact")
            entity_id: Entity ID
            feedback_signals: Extracted feedback signals
            user_id: User ID
            project_id: Optional project ID
            widget_id: Optional widget ID
            content_snapshot: Optional content snapshot for context
        
        Returns:
            True if storage successful, False otherwise
        """
        try:
            # Build feedback args for createContentFeedback
            feedback_args = {
                "entityType": entity_type,
                "entityId": entity_id,
                "userId": user_id,
                "contentSnapshot": content_snapshot or {},
            }
            
            # Add explicit rating if available
            if feedback_signals.explicit_rating:
                feedback_args["rating"] = feedback_signals.explicit_rating
            
            # Add optional fields
            if project_id:
                feedback_args["projectId"] = project_id
            if widget_id:
                feedback_args["widgetId"] = widget_id
            
            # Store in general feedback table via createContentFeedback
            response = await call_convex_api(
                path="api/feedback/content",
                method="POST",
                args=feedback_args
            )
            
            result = unwrap_convex_response(response, context="createContentFeedback")
            
            if result.success:
                logger.info(
                    f"[UnifiedFeedback] ✅ Stored general feedback - "
                    f"entity_type={entity_type}, entity_id={entity_id}, sentiment={feedback_signals.sentiment}"
                )
                return True
            else:
                logger.warning(
                    f"[UnifiedFeedback] ⚠️ Failed to store general feedback - "
                    f"entity_type={entity_type}, entity_id={entity_id}, error={result.error}"
                )
                return False
                
        except Exception as e:
            logger.error(
                f"[UnifiedFeedback] Error storing general feedback - "
                f"entity_type={entity_type}, entity_id={entity_id}: {e}",
                exc_info=True
            )
            return False
    
    async def store_prompt_feedback(
        self,
        widget_id: str,
        operation: str,
        feedback_signals: FeedbackSignals,
        user_id: str
    ) -> bool:
        """
        Store feedback signals linked to widget_id + operation for prompt learning.
        
        Args:
            widget_id: Widget ID
            operation: Operation type (e.g., "information_check", "artifact_generation")
            feedback_signals: Extracted feedback signals
            user_id: User ID
        
        Returns:
            True if storage successful, False otherwise
        """
        try:
            # Store feedback signals in Convex via mutation
            # Exclude None values to avoid validation errors (explicitRating can be None)
            feedback_signals_dict = feedback_signals.model_dump(by_alias=True, exclude_none=True)
            
            response = await call_convex_api(
                path="api/feedback/storePromptFeedback",
                method="POST",
                args={
                    "widgetId": widget_id,
                    "operation": operation,
                    "feedbackSignals": feedback_signals_dict,
                    "userId": user_id
                }
            )
            
            result = unwrap_convex_response(response, context="storePromptFeedback")
            
            if result.success:
                logger.info(
                    f"[UnifiedFeedback] ✅ Stored prompt feedback - "
                    f"widget={widget_id}, operation={operation}, sentiment={feedback_signals.sentiment}"
                )
                return True
            else:
                logger.warning(
                    f"[UnifiedFeedback] ⚠️ Failed to store prompt feedback - "
                    f"widget={widget_id}, operation={operation}, error={result.error}"
                )
                return False
                
        except Exception as e:
            logger.error(
                f"[UnifiedFeedback] Error storing prompt feedback - "
                f"widget={widget_id}, operation={operation}: {e}",
                exc_info=True
            )
            return False
    
    async def get_prompt_feedback(
        self,
        widget_id: str,
        operation: str
    ) -> Optional[Dict[str, Any]]:
        """
        Query feedback signals for widget_id + operation combination.
        
        Args:
            widget_id: Widget ID
            operation: Operation type
        
        Returns:
            Dict with aggregated feedback signals (positive_patterns, negative_patterns, user_preferences)
            or None if no feedback found
        """
        try:
            # Query feedback signals from Convex
            response = await call_convex_api(
                path="api/feedback/getPromptFeedback",
                method="POST",
                args={
                    "widgetId": widget_id,
                    "operation": operation
                }
            )
            
            result = unwrap_convex_response(response, context="getPromptFeedback")
            
            if result.success and result.data:
                logger.info(
                    f"[UnifiedFeedback] ✅ Retrieved prompt feedback - "
                    f"widget={widget_id}, operation={operation}, signals_count={len(result.data) if isinstance(result.data, list) else 1}"
                )
                return result.data
            else:
                logger.debug(
                    f"[UnifiedFeedback] No prompt feedback found - "
                    f"widget={widget_id}, operation={operation}"
                )
                return None
                
        except Exception as e:
            logger.error(
                f"[UnifiedFeedback] Error querying prompt feedback - "
                f"widget={widget_id}, operation={operation}: {e}",
                exc_info=True
            )
            return None
    
    async def update_cognitive_field_preferences(
        self,
        user_id: str,
        conversation_id: Optional[str],
        feedback_signals: FeedbackSignals
    ) -> bool:
        """
        Update cognitive field userPreferences from feedback signals.
        
        Non-blocking - updates happen asynchronously per LAW IV (Atomicity).
        
        Args:
            user_id: User ID
            conversation_id: Optional conversation ID to identify cognitive field
            feedback_signals: Extracted feedback signals
        
        Returns:
            True if update successful, False otherwise
        """
        try:
            from app.user_persona_toolkit.cognitive_field_service import CognitiveFieldService
            
            # Convert FeedbackSignals to dict for cognitive field service
            feedback_dict = feedback_signals.model_dump(by_alias=True)
            
            # Ingest feedback into cognitive field (non-blocking)
            success = await CognitiveFieldService.ingest_feedback_to_field(
                user_id=user_id,
                conversation_id=conversation_id,
                feedback_signals=feedback_dict
            )
            
            if success:
                logger.info(
                    f"[UnifiedFeedback] ✅ Updated cognitive field preferences - "
                    f"conversation={conversation_id}, sentiment={feedback_signals.sentiment}"
                )
            else:
                logger.debug(
                    f"[UnifiedFeedback] Cognitive field update skipped - "
                    f"conversation={conversation_id} (no field found or no conversation_id)"
                )
            
            return success
            
        except Exception as e:
            logger.error(
                f"[UnifiedFeedback] Error updating cognitive field preferences - "
                f"conversation={conversation_id}: {e}",
                exc_info=True
            )
            return False


# Singleton instance
_unified_feedback_service: Optional[UnifiedFeedbackService] = None


def get_unified_feedback_service() -> UnifiedFeedbackService:
    """Get singleton unified feedback service instance."""
    global _unified_feedback_service
    if _unified_feedback_service is None:
        _unified_feedback_service = UnifiedFeedbackService()
    return _unified_feedback_service

