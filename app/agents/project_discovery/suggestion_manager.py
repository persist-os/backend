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
        logger.info(f"[DiscoverySuggestionManager] Generating {n} answer suggestions for discovery key={key}, user={user_id}")
        
        # If conversation history is provided, ensure it's loaded into memory
        if conversation_history:
            logger.info(f"[DiscoverySuggestionManager] Loading {len(conversation_history)} messages into memory")
            # Clear existing memory and load conversation history
            await self.memory.clear(key)
            for i, msg in enumerate(conversation_history):
                role = "USER" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "").strip()
                if content:  # Only add non-empty messages
                    # Directly manipulate in-memory transcript (same pattern as chat SuggestionManager)
                    transcript = self.memory.memory.get(key, "")
                    new_entry = f"{role}: {content}\n"
                    self.memory.memory[key] = transcript + new_entry
                    logger.debug(f"[DiscoverySuggestionManager] Added message {i+1}/{len(conversation_history)}: {role}: {content[:50]}...")

        transcript = self.memory.get_transcript(key)
        if not transcript or len(transcript.strip()) < 20:
            logger.warning(f"[DiscoverySuggestionManager] No valid conversation transcript for key={key}")
            return self._get_default_discovery_answers()
            
        logger.info(f"[DiscoverySuggestionManager] Transcript length: {len(transcript)} chars, preview: {transcript[:100]}...")
        
        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[DiscoverySuggestionManager] Summary length: {len(summarized)} chars")
        
        # Load discovery-specific prompt template
        try:
            prompt_template = load_prompt("project_discovery/answer_suggestions")
            prompt = prompt_template.format(conversation_summary=summarized, n=n)
            logger.info(f"[DiscoverySuggestionManager] Loaded discovery answer prompt, length: {len(prompt)}")
        except Exception as e:
            logger.warning(f"[DiscoverySuggestionManager] Failed to load discovery answer prompt: {str(e)}, trying fallback")
            try:
                prompt_template = load_prompt("chat/answer_suggestions")
                prompt = prompt_template.format(conversation_summary=summarized, n=n)
            except Exception as fallback_error:
                logger.error(f"[DiscoverySuggestionManager] Fallback prompt also failed: {str(fallback_error)}")
                return self._get_default_discovery_answers()
                
        try:
            logger.info(f"[DiscoverySuggestionManager] Creating agent for user={user_id}")
            agent = create_agent(user_id=user_id, session_id=session_id, notepad_context=None)
            
            logger.info(f"[DiscoverySuggestionManager] Running agent for answer suggestions")
            response = agent.run(
                input=prompt,
                stream=False,
                add_to_memory=False
            )
            
            if response:
                response_text = response.get_content_as_string()
                logger.info(f"[DiscoverySuggestionManager] Agent response length: {len(response_text)}, preview: {response_text[:150]}...")
                
                # Split the response into lines and clean up
                suggestions = [
                    line.strip().strip('"\'').strip('*').strip('-')
                    for line in response_text.split('\n')
                    if line.strip() 
                    and not line.strip().startswith('#') 
                    and not line.strip().lower().startswith('here are')
                    and not line.strip().lower().startswith('example')
                    and len(line.strip()) > 10
                ]
                
                logger.info(f"[DiscoverySuggestionManager] Parsed {len(suggestions)} suggestions from response")
                
                if suggestions and len(suggestions) >= 1:
                    final_suggestions = suggestions[:n]
                    logger.info(f"[DiscoverySuggestionManager] Returning {len(final_suggestions)} answer suggestions: {final_suggestions}")
                    return final_suggestions
                else:
                    logger.warning(f"[DiscoverySuggestionManager] No valid suggestions parsed from response")
                    return self._get_default_discovery_answers()
            
            logger.warning(f"[DiscoverySuggestionManager] No response from agent for key={key}")
            return self._get_default_discovery_answers()
            
        except Exception as e:
            logger.error(f"[DiscoverySuggestionManager] Error generating discovery answer suggestions: {str(e)}", exc_info=True)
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
        logger.info(f"[DiscoverySuggestionManager] Generating {n} question suggestions for discovery key={key}, user={user_id}")
        
        # If conversation history is provided, ensure it's loaded into memory
        if conversation_history:
            logger.info(f"[DiscoverySuggestionManager] Loading {len(conversation_history)} messages into memory")
            # Clear existing memory and load conversation history
            await self.memory.clear(key)
            for i, msg in enumerate(conversation_history):
                role = "USER" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "").strip()
                if content:  # Only add non-empty messages
                    # Directly manipulate in-memory transcript (same pattern as chat SuggestionManager)
                    transcript = self.memory.memory.get(key, "")
                    new_entry = f"{role}: {content}\n"
                    self.memory.memory[key] = transcript + new_entry
                    logger.debug(f"[DiscoverySuggestionManager] Added message {i+1}/{len(conversation_history)}: {role}: {content[:50]}...")

        transcript = self.memory.get_transcript(key)
        if not transcript or len(transcript.strip()) < 20:
            logger.warning(f"[DiscoverySuggestionManager] No valid conversation transcript for key={key}")
            return self._get_default_discovery_questions()
            
        logger.info(f"[DiscoverySuggestionManager] Transcript length: {len(transcript)} chars, preview: {transcript[:100]}...")
        
        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[DiscoverySuggestionManager] Summary length: {len(summarized)} chars")
        
        # Load discovery-specific prompt template
        try:
            prompt_template = load_prompt("project_discovery/conversation_suggestions")
            prompt = prompt_template.format(conversation_summary=summarized, n=n)
            logger.info(f"[DiscoverySuggestionManager] Loaded discovery question prompt, length: {len(prompt)}")
        except Exception as e:
            logger.warning(f"[DiscoverySuggestionManager] Failed to load discovery question prompt: {str(e)}, trying fallback")
            try:
                prompt_template = load_prompt("chat/conversation_suggestions")
                prompt = prompt_template.format(conversation_summary=summarized, n=n)
            except Exception as fallback_error:
                logger.error(f"[DiscoverySuggestionManager] Fallback prompt also failed: {str(fallback_error)}")
                return self._get_default_discovery_questions()
                
        try:
            logger.info(f"[DiscoverySuggestionManager] Creating agent for user={user_id}")
            agent = create_agent(user_id=user_id, session_id=session_id, notepad_context=None)
            
            logger.info(f"[DiscoverySuggestionManager] Running agent for question suggestions")
            response = agent.run(
                input=prompt,
                stream=False,
                add_to_memory=False
            )
            
            if response:
                response_text = response.get_content_as_string()
                logger.info(f"[DiscoverySuggestionManager] Agent response length: {len(response_text)}, preview: {response_text[:150]}...")
                
                # Split the response into lines and clean up
                suggestions = [
                    line.strip().strip('"\'').strip('*').strip('-')
                    for line in response_text.split('\n')
                    if line.strip() 
                    and not line.strip().startswith('#')
                    and not line.strip().lower().startswith('here are')
                    and not line.strip().lower().startswith('example')
                    and len(line.strip()) > 10
                ]
                
                logger.info(f"[DiscoverySuggestionManager] Parsed {len(suggestions)} suggestions from response")
                
                if suggestions and len(suggestions) >= 1:
                    final_suggestions = suggestions[:n]
                    logger.info(f"[DiscoverySuggestionManager] Returning {len(final_suggestions)} question suggestions: {final_suggestions}")
                    return final_suggestions
                else:
                    logger.warning(f"[DiscoverySuggestionManager] No valid suggestions parsed from response")
                    return self._get_default_discovery_questions()
            
            logger.warning(f"[DiscoverySuggestionManager] No response from agent for key={key}")
            return self._get_default_discovery_questions()
            
        except Exception as e:
            logger.error(f"[DiscoverySuggestionManager] Error generating discovery question suggestions: {str(e)}", exc_info=True)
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
