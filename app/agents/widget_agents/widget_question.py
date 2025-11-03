"""
Widget Question Mechanism

Enables widgets to proactively pause and ask users for clarification.
Implements graceful pause/resume pattern for async-first execution.
Uses Convex for persistent question storage.
"""

import asyncio
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class WidgetQuestion(BaseModel):
    """Question from widget to user."""
    question: str = Field(..., description="Question text")
    context: Dict[str, Any] = Field(default_factory=dict, description="Execution context")
    widget_id: str = Field(..., description="Widget asking question")
    project_id: str = Field(..., description="Project ID (assignment)")
    suggested_answers: Optional[list] = Field(None, description="Suggested answer options")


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
    Request user input from within widget execution.
    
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
    raise NeedsUserInputException(question, context, suggested_answers)


def store_widget_question(
    widget_id: str,
    project_id: str,
    question: str,
    context: Dict[str, Any],
    suggested_answers: Optional[list] = None
) -> str:
    """
    Store widget question in Convex (persistent storage).
    
    NEW: Also posts question to project-scoped conversation for transparent communication.
    
    Args:
        widget_id: Widget ID
        project_id: Project ID (assignment)
        question: Question text
        context: Execution context
        suggested_answers: Optional suggested answers
    
    Returns:
        Question ID
    """
    try:
        from app.convex_toolkit.api.widget_questions_convex import create_widget_question
        from app.convex_toolkit.api.chat_convex import (
            get_or_create_project_conversation,
            add_message_to_conversation
        )
        
        user_id = context.get("user_id", "unknown")
        
        # Get event loop and run coroutine
        loop = asyncio.get_event_loop()
        result = loop.run_until_complete(
            create_widget_question(
                widget_id=widget_id,
                project_id=project_id,
                user_id=user_id,
                question=question,
                context=context,
                suggested_answers=suggested_answers
            )
        )
        
        if result.success and result.data:
            question_id = str(result.data)
            logger.info(
                f"[WIDGET_QUESTION] Stored question {question_id} "
                f"for widget {widget_id} in Convex"
            )
            
            # NEW: Post question to project conversation using existing infrastructure
            try:
                # Get or create project-scoped conversation
                conversation_response = loop.run_until_complete(
                    get_or_create_project_conversation(
                        project_id=project_id,
                        user_id=user_id
                    )
                )
                
                if conversation_response.get("success"):
                    conversation_id = conversation_response.get("data")
                    
                    # Get family name from context or use fallback
                    family_name = context.get("family_name", context.get("widget_name", "Widget"))
                    context_info = " ".join(context.get("missing_info", [])) if "missing_info" in context else None
                    
                    # Build message following messageInputValidator format
                    family_question_message = {
                        "content": f"Hey! {family_name} here. {question}",
                        "role": "assistant",
                        "timestamp": int(__import__('time').time() * 1000),
                        "contentType": "family_question",
                        "familyMetadata": {
                            "familyId": widget_id,  # Convex ID
                            "familyName": family_name,
                            "questionId": question_id,  # Convex ID
                            "context": context_info
                        }
                    }
                    
                    # Use existing add_message_to_conversation (dual-writes to messages table + conversation array)
                    message_response = loop.run_until_complete(
                        add_message_to_conversation(
                            user_id=user_id,
                            conversation_id=conversation_id,
                            message=family_question_message
                        )
                    )
                    
                    if message_response.get("success"):
                        logger.info(
                            f"[WIDGET_QUESTION] Posted question to project conversation {conversation_id}"
                        )
                    else:
                        logger.warning(
                            f"[WIDGET_QUESTION] Failed to post to conversation: "
                            f"{message_response.get('error')}"
                        )
                else:
                    logger.warning(
                        f"[WIDGET_QUESTION] Failed to get project conversation: "
                        f"{conversation_response.get('error')}"
                    )
            except Exception as conv_error:
                logger.warning(
                    f"[WIDGET_QUESTION] Failed to post question to conversation: {conv_error}"
                )
                # Don't fail the entire operation if conversation posting fails
            
            
            # ✅ Increment Redis counter for pending questions (backend state tracking)
            try:
                from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
                
                pending_questions_key = f"assignment:pending_questions:{project_id}"
                loop.run_until_complete(
                    execute_with_retry(
                        lambda redis_client: redis_client.incr(pending_questions_key)
                    )
                )
                # Set expiry (24 hours)
                loop.run_until_complete(
                    execute_with_retry(
                        lambda redis_client: redis_client.expire(pending_questions_key, 86400)
                    )
                )
                logger.info(f"[WIDGET_QUESTION] Incremented Redis counter for project {project_id}")
            except Exception as redis_error:
                logger.warning(f"[WIDGET_QUESTION] Failed to update Redis counter: {redis_error}")
                # Don't fail the entire operation if Redis update fails
            
            return question_id
        else:
            logger.error(
                f"[WIDGET_QUESTION] Failed to store question in Convex: "
                f"{result.error}"
            )
            # Fallback to generated ID
            return f"question_{widget_id}_{int(asyncio.get_event_loop().time())}"
            
    except Exception as e:
        logger.error(
            f"[WIDGET_QUESTION] Error storing question in Convex: {e}",
            exc_info=True
        )
        # Fallback to generated ID
        return f"question_{widget_id}_{int(asyncio.get_event_loop().time())}"


