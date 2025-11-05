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
        message: Dict[str, Any]
    ) -> ConversationalEntityResult:
        """
        Core method - post message to project conversation.
        
        EXTRACTED from widget_question.py lines 148-196.
        Used by all public methods.
        """
        try:
            from app.convex_toolkit.api.chat_convex import (
                get_or_create_project_conversation,
                add_message_to_conversation
            )
            
            # Get or create project conversation
            conversation_response = await get_or_create_project_conversation(
                project_id=project_id,
                user_id=user_id
            )
            
            if not conversation_response.get("success"):
                return ConversationalEntityResult(
                    success=False,
                    error=f"Failed to get conversation: {conversation_response.get('error')}"
                )
            
            conversation_id = conversation_response.get("data")
            
            # Post message
            message_response = await add_message_to_conversation(
                user_id=user_id,
                conversation_id=conversation_id,
                message=message
            )
            
            if message_response.get("success"):
                return ConversationalEntityResult(
                    success=True,
                    message_id=message_response.get("messageId")
                )
            else:
                return ConversationalEntityResult(
                    success=False,
                    error=f"Failed to post message: {message_response.get('error')}"
                )
            
        except Exception as e:
            logger.error(f"[ConversationalFactory] Exception: {e}", exc_info=True)
            return ConversationalEntityResult(success=False, error=str(e))
    
    async def post_widget_introduction(
        self,
        project_id: str,
        user_id: str,
        widget_id: str,
        family_name: str,
        mission: str
    ) -> ConversationalEntityResult:
        """Post widget introduction when spawned."""
        message = {
            "content": f"🤖 **{family_name}** has joined your project!\n\n*{mission}*",
            "role": "assistant",
            "timestamp": int(__import__('time').time() * 1000),
            "contentType": "widget_introduction",
            "familyMetadata": {
                "familyId": widget_id,
                "familyName": family_name,
                "mission": mission
            }
        }
        
        return await self._post_to_conversation(project_id, user_id, message)
    
    async def post_artifact_creation(
        self,
        project_id: str,
        user_id: str,
        artifact_id: str,
        artifact_type: str,
        artifact_title: str,
        widget_id: str,
        family_name: str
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
        
        return await self._post_to_conversation(project_id, user_id, message)
    
    async def post_widget_status(
        self,
        project_id: str,
        user_id: str,
        widget_id: str,
        family_name: str,
        status: str,  # "working", "completed", "paused", "failed"
        status_message: str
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
                "familyName": family_name,
                "status": status
            }
        }
        
        return await self._post_to_conversation(project_id, user_id, message)


# Singleton instance
_factory: Optional[ConversationalEntityFactory] = None


def get_conversational_factory() -> ConversationalEntityFactory:
    """Get singleton factory instance."""
    global _factory
    if _factory is None:
        _factory = ConversationalEntityFactory()
    return _factory

