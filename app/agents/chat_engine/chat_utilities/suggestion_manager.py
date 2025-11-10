from typing import List, Dict, Optional
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.chat_utilities.suggestion_agent import SuggestionAgent
from app.convex_toolkit.api.chat_convex import update_message_suggestions
from app.utility.log_sanitizer import sanitize_user_id_for_log
import logging

logger = logging.getLogger(__name__)

class SuggestionManager:
    def __init__(self, memory: MemoryManager):
        self.memory = memory
        self.suggestion_agent = SuggestionAgent(memory)

    async def generate_suggestions(
        self, 
        key: str, 
        user_id: str, 
        session_id: str = None, 
        n: int = 3, 
        conversation_history: List[Dict[str, str]] = None
    ) -> List[str]:
        """
        Generates n mixed suggestions (questions and responses) for conversation continuation.
        
        Parameters:
            key (str): The conversation key
            user_id (str): The user ID for agent context
            session_id (str, optional): The session ID for agent context
            n (int): Number of suggestions to generate (default: 3)
            conversation_history (List[Dict[str, str]], optional): List of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List[str]: List of mixed suggestions (questions and responses)
        """
        logger.info(f"[SuggestionManager] Generating {n} mixed suggestions for key={key}, user_id={sanitize_user_id_for_log(user_id)}")
        
        return await self.suggestion_agent.generate_suggestions(
            memory_key=key,
            user_id=user_id,
            session_id=session_id,
            n=n,
            conversation_history=conversation_history
        )
    
    async def generate_and_save_suggestions(
        self, 
        key: str, 
        user_id: str, 
        message_id: str, 
        session_id: str = None, 
        n: int = 3, 
        conversation_history: List[Dict[str, str]] = None
    ) -> List[str]:
        """
        Generates mixed suggestions and saves them to the specified message in Convex.
        
        Parameters:
            key (str): The conversation key
            user_id (str): The user ID for agent context
            message_id (str): The Convex message ID to save suggestions to
            session_id (str, optional): The session ID for agent context
            n (int): Number of suggestions to generate (default: 3)
            conversation_history (List[Dict[str, str]], optional): List of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List[str]: List of generated mixed suggestions
        """
        logger.info(f"[SuggestionManager] Generating and saving {n} mixed suggestions for message {message_id}")
        
        suggestions = await self.suggestion_agent.generate_suggestions(
            memory_key=key,
            user_id=user_id,
            session_id=session_id,
            n=n,
            conversation_history=conversation_history
        )
        
        if suggestions:
            try:
                result = await update_message_suggestions(
                    user_id=user_id,
                    message_id=message_id,
                    suggestions=suggestions
                )
                
                if result.success:
                    logger.info(f"[SuggestionManager] Successfully saved {len(suggestions)} suggestions to message {message_id}")
                else:
                    logger.error(f"[SuggestionManager] Failed to save suggestions to message {message_id}: {result.error or 'Unknown error'}")
                    
            except Exception as e:
                logger.error(f"[SuggestionManager] Exception saving suggestions to message {message_id}: {str(e)}", exc_info=True)
        
        return suggestions