"""
Fingerprint Updater Agent

Extracts structured insights from user messages and updates project fingerprints.
"""
import logging
from typing import Dict, Any, Optional
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.fingerprint_models import FingerprintUpdate
from app.convex_toolkit.api.assignment_fingerprint import (
    create_assignment_fingerprint,
    update_assignment_fingerprint,
    get_assignment_fingerprint
)
from app.convex_toolkit.api.projects import get_project_by_id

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
            # ✅ SECURITY: Pass user_id for ownership validation
            current_fingerprint = await get_assignment_fingerprint(project_id, user_id)
            
            # If no fingerprint exists, create it first
            if not current_fingerprint:
                logger.info(f"[FingerprintUpdater] 📝 Creating new fingerprint for {project_id}")
                success = await self._create_fingerprint(project_id, user_id)
                if not success:
                    return False
                # Get the newly created fingerprint
                current_fingerprint = await get_assignment_fingerprint(project_id, user_id)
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
            # ✅ LAW #4: Use model_dump(by_alias=True) to convert snake_case → camelCase
            final_updates = self._merge_updates(updates, current_fingerprint)
            
            # Save to Convex
            # ✅ Pass project_id for new assignment fingerprint API
            success = await self._save_updates(
                project_id=project_id,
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
        """
        Create initial assignment fingerprint for project.
        
        ✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md:
        - Uses .success, .data, .error attributes (NEVER .get())
        - Returns ConvexResponse from create_assignment_fingerprint()
        """
        try:
            # Create fingerprint with minimal initial data
            # Initial fingerprint starts empty - will be populated by first update
            response = await create_assignment_fingerprint(
                project_id=project_id,
                user_id=user_id,
                data={"messageCount": 0}  # Track message count
            )
            
            # ✅ Use .success attribute (not .get())
            if response.success:
                fingerprint_id = response.data  # ✅ Use .data attribute
                logger.info(f"[FingerprintUpdater] ✅ Created fingerprint: {fingerprint_id}")
                return True
            else:
                logger.error(f"[FingerprintUpdater] Failed to create: {response.error}")  # ✅ Use .error attribute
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
                provider="azure",
                model_id="llama-4-scout-17b-16e",
                project_id=project_id,
                output_schema=FingerprintUpdate,
                temperature=0.3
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
        """
        Merge new insights with existing fingerprint.
        
        ✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md LAW #4:
        - Uses model_dump(by_alias=True) to convert snake_case → camelCase
        - Matches Convex validators exactly
        """
        final_updates = {}
        
        # ✅ Use model_dump with by_alias=True to get camelCase keys
        updates_dict = updates.model_dump(by_alias=True, exclude_none=True)
        
        for field, new_value in updates_dict.items():
            existing = current_fingerprint.get(field, "")
            # Append new value to existing (with newline separator)
            final_updates[field] = f"{existing}\n{new_value}" if existing else new_value
        
        # Note: Removed last_evolution as it's not in the validator
        
        return final_updates
    
    async def _save_updates(
        self,
        project_id: str,
        user_id: str,
        updates: Dict[str, Any]
    ) -> bool:
        """
        Save updates to assignment fingerprint.
        
        ✅ FOLLOWS CONVEX_SAVE_ABSOLUTE_LAW.md:
        - Uses .success attribute (NEVER .get())
        - Returns ConvexResponse from update_assignment_fingerprint()
        """
        try:
            response = await update_assignment_fingerprint(
                project_id=project_id,
                user_id=user_id,
                updates=updates
            )
            
            # ✅ Use .success attribute (not .get())
            return response.success
            
        except Exception as e:
            logger.error(f"[FingerprintUpdater] Save error: {str(e)}", exc_info=True)
            return False


# Singleton instance
fingerprint_updater_agent = FingerprintUpdaterAgent()