def get_widget_question(project_id: str, widget_id: str) -> Optional[WidgetQuestion]:
    """
    Retrieve pending question for widget from Convex.
    
    Args:
        project_id: Project ID (assignment)
        widget_id: Widget ID
    
    Returns:
        WidgetQuestion if exists, None otherwise
    """
    try:
        from app.convex_toolkit.api.widget_questions_convex import get_widget_questions
        
        loop = asyncio.get_event_loop()
        result = loop.run_until_complete(
            get_widget_questions(widget_id=widget_id)
        )
        
        if result.success and result.data:
            questions = result.data
            # Filter for pending questions in this project
            for q in questions:
                if q.get("projectId") == project_id and q.get("status") == "pending":
                    return WidgetQuestion(
                        question=q["question"],
                        context=q.get("context", {}),
                        widget_id=q["widgetId"],
                        project_id=q["projectId"],
                        suggested_answers=q.get("suggestedAnswers")
                    )
        
        return None
        
    except Exception as e:
        logger.error(f"[WIDGET_QUESTION] Error retrieving question: {e}", exc_info=True)
        return None


def answer_widget_question(
    project_id: str,
    widget_id: str,
    answer: str
) -> bool:
    """
    Store answer to widget question in Convex and mark for resume.
    
    Args:
        project_id: Project ID (assignment)
        widget_id: Widget ID
        answer: User's answer
    
    Returns:
        True if question found and answered, False otherwise
    """
    try:
        from app.convex_toolkit.api.widget_questions_convex import (
            answer_widget_question as answer_convex,
            get_widget_questions
        )
        
        loop = asyncio.get_event_loop()
        
        # Get pending questions for this widget
        questions_result = loop.run_until_complete(
            get_widget_questions(widget_id=widget_id)
        )
        
        if not questions_result.success or not questions_result.data:
            logger.error(
                f"[WIDGET_QUESTION] No pending questions found for {widget_id}"
            )
            return False
        
        # Find pending question for this project
        question_id = None
        for q in questions_result.data:
            if q.get("projectId") == project_id and q.get("status") == "pending":
                question_id = q.get("_id")
                break
        
        if not question_id:
            logger.error(
                f"[WIDGET_QUESTION] No pending question found for widget {widget_id} "
                f"in project {project_id}"
            )
            return False
        
        # Answer the question
        answer_result = loop.run_until_complete(
            answer_convex(question_id, answer)
        )
        
        if answer_result.success:
            logger.info(
                f"[WIDGET_QUESTION] Answered question {question_id} "
                f"for widget {widget_id}"
            )
            return True
        else:
            logger.error(
                f"[WIDGET_QUESTION] Failed to answer question: "
                f"{answer_result.error}"
            )
            return False
            
    except Exception as e:
        logger.error(
            f"[WIDGET_QUESTION] Error answering question: {e}",
            exc_info=True
        )
        return False


def get_all_questions_for_project(project_id: str) -> list[WidgetQuestion]:
    """
    Get all pending questions for a project from Convex.
    
    Useful for assignment status display.
    
    Args:
        project_id: Project ID (assignment)
    
    Returns:
        List of pending WidgetQuestion objects
    """
    try:
        from app.convex_toolkit.api.widget_questions_convex import get_pending_questions
        
        loop = asyncio.get_event_loop()
        result = loop.run_until_complete(
            get_pending_questions(project_id=project_id)
        )
        
        if result.success and result.data:
            return [
                WidgetQuestion(
                    question=q["question"],
                    context=q.get("context", {}),
                    widget_id=q["widgetId"],
                    project_id=q["projectId"],
                    suggested_answers=q.get("suggestedAnswers")
                )
                for q in result.data
            ]
        
        return []
        
    except Exception as e:
        logger.error(
            f"[WIDGET_QUESTION] Error retrieving project questions: {e}",
            exc_info=True
        )
        return []

