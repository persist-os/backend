"""
Widget Question Mechanism

Enables widgets to proactively pause and ask users for clarification.
Implements graceful pause/resume pattern for async-first execution.
Questions are posted as normal chat messages - no special storage needed.
"""

import asyncio
import logging
import time
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class NeedsUserInputException(Exception):
    """
    Exception raised by widgets when they need user input.
    
    This is NOT an error - it's a graceful pause mechanism.
    The background job executor catches this and marks widget as "waiting_for_input".
    """
    
    def __init__(
        self,
        question: str,
        context: Optional[Dict[str, Any]] = None,
        suggested_answers: Optional[list] = None
    ):
        """
        Initialize user input request.
        
        Args:
            question: Question to ask user
            context: Additional context about what's needed
            suggested_answers: Optional list of suggested answers
        """
        self.question = question
        self.context = context or {}
        self.suggested_answers = suggested_answers
        super().__init__(f"Widget needs user input: {question}")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict for storage/transmission."""
        return {
            "question": self.question,
            "context": self.context,
            "suggested_answers": self.suggested_answers
        }


def request_user_input(
    question: str,
    context: Optional[Dict[str, Any]] = None,
    suggested_answers: Optional[list] = None
) -> None:
    """
    Request user input by posting question as normal chat message.
    No special storage - just a chat message.
    
    Raises NeedsUserInputException which is caught by background job executor.
    Widget execution pauses gracefully, user is notified, and widget resumes
    when answer is provided.
    
    Args:
        question: Question to ask user
        context: Additional context (e.g., what data is missing)
        suggested_answers: Optional list of suggested answers
    
    Example:
        ```python
        # In widget execution:
        if not enough_context:
            request_user_input(
                question="What's the target completion date for this project?",
                context={"field": "completion_date", "reason": "needed for timeline planning"},
                suggested_answers=["1 month", "3 months", "6 months", "Custom"]
            )
        ```
    
    Raises:
        NeedsUserInputException: Always raises to pause execution
    """
    logger.info(f"[WIDGET_QUESTION] Requesting user input: {question}")
    
    # Extract context
    widget_id = context.get("widget_id") if context else None
    widget_id = widget_id or (context.get("family_id") if context else None)
    project_id = context.get("project_id") if context else None
    user_id = context.get("user_id") if context else None
    family_name = context.get("family_name", "Widget") if context else "Widget"
    conversation_id = context.get("conversation_id") if context else None  # REQUIRED from context
    
    # Post question as normal chat message if we have required context
    if widget_id and project_id and user_id and conversation_id:
        try:
            from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
            
            factory = get_conversational_factory()
            question_message = {
                "content": f"💭 **{family_name}** {question}",
                "role": "assistant",
                "timestamp": int(time.time() * 1000),
                # NO special contentType - just normal message
            }
            
            loop = asyncio.get_event_loop()
            post_result = loop.run_until_complete(
                factory._post_to_conversation(project_id, user_id, question_message, conversation_id)
            )
            
            if post_result.success:
                logger.info(f"[WIDGET_QUESTION] Posted question to conversation")
            else:
                logger.warning(f"[WIDGET_QUESTION] Failed to post: {post_result.error}")
        except Exception as e:
            logger.warning(
                f"[WIDGET_QUESTION] Failed to post question to conversation: {e}",
                exc_info=True
            )
            # Don't fail the entire operation if conversation posting fails
    else:
        logger.warning(
            f"[WIDGET_QUESTION] Missing context (widget_id, project_id, or user_id): {context}"
        )
    
    # Always raise exception to pause execution
    raise NeedsUserInputException(question, context, suggested_answers)

