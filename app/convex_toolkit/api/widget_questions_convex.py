"""
Widget Questions Convex API

Python wrapper for widget question mutations and queries.
Enables persistent question storage for proactive widget interactions.

CRITICAL: Uses convex_response_handler for standardized response handling.
"""
import logging
from typing import Optional, List

from .base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_id
from app.convex_toolkit.models.base import ConvexResponse

logger = logging.getLogger(__name__)


async def create_widget_question(
    widget_id: str,
    project_id: str,
    user_id: str,
    question: str,
    context: Optional[dict] = None,
    suggested_answers: Optional[List[str]] = None
) -> ConvexResponse[str]:
    """
    Create a new widget question in Convex.
    
    Args:
        widget_id: Widget requesting input
        project_id: Assignment ID
        user_id: User ID
        question: Question text
        context: Execution context
        suggested_answers: Suggested answer options
    
    Returns:
        ConvexResponse with question ID as data
    """
    try:
        raw_response = await call_convex_api(
            path="api/widgetQuestions/create",
            method="POST",
            args={
                "widgetId": widget_id,
                "projectId": project_id,
                "userId": user_id,
                "question": question,
                "context": context or {},
                "suggestedAnswers": suggested_answers
            }
        )
        
        # Unwrap the response properly
        wrapped = unwrap_convex_response(raw_response, context="create_widget_question")
        
        if not wrapped.success:
            return ConvexResponse.error_response(wrapped.error or "Failed to create question")
        
        # Extract question ID from response
        question_id = unwrap_convex_id(wrapped.data, context="create_widget_question.questionId")
        
        if not question_id:
            logger.warning(f"[WIDGET_QUESTIONS] No question ID in response: {wrapped.data}")
            return ConvexResponse.error_response("No question ID returned")
        
        return ConvexResponse.success_response(question_id)
        
    except Exception as e:
        logger.error(
            f"[WIDGET_QUESTIONS] Failed to create question: {e}",
            exc_info=True
        )
        return ConvexResponse.error_response(str(e))


async def answer_widget_question(
    question_id: str,
    answer: str
) -> ConvexResponse[bool]:
    """
    Answer a widget question.
    
    Args:
        question_id: Question ID
        answer: User's answer
    
    Returns:
        ConvexResponse with boolean success
    """
    try:
        raw_response = await call_convex_api(
            path="api/widgetQuestions/answer",
            method="POST",
            args={
                "questionId": question_id,
                "answer": answer
            }
        )
        
        # Unwrap the response properly
        wrapped = unwrap_convex_response(raw_response, context="answer_widget_question")
        
        if not wrapped.success:
            return ConvexResponse.error_response(wrapped.error or "Failed to answer question")
        
        return ConvexResponse.success_response(True)
        
    except Exception as e:
        logger.error(
            f"[WIDGET_QUESTIONS] Failed to answer question {question_id}: {e}",
            exc_info=True
        )
        return ConvexResponse.error_response(str(e))


async def get_pending_questions(
    project_id: str
) -> ConvexResponse[list]:
    """
    Get pending questions for an assignment.
    
    Args:
        project_id: Assignment ID
    
    Returns:
        ConvexResponse with list of questions
    """
    try:
        raw_response = await call_convex_api(
            path=f"api/widgetQuestions/pending/{project_id}",
            method="GET",
            args=None
        )
        
        # Unwrap the response properly
        wrapped = unwrap_convex_response(raw_response, context="get_pending_questions")
        
        if not wrapped.success:
            return ConvexResponse.error_response(wrapped.error or "Failed to get pending questions")
        
        # Extract questions array from response
        questions = wrapped.data.get("questions", []) if isinstance(wrapped.data, dict) else wrapped.data or []
        
        return ConvexResponse.success_response(questions)
        
    except Exception as e:
        logger.error(
            f"[WIDGET_QUESTIONS] Failed to get pending questions: {e}",
            exc_info=True
        )
        return ConvexResponse.error_response(str(e))


async def get_widget_questions(
    widget_id: str
) -> ConvexResponse[list]:
    """
    Get all questions for a specific widget.
    
    Args:
        widget_id: Widget ID
    
    Returns:
        ConvexResponse with list of questions
    """
    try:
        raw_response = await call_convex_api(
            path=f"api/widgetQuestions/widget/{widget_id}",
            method="GET",
            args=None
        )
        
        # Unwrap the response properly
        wrapped = unwrap_convex_response(raw_response, context="get_widget_questions")
        
        if not wrapped.success:
            return ConvexResponse.error_response(wrapped.error or "Failed to get widget questions")
        
        # Extract questions array from response
        questions = wrapped.data.get("questions", []) if isinstance(wrapped.data, dict) else wrapped.data or []
        
        return ConvexResponse.success_response(questions)
        
    except Exception as e:
        logger.error(
            f"[WIDGET_QUESTIONS] Failed to get widget questions: {e}",
            exc_info=True
        )
        return ConvexResponse.error_response(str(e))

