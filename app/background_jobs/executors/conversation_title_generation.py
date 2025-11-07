"""
Conversation Title Generation Executor

Generates and updates conversation titles using the title agent.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.agents.chat_engine.chat_utilities.conversation_title_agent import ConversationTitleAgent
from app.convex_toolkit.api.chat_convex import update_conversation_title, get_conversation_by_id

logger = logging.getLogger(__name__)


@register_executor(JobType.CONVERSATION_TITLE_GENERATION)
async def execute_conversation_title_generation(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute conversation title generation and update.

    Args:
        user_id: User identifier
        payload: {
            user_id: str,
            session_id: str,
            user_message: str,
            ai_response: str,
            user_info: Optional[str],
            project_id: Optional[str]  # Can be provided directly or fetched from conversation
        }

    Returns:
        Dict with generation results
    """
    try:
        logger.debug(f"[EXECUTOR:TITLE] Generating title - user: {user_id}")

        session_id = payload.get("session_id")
        user_message = payload.get("user_message", "")
        ai_response = payload.get("ai_response", "")
        user_info = payload.get("user_info")
        project_id = payload.get("project_id")  # May be provided directly from post action

        if not session_id:
            return {"success": False, "error": "No session_id provided"}

        # Fetch conversation to get project_id if not already provided
        # This enables context enrichment with project information
        if not project_id:
            logger.debug(f"[EXECUTOR:TITLE] Fetching conversation {session_id} to get project context")
            conversation_result = await get_conversation_by_id(user_id, session_id)
            
            if conversation_result.get("success"):
                conversation = conversation_result.get("conversation", {})
                project_id = conversation.get("projectId")  # camelCase from Convex
                if project_id:
                    logger.debug(f"[EXECUTOR:TITLE] Found project_id: {project_id}")
                else:
                    logger.debug(f"[EXECUTOR:TITLE] No project_id in conversation (general conversation)")
            else:
                logger.warning(
                    f"[EXECUTOR:TITLE] Failed to fetch conversation for context: "
                    f"{conversation_result.get('error')}. Continuing without project context."
                )

        # Generate conversation title using title agent with context enrichment
        title_agent = ConversationTitleAgent()
        title = await title_agent.generate_title(
            user_message=user_message,
            ai_response=ai_response,
            user_id=user_id,
            user_info=user_info,
            conversation_id=session_id,  # ✅ Pass conversation_id for context enrichment
            project_id=project_id  # ✅ Pass project_id for project context (if available)
        )

        if title:
            # Update conversation title in Convex
            update_result = await update_conversation_title(
                user_id=user_id,
                conversation_id=session_id,
                title=title
            )

            if update_result.get("success"):
                logger.debug(f"[EXECUTOR:TITLE] Updated conversation title: {title}")
                return {
                    "success": True,
                    "title": title,
                    "updated": True
                }
            else:
                logger.error(f"[EXECUTOR:TITLE] Failed to update title: {update_result.get('error')}")
                return {
                    "success": False,
                    "title": title,
                    "error": update_result.get("error", "Update failed")
                }
        else:
            logger.warning("[EXECUTOR:TITLE] No title generated")
            return {
                "success": False,
                "error": "No title generated"
            }

    except Exception as e:
        logger.error(f"[EXECUTOR:TITLE] Error generating/updating title: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }
