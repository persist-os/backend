"""
Project Discovery Suggestion Manager - Tailored Suggestions for Fingerprint Discovery

Generates contextual suggestions specifically for project discovery conversations
that help build comprehensive project fingerprints.
"""

from typing import List, Dict, Optional
from app.agents.agent_factory import create_agent
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.utility.util_functions import load_prompt
import logging

logger = logging.getLogger(__name__)


class DiscoverySuggestionManager:
    """Manages suggestion generation for project discovery conversations."""
    
    def __init__(self, memory: MemoryManager):
        self.memory = memory

    async def get_discovery_answer_suggestions(
        self, 
        key: str, 
        user_id: str, 
        session_id: str = None, 
        n: int = 3, 
        conversation_history: List[Dict[str, str]] = None
    ) -> List[str]:
        """
        Generate answer suggestions tailored for project discovery conversations.
        
        Args:
            key: The conversation key
            user_id: The user ID for agent context
            session_id: The session ID for agent context
            n: Number of suggestions to generate (default: 3)
            conversation_history: List of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List of suggested user responses for discovery
        """
        logger.info(f"[DiscoverySuggestionManager] Generating {n} answer suggestions for discovery key={key}")
        
        # If conversation history is provided, ensure it's loaded into memory
        if conversation_history:
            logger.info(f"[DiscoverySuggestionManager] Loading {len(conversation_history)} messages into memory")
            # Format conversation for memory
            conversation_text = "\n".join([
                f"{msg['role']}: {msg['content']}" 
                for msg in conversation_history
            ])
            self.memory.add_to_memory(key, conversation_text)

        transcript = self.memory.get_transcript(key)
        if not transcript:
            logger.warning(f"[DiscoverySuggestionManager] No conversation transcript found for key={key}")
            return self._get_default_discovery_answers()
            
        logger.debug(f"[DiscoverySuggestionManager] Current transcript for answers: {transcript[:200]}...")
        
        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[DiscoverySuggestionManager] Generated conversation summary for discovery answers (length: {len(summarized)} chars)")
        
        # Load discovery-specific prompt template
        try:
            prompt_template = load_prompt("project_discovery/answer_suggestions")
            prompt = prompt_template.format(conversation_summary=summarized, n=n)
        except Exception as e:
            logger.warning(f"[DiscoverySuggestionManager] Failed to load discovery answer prompt: {str(e)}")
            # Fallback to chat prompt
            prompt_template = load_prompt("chat/answer_suggestions")
            prompt = prompt_template.format(conversation_summary=summarized, n=n)
                
        try:
            agent = create_agent(user_id=user_id, session_id=session_id, notepad_context=None)
            
            response = agent.run(
                input=prompt,
                stream=False,
                add_to_memory=False
            )
            
            if response:
                # Split the response into lines and clean up
                suggestions = [
                    line.strip().strip('"\'')
                    for line in response.get_content_as_string().split('\n')
                    if line.strip() and not line.strip().startswith('#') and len(line.strip()) > 5
                ]
                # Return only the first n suggestions
                logger.info(f"Generated {len(suggestions[:n])} discovery answer suggestions for key={key}")
                return suggestions[:n] if suggestions else self._get_default_discovery_answers()
            
            logger.warning(f"No discovery answer suggestions generated for key={key}")
            return self._get_default_discovery_answers()
            
        except Exception as e:
            logger.error(f"Error generating discovery answer suggestions: {str(e)}")
            return self._get_default_discovery_answers()

    async def get_discovery_question_suggestions(
        self, 
        key: str, 
        user_id: str, 
        session_id: str = None, 
        n: int = 3, 
        conversation_history: List[Dict[str, str]] = None
    ) -> List[str]:
        """
        Generate question suggestions tailored for project discovery conversations.
        
        Args:
            key: The conversation key
            user_id: The user ID for agent context
            session_id: The session ID for agent context
            n: Number of suggestions to generate (default: 3)
            conversation_history: List of messages in format [{"role": "user|assistant", "content": "message"}]
            
        Returns:
            List of suggested user questions for discovery
        """
        logger.info(f"[DiscoverySuggestionManager] Generating {n} question suggestions for discovery key={key}")
        
        # If conversation history is provided, ensure it's loaded into memory
        if conversation_history:
            logger.info(f"[DiscoverySuggestionManager] Loading {len(conversation_history)} messages into memory")
            # Format conversation for memory
            conversation_text = "\n".join([
                f"{msg['role']}: {msg['content']}" 
                for msg in conversation_history
            ])
            self.memory.add_to_memory(key, conversation_text)

        transcript = self.memory.get_transcript(key)
        if not transcript:
            logger.warning(f"[DiscoverySuggestionManager] No conversation transcript found for key={key}")
            return self._get_default_discovery_questions()
            
        logger.debug(f"[DiscoverySuggestionManager] Current transcript for questions: {transcript[:200]}...")
        
        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[DiscoverySuggestionManager] Generated conversation summary for discovery questions (length: {len(summarized)} chars)")
        
        # Load discovery-specific prompt template
        try:
            prompt_template = load_prompt("project_discovery/conversation_suggestions")
            prompt = prompt_template.format(conversation_summary=summarized, n=n)
        except Exception as e:
            logger.warning(f"[DiscoverySuggestionManager] Failed to load discovery question prompt: {str(e)}")
            # Fallback to chat prompt
            prompt_template = load_prompt("chat/conversation_suggestions")
            prompt = prompt_template.format(conversation_summary=summarized, n=n)
                
        try:
            agent = create_agent(user_id=user_id, session_id=session_id, notepad_context=None)
            
            response = agent.run(
                input=prompt,
                stream=False,
                add_to_memory=False
            )
            
            if response:
                # Split the response into lines and clean up
                suggestions = [
                    line.strip().strip('"\'')
                    for line in response.get_content_as_string().split('\n')
                    if line.strip() and not line.strip().startswith('#') and len(line.strip()) > 5
                ]
                # Return only the first n suggestions
                logger.info(f"Generated {len(suggestions[:n])} discovery question suggestions for key={key}")
                return suggestions[:n] if suggestions else self._get_default_discovery_questions()
            
            logger.warning(f"No discovery question suggestions generated for key={key}")
            return self._get_default_discovery_questions()
            
        except Exception as e:
            logger.error(f"Error generating discovery question suggestions: {str(e)}")
            return self._get_default_discovery_questions()

    def _get_default_discovery_answers(self) -> List[str]:
        """Get default answer suggestions for discovery conversations."""
        return [
            "I usually work better when I can see the big picture first",
            "Actually I'm not sure - I tend to figure things out as I go",
            "Yeah that sounds like how I approach most projects"
        ]

    def _get_default_discovery_questions(self) -> List[str]:
        """Get default question suggestions for discovery conversations."""
        return [
            "How do I know when I'm being too perfectionist with this project?",
            "What's the best way to stay motivated when progress feels slow?",
            "Should I be more structured or just go with the flow?"
        ]
