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
from typing import Dict, Any, Optional

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
from app.services.context_usage_tracker import context_usage_tracker
from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)


@register_executor(JobType.CHAT_POST_MESSAGE_TASKS)
async def execute_chat_post_message_tasks(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute chat post-message background tasks.

    Operations:
    1. Context usage tracking
    2. Add chat content to crystal dam
    3. MAB feedback job enqueueing
    4. Suggestion generation
    5. Memory updates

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
            memory_key: str,
            project_id: Optional[str],
            widget_id: Optional[str]
        }

    Returns:
        Dict with execution results
    """
    operation_start = time.time()
    user_hash = sanitize_user_id_for_log(user_id)

    try:
        logger.debug(f"[EXECUTOR:CHAT_POST] Starting post-response ops - user: {user_hash}")

        session_id = payload.get("session_id")
        is_first_message = payload.get("is_first_message", False)
        user_message = payload.get("user_message", "")
        ai_response = payload.get("ai_response", "")
        user_info = payload.get("user_info")
        enrichment_result = payload.get("enrichment_result")
        enrichment_metadata = payload.get("enrichment_metadata")
        memory_key = payload.get("memory_key", "")
        project_id = payload.get("project_id")
        widget_id = payload.get("widget_id")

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

        # 2. Process chat content with unified intelligence system
        try:
            # Format the complete conversation for processing
            conversation_text = f"""User: {user_message}

Assistant: {ai_response}"""
            
            # Process with unified intelligence system
            intelligence_result = await process_intelligence(
                user_id=user_id,
                content=conversation_text,
                entity_types=["shard"],
                source_type="chat",
                metadata={
                    "is_first_message": is_first_message,
                    "has_user_info": bool(user_info),
                    "executor": "chat_post_message_tasks",
                    "conversation_id": session_id,
                    "project_id": project_id,
                    "widget_id": widget_id
                }
            )
            
            if intelligence_result.get("success"):
                logger.debug(f"[EXECUTOR:CHAT_POST] ✅ Chat content processed by unified intelligence - user: {user_hash}")
            else:
                logger.warning(f"[EXECUTOR:CHAT_POST] ⚠️ Unified intelligence processing failed - user: {user_hash}: {intelligence_result.get('error')}")
                
        except Exception as intelligence_error:
            logger.error(
                f"[EXECUTOR:CHAT_POST] ❌ Unified intelligence processing failed (non-fatal): {str(intelligence_error)}",
                exc_info=True
            )

        # 3. ENQUEUE FEEDBACK JOB for MAB learning (runs 5 min after response sent)
        if enrichment_metadata and enrichment_metadata.get("decision_id"):
            try:
                from app.background_jobs.job_triggers import trigger_context_enrichment_feedback
                from app.convex_toolkit.api.chat_convex import get_conversation_by_id

                # Get actual message index from conversation
                message_index = 0  # Default fallback
                if session_id:
                    try:
                        conversation_result = await get_conversation_by_id(user_id, session_id)
                        if conversation_result.success:
                            conversation = conversation_result.data if isinstance(conversation_result.data, dict) else {}
                            messages = conversation.get("messages", [])
                            message_index = len(messages) - 1  # Last message index
                            logger.debug(f"[EXECUTOR:CHAT_POST:MAB] Calculated message_index={message_index} from {len(messages)} messages")
                        else:
                            logger.warning(f"[EXECUTOR:CHAT_POST:MAB] Failed to get conversation for message index calculation: {conversation_result.error}")
                    except Exception as conv_error:
                        logger.warning(f"[EXECUTOR:CHAT_POST:MAB] Error calculating message index: {str(conv_error)}")

                # Enqueue feedback job (5 minute delay)
                feedback_job_id = await trigger_context_enrichment_feedback(
                    user_id=user_id,
                    decision_id=enrichment_metadata["decision_id"],
                    conversation_id=session_id,
                    message_index=message_index,
                    agent_type="chat",
                    delay_seconds=300
                )

                if feedback_job_id:
                    logger.debug(
                        f"[EXECUTOR:CHAT_POST:MAB] Enqueued feedback job {feedback_job_id} | "
                        f"decision: {enrichment_metadata['decision_id']} | message_index: {message_index}"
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

        # 3b. Model Selection MAB feedback is now handled by explicit rating endpoint
        # (No preemptive job creation - jobs only created when user provides rating via /api/v1/feedback/chat_message)

        # 4. Generate and save conversation suggestions
        suggestions = None
        try:
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            
            # Get the assistant message ID from the conversation
            conversation_result = await get_conversation_by_id(user_id, session_id)
            if conversation_result.success:
                conversation = conversation_result.data if isinstance(conversation_result.data, dict) else {}
                messages = conversation.get("messages", [])
                
                # Find the last assistant message
                assistant_message_id = None
                for message in reversed(messages):
                    if message.get("role") == "assistant":
                        assistant_message_id = message.get("_id")
                        break
                
                if assistant_message_id:
                    memory_manager = MemoryManager()
                    suggestion_manager = SuggestionManager(memory_manager)
                    suggestions = await suggestion_manager.generate_and_save_suggestions(
                        key=memory_key,
                        user_id=user_id,
                        message_id=assistant_message_id,
                        session_id=session_id,
                        n=3
                    )
                    
                    if suggestions:
                        logger.debug(
                            f"[EXECUTOR:CHAT_POST] Generated and saved {len(suggestions)} suggestions to message {assistant_message_id} | "
                            f"elapsed: {time.time() - operation_start:.2f}s"
                        )
                else:
                    logger.warning(f"[EXECUTOR:CHAT_POST] No assistant message found to attach suggestions to")
            else:
                logger.warning(f"[EXECUTOR:CHAT_POST] Could not fetch conversation to attach suggestions: {conversation_result.error}")
                
        except Exception as e:
            logger.error(f"[EXECUTOR:CHAT_POST] Failed to generate and save suggestions: {str(e)}", exc_info=True)

        total_time = time.time() - operation_start
        logger.info(
            f"[EXECUTOR:CHAT_POST] ✅ Post-response ops complete | "
            f"user: {user_hash} | session: {session_id[:8] if session_id else 'none'}... | elapsed: {total_time:.2f}s"
        )

        return {
            "success": True,
            "suggestions_generated": len(suggestions) if suggestions else 0,
            "feedback_job_enqueued": enrichment_metadata and enrichment_metadata.get("decision_id") is not None,
            "context_tracked": enrichment_result is not None,
            "intelligence_processed": True  # Will be True if we reach this point without exception
        }

    except Exception as e:
        logger.error(
            f"[EXECUTOR:CHAT_POST] ❌ Post-response ops failed - user: {user_hash} | "
            f"Error: {str(e)}",
            exc_info=True
        )
        return {
            "success": False,
            "error": str(e)
        }


