"""Helper functions for generating and formatting conversation suggestions."""

import logging
from typing import List, Dict, Any, Optional
from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager

logger = logging.getLogger(__name__)

class SuggestionHelper:
    """Handles generation and formatting of conversation suggestions."""
    
    def __init__(self, suggestion_manager: Optional[SuggestionManager] = None):
        """Initialize with an optional SuggestionManager instance."""
        self.suggestion_manager = suggestion_manager or SuggestionManager(MemoryManager())
    
    async def generate_suggestions(
        self, 
        memory_key: str,
        user_id: str,
        session_id: str,
        suggestion_type: str = "answers",
        count: int = 4,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> List[Dict[str, str]]:
        """
        Generate and format suggestions based on conversation context.
        
        Args:
            memory_key: Key to identify the conversation in memory
            user_id: ID of the user
            session_id: ID of the current session
            suggestion_type: Type of suggestions to generate ("answers" or "questions")
            count: Number of suggestions to generate
            conversation_history: Optional list of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List of formatted suggestion dictionaries
        """
        logger.info(f"[SuggestionHelper] Generating {suggestion_type} suggestions for user {user_id}, session {session_id}")
        
        if conversation_history:
            logger.debug(f"[SuggestionHelper] Conversation history ({len(conversation_history)} messages):")
            for i, msg in enumerate(conversation_history):
                role = msg.get("role", "unknown")
                content = msg.get("content", "").strip()
                logger.debug(f"  {i+1}. {role.upper()}: {content[:100]}{'...' if len(content) > 100 else ''}")
        
        try:
            # Get raw suggestions based on type
            if suggestion_type == "answers":
                logger.info(f"[SuggestionHelper] Getting answer suggestions...")
                suggestions = await self.suggestion_manager.get_conversation_suggestions_answers(
                    key=memory_key,
                    user_id=user_id,
                    session_id=session_id,
                    n=count,
                    conversation_history=conversation_history
                )
            else:
                logger.info(f"[SuggestionHelper] Getting question suggestions...")
                suggestions = await self.suggestion_manager.get_conversation_suggestions(
                    key=memory_key,
                    user_id=user_id,
                    session_id=session_id,
                    n=count,
                    conversation_history=conversation_history
                )
            
            logger.info(f"[SuggestionHelper] Generated {len(suggestions)} raw suggestions")
            
            # Format suggestions for frontend
            formatted = self._format_suggestions(suggestions)
            logger.info(f"[SuggestionHelper] Formatted {len(formatted)} suggestions")
            return formatted
            
        except Exception as e:
            logger.error(f"Error generating suggestions: {str(e)}")
            return []
    
    def _format_suggestions(self, suggestions: List[str]) -> List[str]:
        """
        Clean and return suggestion strings.
        
        Args:
            suggestions: List of raw suggestion strings
            
        Returns:
            List of cleaned suggestion strings
        """
        if not suggestions:
            logger.warning("[SuggestionHelper] No suggestions to format")
            return []
            
        logger.debug(f"[SuggestionHelper] Formatting {len(suggestions)} suggestions:")
        formatted = []
        for i, s in enumerate(suggestions):
            if s and s.strip():
                # Just return the cleaned string, no dict wrapping
                formatted.append(s.strip().strip('"\''))
                logger.debug(f"  {i+1}. {s[:100]}{'...' if len(s) > 100 else ''}")
            else:
                logger.warning(f"[SuggestionHelper] Empty or whitespace-only suggestion at index {i}")
                
        logger.info(f"[SuggestionHelper] Successfully formatted {len(formatted)} suggestions")
        return formatted
    
    def prepare_ongoing_response(
        self, 
        session: Any, 
        agent_message: str,
        suggestions: List[Dict[str, str]]
    ) -> Dict[str, Any]:
        """
        Prepare response data for ongoing conversation.
        
        Args:
            session: The current session object
            agent_message: The agent's response message
            suggestions: Formatted suggestions to include
            
        Returns:
            Formatted response dictionary
        """
        return {
            "agent_response": agent_message,
            "status": "ongoing",
            "session_id": session.session_id,
            "suggestions": suggestions,
            "metadata": {
                "covered_fields": session.metadata.get('covered_fields', {}),
                "is_persona_flow": True
            }
        }
