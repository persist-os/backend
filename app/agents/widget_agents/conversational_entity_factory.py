"""
Conversational Entity Factory - Creates chat-posting entities.

PATTERN: Factory pattern from entity_factories.py
PURPOSE: Centralize all chat posting for widgets, artifacts, questions
"""

import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ConversationalEntityResult:
    """Result of conversational entity operation."""
    success: bool
    message_id: Optional[str] = None
    error: Optional[str] = None


class ConversationalEntityFactory:
    """
    Factory for creating conversational entities (widgets, artifacts, questions).
    
    ALL entities that post to project conversations use this factory.
    SINGLE implementation of chat posting (DRY).
    """
    
    async def _post_to_conversation(
        self,
        project_id: str,
        user_id: str,
        message: Dict[str, Any],
        conversation_id: str  # REQUIRED: Chat always provides conversation_id
    ) -> ConversationalEntityResult:
        """
        Core method - post message to project conversation.
        
        EXTRACTED from widget_question.py lines 148-196.
        Used by all public methods.
        
        CRITICAL: This is async and should be awaited - never use run_until_complete.
        
        Args:
            project_id: Project ID
            user_id: User ID
            message: Message dict to post
            conversation_id: Conversation ID from chat (REQUIRED - never queried)
        """
        try:
            logger.info(
                f"[ConversationalFactory] Posting message to project {project_id} "
                f"for user {user_id}, conversation {conversation_id}, "
                f"content length: {len(message.get('content', ''))} chars"
            )
            
            from app.convex_toolkit.api.chat_convex import add_message_to_conversation
            
            # Post message directly - conversation_id is always provided by chat
            logger.debug(
                f"[ConversationalFactory] Adding message to conversation {conversation_id}, "
                f"contentType: {message.get('contentType', 'none')}"
            )
            message_response = await add_message_to_conversation(
                user_id=user_id,
                conversation_id=conversation_id,
                message=message
            )
            
            if message_response.success:  # ✅ Use attribute
                # message_response.data contains conversationId (mutation returns conversationId)
                conversation_id_from_response = message_response.data if isinstance(message_response.data, str) else conversation_id
                logger.info(
                    f"[ConversationalFactory] ✅ Successfully posted message to conversation {conversation_id_from_response}"
                )
                return ConversationalEntityResult(
                    success=True,
                    message_id=conversation_id_from_response  # Use conversationId as message identifier
                )
            else:
                error_msg = message_response.error or 'Unknown error'  # ✅ Use attribute
                logger.error(
                    f"[ConversationalFactory] Failed to post message to conversation {conversation_id}: {error_msg}"
                )
                return ConversationalEntityResult(
                    success=False,
                    error=f"Failed to post message: {error_msg}"
                )
            
        except Exception as e:
            logger.error(
                f"[ConversationalFactory] Exception posting to conversation: {e}",
                exc_info=True
            )
            return ConversationalEntityResult(success=False, error=str(e))
    
    async def post_widget_introduction(
        self,
        project_id: str,
        user_id: str,
        widget_id: str,
        family_name: str,
        mission: str,
        conversation_id: str  # REQUIRED: Chat always provides conversation_id
    ) -> ConversationalEntityResult:
        """Post widget introduction when spawned."""
        message = {
            "content": f"🤖 **{family_name}** has joined your project!\n\n*{mission}*",
            "role": "assistant",
            "timestamp": int(__import__('time').time() * 1000),
            "contentType": "widget_introduction",
            "familyMetadata": {
                "familyId": widget_id,
                "familyName": family_name
            }
        }
        
        return await self._post_to_conversation(project_id, user_id, message, conversation_id)
    
    async def post_artifact_creation(
        self,
        project_id: str,
        user_id: str,
        artifact_id: str,
        artifact_type: str,
        artifact_title: str,
        widget_id: str,
        family_name: str,
        conversation_id: str  # REQUIRED: Chat always provides conversation_id
    ) -> ConversationalEntityResult:
        """Post artifact creation notification."""
        message = {
            "content": f"📋 **{artifact_title}** created by {family_name}",
            "role": "assistant",
            "timestamp": int(__import__('time').time() * 1000),
            "contentType": "artifact_created",
            "artifactMetadata": {
                "artifactId": artifact_id,
                "artifactType": artifact_type,
                "familyId": widget_id,
                "familyName": family_name
            }
        }
        
        return await self._post_to_conversation(project_id, user_id, message, conversation_id)
    
    async def post_widget_status(
        self,
        project_id: str,
        user_id: str,
        widget_id: str,
        family_name: str,
        status: str,  # "working", "completed", "paused", "failed"
        status_message: str,
        conversation_id: str  # REQUIRED: Chat always provides conversation_id
    ) -> ConversationalEntityResult:
        """Post widget status update."""
        emoji = {
            "working": "🔄",
            "completed": "✅",
            "paused": "⏸️",
            "failed": "❌"
        }.get(status, "")
        
        message = {
            "content": f"{emoji} **{family_name}** {status_message}",
            "role": "assistant",
            "timestamp": int(__import__('time').time() * 1000),
            "contentType": "widget_status",
            "familyMetadata": {
                "familyId": widget_id,
                "familyName": family_name
            }
        }
        
        return await self._post_to_conversation(project_id, user_id, message, conversation_id)
    
    async def post_a2a_announcement(
        self,
        project_id: str,
        user_id: str,
        agent_id: str,  # "orchestrator" or "chat"
        announcement: str,
        a2a_metadata: Dict[str, Any],
        conversation_id: str  # REQUIRED: Chat always provides conversation_id
    ) -> ConversationalEntityResult:
        """Post A2A announcement as conversation message."""
        # Format announcement content
        agent_emoji = "🎯" if agent_id == "orchestrator" else "💬"
        agent_name = "Orchestrator" if agent_id == "orchestrator" else "Chat Agent"
        
        # Build content with announcement and promised actions
        content_parts = [f"{agent_emoji} **{agent_name}**: {announcement}"]
        
        promised_actions = a2a_metadata.get("promised_actions", []) or a2a_metadata.get("chat_promised", [])
        if promised_actions:
            content_parts.append(f"\n**Promised:** {', '.join(promised_actions)}")
        
        conversation_stage = a2a_metadata.get("conversation_stage")
        if conversation_stage:
            content_parts.append(f"\n**Stage:** {conversation_stage}")
        
        # Include suggested title if available
        suggested_title = a2a_metadata.get("suggested_title")
        if not suggested_title and a2a_metadata.get("metadata", {}).get("suggested_title"):
            suggested_title = a2a_metadata["metadata"]["suggested_title"]
        if suggested_title:
            content_parts.append(f"\n**Suggested Title:** {suggested_title}")
        
        message = {
            "content": "\n".join(content_parts),
            "role": "assistant",
            "timestamp": int(__import__('time').time() * 1000),
            "contentType": "a2a_announcement",
            "a2aMetadata": {
                "agentId": agent_id,
                "report": a2a_metadata
            }
        }
        
        return await self._post_to_conversation(project_id, user_id, message, conversation_id)
    
    async def post_widget_agent_announcement(
        self,
        project_id: str,
        user_id: str,
        widget_id: str,
        family_name: str,
        agent_name: str,  # e.g., "Preflight Question Generator", "Artifact Planner", "Information Checker"
        announcement: str,
        conversation_id: str  # REQUIRED: Chat always provides conversation_id
    ) -> ConversationalEntityResult:
        """Post widget agent announcement as conversation message."""
        message = {
            "content": f"🔧 **{family_name}** ({agent_name}): {announcement}",
            "role": "assistant",
            "timestamp": int(__import__('time').time() * 1000),
            "contentType": "widget_agent_announcement",
            "familyMetadata": {
                "familyId": widget_id,
                "familyName": family_name,
                "agentName": agent_name
            }
        }
        
        return await self._post_to_conversation(project_id, user_id, message, conversation_id)


# Singleton instance
_factory: Optional[ConversationalEntityFactory] = None


def get_conversational_factory() -> ConversationalEntityFactory:
    """Get singleton factory instance."""
    global _factory
    if _factory is None:
        _factory = ConversationalEntityFactory()
    return _factory

