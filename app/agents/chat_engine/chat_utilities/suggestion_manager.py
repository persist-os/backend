from typing import List, Dict, Optional
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.chat_utilities.suggestion_agent import SuggestionAgent
from app.convex_toolkit.api.chat_convex import update_message_suggestions
import logging

logger = logging.getLogger(__name__)

class SuggestionManager:
    def __init__(self, memory: MemoryManager):
        self.memory = memory
        self.suggestion_agent = SuggestionAgent(memory)

    async def get_conversation_suggestions(self, key: str, user_id: str, session_id: str = None, n: int = 3, conversation_history: List[Dict[str, str]] = None) -> List[str]:
        """
        Generates n suggestions for follow-up questions based on the conversation history.
        
        Parameters:
            key (str): The conversation key
            user_id (str): The user ID for agent context
            session_id (str, optional): The session ID for agent context
            n (int): Number of suggestions to generate (default: 3)
            conversation_history (List[Dict[str, str]], optional): List of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List[str]: List of suggested follow-up questions
        """
        logger.info(f"[SuggestionManager] Generating {n} question suggestions for key={key}, user_id={user_id}")
        
        return await self.suggestion_agent.generate_suggestions(
            memory_key=key,
            user_id=user_id,
            session_id=session_id,
            suggestion_type="questions",
            n=n,
            conversation_history=conversation_history
        )
            
    async def get_conversation_suggestions_answers(self, key: str, user_id: str, session_id: str = None, n: int = 3, conversation_history: List[Dict[str, str]] = None) -> List[str]:
        """
        Generates n suggestions for how a user might respond to the AI's last input.
        
        Parameters:
            key (str): The conversation key
            user_id (str): The user ID for agent context
            session_id (str, optional): The session ID for agent context
            n (int): Number of suggestions to generate (default: 3)
            conversation_history (List[Dict[str, str]], optional): List of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List[str]: List of suggested user responses
        """
        logger.info(f"[SuggestionManager] Generating {n} answer suggestions for key={key}, user_id={user_id}")
        
        return await self.suggestion_agent.generate_suggestions(
            memory_key=key,
            user_id=user_id,
            session_id=session_id,
            suggestion_type="answers",
            n=n,
            conversation_history=conversation_history
        )
    
    async def get_conversation_suggestions_mixed(self, key: str, user_id: str, session_id: str = None, n: int = 3, conversation_history: List[Dict[str, str]] = None) -> List[str]:
        """
        Generates n mixed suggestions (questions and answers) for conversation continuation.
        
        Parameters:
            key (str): The conversation key
            user_id (str): The user ID for agent context
            session_id (str, optional): The session ID for agent context
            n (int): Number of suggestions to generate (default: 3)
            conversation_history (List[Dict[str, str]], optional): List of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List[str]: List of mixed suggestions (questions and responses)
        """
        logger.info(f"[SuggestionManager] Generating {n} mixed suggestions for key={key}, user_id={user_id}")
        
        return await self.suggestion_agent.generate_suggestions(
            memory_key=key,
            user_id=user_id,
            session_id=session_id,
            suggestion_type="mixed",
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
        conversation_history: List[Dict[str, str]] = None,
        suggestion_type: str = "mixed"
    ) -> List[str]:
        """
        Generates suggestions and saves them to the specified message in Convex.
        
        Parameters:
            key (str): The conversation key
            user_id (str): The user ID for agent context
            message_id (str): The Convex message ID to save suggestions to
            session_id (str, optional): The session ID for agent context
            n (int): Number of suggestions to generate (default: 3)
            conversation_history (List[Dict[str, str]], optional): List of messages in format [{"role": "user|assistant", "content": "message"}]
            suggestion_type (str): Type of suggestions ("questions", "answers", "mixed")
            
        Returns:
            List[str]: List of generated suggestions
        """
        logger.info(f"[SuggestionManager] Generating and saving {n} {suggestion_type} suggestions for message {message_id}")
        
        # Generate suggestions
        suggestions = await self.suggestion_agent.generate_suggestions(
            memory_key=key,
            user_id=user_id,
            session_id=session_id,
            suggestion_type=suggestion_type,
            n=n,
            conversation_history=conversation_history
        )
        
        if suggestions:
            try:
                # Save suggestions to Convex message
                result = await update_message_suggestions(
                    user_id=user_id,
                    message_id=message_id,
                    suggestions=suggestions
                )
                
                if result.get("success"):
                    logger.info(f"[SuggestionManager] Successfully saved {len(suggestions)} suggestions to message {message_id}")
                else:
                    logger.error(f"[SuggestionManager] Failed to save suggestions to message {message_id}: {result.get('error')}")
                    
            except Exception as e:
                logger.error(f"[SuggestionManager] Exception saving suggestions to message {message_id}: {str(e)}", exc_info=True)
        
        return suggestions