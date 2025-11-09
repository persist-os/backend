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


# Singleton instance
_unified_feedback_service: Optional[UnifiedFeedbackService] = None


def get_unified_feedback_service() -> UnifiedFeedbackService:
    """Get singleton unified feedback service instance."""
    global _unified_feedback_service
    if _unified_feedback_service is None:
        _unified_feedback_service = UnifiedFeedbackService()
    return _unified_feedback_service

