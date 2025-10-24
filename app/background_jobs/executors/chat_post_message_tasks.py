"""
Chat Post-Message Tasks Executor

Handles all post-message background operations for chat:
- Context usage tracking
- MAB feedback job enqueueing
- Suggestion generation
- Memory updates
"""

import logging
import time
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
from app.services.context_usage_tracker import context_usage_tracker

logger = logging.getLogger(__name__)


@register_executor(JobType.CHAT_POST_MESSAGE_TASKS)
async def execute_chat_post_message_tasks(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute chat post-message background tasks.

    Operations:
    1. Context usage tracking
    2. MAB feedback job enqueueing
    3. Suggestion generation
    4. Memory updates

    Args:
        user_id: User identifier
        payload: {
            user_id: str,
            session_id: str,
            is_first_message: bool,
            user_message: str,
            ai_response: str,
            user_info: Optional[str],
            enrichment_result: Optional[Dict[str, Any]],
            enrichment_metadata: Optional[Dict[str, Any]],
            memory_key: str
        }

    Returns:
        Dict with execution results
    """
    operation_start = time.time()

    try:
        logger.debug(f"[EXECUTOR:CHAT_POST] Starting post-response ops - user: {user_id}")

        session_id = payload.get("session_id")
        is_first_message = payload.get("is_first_message", False)
        user_message = payload.get("user_message", "")
        ai_response = payload.get("ai_response", "")
        user_info = payload.get("user_info")
        enrichment_result = payload.get("enrichment_result")
        enrichment_metadata = payload.get("enrichment_metadata")
        memory_key = payload.get("memory_key", "")

        # 1. Track context usage (for debugging and analytics)
        if enrichment_result and session_id:
            try:
                await context_usage_tracker.track_context_usage(
                    user_id=user_id,
                    output_type="chat",
                    output_id=session_id,
                    enrichment_result=enrichment_result,
                    engagement_score=None
                )
                logger.debug(f"[EXECUTOR:CHAT_POST] Context usage tracked - session: {session_id}")
            except Exception as tracking_error:
                logger.error(
                    f"[EXECUTOR:CHAT_POST] Context tracking failed (non-fatal): {str(tracking_error)}",
                    exc_info=True
                )

        # 2. ENQUEUE FEEDBACK JOB for MAB learning (runs 5 min after response sent)
        if enrichment_metadata and enrichment_metadata.get("decision_id"):
            try:
                from app.background_jobs.job_triggers import trigger_context_enrichment_feedback

                # Enqueue feedback job (5 minute delay)
                feedback_job_id = await trigger_context_enrichment_feedback(
                    user_id=user_id,
                    decision_id=enrichment_metadata["decision_id"],
                    conversation_id=session_id,
                    message_index=0,  # TODO: Get actual message index from conversation
                    agent_type="chat",
                    delay_seconds=300
                )

                if feedback_job_id:
                    logger.debug(
                        f"[EXECUTOR:CHAT_POST:MAB] Enqueued feedback job {feedback_job_id} | "
                        f"decision: {enrichment_metadata['decision_id']}"
                    )
                else:
                    logger.warning(
                        f"[EXECUTOR:CHAT_POST:MAB] Failed to enqueue feedback job | "
                        f"decision: {enrichment_metadata['decision_id']}"
                    )
            except Exception as e:
                logger.error(
                    f"[EXECUTOR:CHAT_POST:MAB] Exception enqueueing feedback job: {str(e)}",
                    exc_info=True
                )

        # 3. Generate conversation suggestions
        suggestions = None
        try:
            memory_manager = MemoryManager()
            suggestion_manager = SuggestionManager(memory_manager)
            suggestions = await generate_suggestions(memory_key, user_id, session_id, suggestion_manager)
            if suggestions:
                logger.debug(
                    f"[EXECUTOR:CHAT_POST] Generated {len(suggestions)} suggestions | "
                    f"elapsed: {time.time() - operation_start:.2f}s"
                )
        except Exception as e:
            logger.error(f"[EXECUTOR:CHAT_POST] Failed to generate suggestions: {str(e)}", exc_info=True)

        total_time = time.time() - operation_start
        logger.info(
            f"[EXECUTOR:CHAT_POST] ✅ Post-response ops complete | "
            f"user: {user_id} | session: {session_id} | elapsed: {total_time:.2f}s"
        )

        return {
            "success": True,
            "suggestions_generated": len(suggestions) if suggestions else 0,
            "feedback_job_enqueued": enrichment_metadata and enrichment_metadata.get("decision_id") is not None,
            "context_tracked": enrichment_result is not None
        }

    except Exception as e:
        logger.error(
            f"[EXECUTOR:CHAT_POST] ❌ Post-response ops failed - user: {user_id} | "
            f"Error: {str(e)}",
            exc_info=True
        )
        return {
            "success": False,
            "error": str(e)
        }


async def generate_suggestions(
    memory_key: str,
    user_id: str,
    session_id: Optional[str],
    suggestion_manager: SuggestionManager
) -> Optional[list]:
    """
    Generate conversation suggestions as answer-style suggestions.

    Args:
        memory_key: Memory key for conversation
        user_id: User identifier
        session_id: Optional session identifier
        suggestion_manager: Suggestion manager instance

    Returns:
        List of suggestions or None
    """
    try:
        suggestions = await suggestion_manager.get_conversation_suggestions_answers(
            memory_key, user_id, session_id, n=3
        )
        return suggestions if suggestions else None
    except Exception as e:
        logger.error(f"[EXECUTOR:CHAT_POST] Error generating suggestions: {str(e)}")
        return None
