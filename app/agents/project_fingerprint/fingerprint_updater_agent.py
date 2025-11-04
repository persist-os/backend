"""
Fingerprint Updater Agent

Extracts structured insights from user messages and updates project fingerprints.
"""
import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.fingerprint_models import FingerprintUpdate
from app.convex_toolkit.api.project_fingerprint import (
    get_fingerprint_by_project,
    create_fingerprint
)
from app.convex_toolkit.api.projects import get_project_by_id
from app.convex_toolkit.api.base import call_convex_api

logger = logging.getLogger(__name__)


class FingerprintUpdaterAgent:
    """Agent for updating project fingerprints based on conversation messages."""
    
    async def update_or_create_fingerprint(
        self,
        project_id: str,
        user_id: str,
        user_message: str,
        session_id: str
    ) -> bool:
        """
        Update existing fingerprint or create new one.
        
        Uses sliding window of conversation history for context:
        - First update (message 5): Full conversation history
        - Later updates: Last 6 messages (3 exchanges)
        
        Args:
            project_id: Project to update
            user_id: User making the update
            user_message: Latest message to extract insights from
            session_id: Conversation ID for fetching history
            
        Returns:
            True if update succeeded, False otherwise
        """
        try:
            # Get existing fingerprint
            current_fingerprint = await get_fingerprint_by_project(project_id)
            
            # If no fingerprint exists, create it first
            if not current_fingerprint:
                logger.info(f"[FingerprintUpdater] 📝 Creating new fingerprint for {project_id}")
                success = await self._create_fingerprint(project_id, user_id)
                if not success:
                    return False
                # Get the newly created fingerprint
                current_fingerprint = await get_fingerprint_by_project(project_id)
                if not current_fingerprint:
                    logger.error(f"[FingerprintUpdater] ❌ Failed to retrieve newly created fingerprint")
                    return False
            
            # Get conversation history for context
            conversation_context = await self._get_conversation_window(
                user_id=user_id,
                session_id=session_id,
                is_first_update=(current_fingerprint is None)
            )
            
            # Extract insights from message with conversation context
            updates = await self._extract_insights(
                user_id=user_id,
                user_message=user_message,
                project_id=project_id,
                conversation_context=conversation_context
            )
            
            if not updates or not updates.has_updates():
                logger.debug(f"[FingerprintUpdater] No new insights to add")
                return True  # Not an error, just nothing to update
            
            # Merge updates with existing fingerprint
            final_updates = self._merge_updates(updates, current_fingerprint)
            
            # Save to Convex
            success = await self._save_updates(
                fingerprint_id=current_fingerprint.get("_id"),
                user_id=user_id,
                updates=final_updates
            )
            
            if success:
                extracted = list(updates.get_non_empty_fields().keys())
                logger.info(f"[FingerprintUpdater] ✅ Updated: {', '.join(extracted)}")
            
            return success
            
        except Exception as e:
            logger.error(f"[FingerprintUpdater] Error: {str(e)}", exc_info=True)
            return False
    
    async def _create_fingerprint(self, project_id: str, user_id: str) -> bool:
        """Create initial fingerprint for project."""
        try:
            # Get project details (returns data directly, not wrapped response)
            project_data = await get_project_by_id(project_id, user_id)
            if not project_data:
                logger.error(f"[FingerprintUpdater] Could not fetch project {project_id}")
                return False
            
            project_name = project_data.get("name", "Untitled Project")
            project_description = project_data.get("description", "")
            
            # Create fingerprint
            result = await create_fingerprint(
                project_id=project_id,
                user_id=user_id,
                name=f"{project_name} Fingerprint",
                description=project_description
            )
            
            if result.get("success"):
                fingerprint_id = result.get("data", {}).get("fingerprint_id")
                logger.info(f"[FingerprintUpdater] ✅ Created fingerprint: {fingerprint_id}")
                return True
            else:
                logger.error(f"[FingerprintUpdater] Failed to create: {result.get('error')}")
                return False
                
        except Exception as e:
            logger.error(f"[FingerprintUpdater] Create error: {str(e)}", exc_info=True)
            return False
    
    async def _get_conversation_window(
        self,
        user_id: str,
        session_id: str,
        is_first_update: bool
    ) -> str:
        """
        Get sliding window of conversation for context.
        
        - First update: Full conversation (up to 20 messages)
        - Later updates: Last 6 messages (3 exchanges)
        """
        try:
            from app.convex_toolkit.api.chat_convex import get_conversation_by_id
            
            conv_result = await get_conversation_by_id(user_id, session_id)
            if not conv_result.get("success"):
                logger.warning(f"[FingerprintUpdater] Could not fetch conversation")
                return ""
            
            messages = conv_result.get("conversation", {}).get("messages", [])
            if not messages:
                return ""
            
            # Sliding window: full context first time, last 6 messages after
            window_size = 20 if is_first_update else 6
            recent_messages = messages[-window_size:]
            
            # Format as conversation transcript
            transcript = []
            for msg in recent_messages:
                role = msg.get("role", "unknown")
                content = msg.get("content", "")
                if role and content:
                    transcript.append(f"{role.capitalize()}: {content}")
            
            context = "\n\n".join(transcript)
            logger.debug(f"[FingerprintUpdater] Using {len(recent_messages)} messages as context (first_update={is_first_update})")
            
            return context
            
        except Exception as e:
            logger.error(f"[FingerprintUpdater] Context window error: {str(e)}", exc_info=True)
            return ""
    
    async def _extract_insights(
        self,
        user_id: str,
        user_message: str,
        project_id: str,
        conversation_context: str
    ) -> Optional[FingerprintUpdate]:
        """Extract structured insights from message using LLM with conversation context."""
        try:
            logger.debug(f"[FingerprintUpdater] Extracting insights (context: {len(conversation_context)} chars)...")
            
            # Build input with context
            if conversation_context:
                agent_input = f"CONVERSATION HISTORY:\n{conversation_context}\n\n---\n\nEXTRACT INSIGHTS FROM THE FULL CONVERSATION ABOVE."
            else:
                agent_input = user_message
            
            result = await run_agent(
                user_id=user_id,
                input=agent_input,
                agent_type="fingerprint_updater",
                project_id=project_id,
                output_schema=FingerprintUpdate,
                temperature=0.3,
                max_tokens=500
            )
            
            if not result or not hasattr(result, 'run_output'):
                logger.warning(f"[FingerprintUpdater] Agent failed")
                return None
            
            return result.run_output.content
            
        except Exception as e:
            logger.error(f"[FingerprintUpdater] Extraction error: {str(e)}", exc_info=True)
            return None
    
    def _merge_updates(
        self,
        updates: FingerprintUpdate,
        current_fingerprint: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Merge new insights with existing fingerprint."""
        final_updates = {}
        
        for field, new_value in updates.get_non_empty_fields().items():
            existing = current_fingerprint.get(field, "")
            # Append new value to existing (with newline separator)
            final_updates[field] = f"{existing}\n{new_value}" if existing else new_value
        
        # Add timestamp
        final_updates["last_evolution"] = datetime.utcnow().isoformat()
        
        return final_updates
    
    async def _save_updates(
        self,
        fingerprint_id: str,
        user_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        """Save updates to Convex."""
        try:
            result = await call_convex_api(
                path="api/project-fingerprint/update",
                method="POST",
                args={
                    "fingerprintId": fingerprint_id,
                    "userId": user_id,
                    "updates": updates
                }
            )
            
            return result and result.get("success", False)
            
        except Exception as e:
            logger.error(f"[FingerprintUpdater] Save error: {str(e)}", exc_info=True)
            return False


# Singleton instance
fingerprint_updater_agent = FingerprintUpdaterAgent()

