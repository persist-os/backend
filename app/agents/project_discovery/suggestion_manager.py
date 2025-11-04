"""
Project Discovery Suggestion Manager - Tailored Suggestions for Fingerprint Discovery

Generates contextual suggestions specifically for project discovery conversations
that help build comprehensive project fingerprints.

Migrated to use run_agent() API - removed duplicate code and hardcoded prompts.
"""

from typing import List, Dict, Optional
from app.agents.agent_factory import run_agent
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
import logging

logger = logging.getLogger(__name__)


class DiscoverySuggestionManager:
    """Manages suggestion generation for project discovery conversations."""
    
    def __init__(self, memory: MemoryManager):
        self.memory = memory

    async def _generate_suggestions(
        self, 
        key: str,
        user_id: str,
        session_id: str,
        operation: str,  # "answers" or "questions"
        n: int,
        conversation_history: List[Dict[str, str]] = None
    ) -> List[str]:
        """
        Unified suggestion generation method (eliminates duplicate code).
        
        Args:
            key: The conversation key
            user_id: The user ID for agent context
            session_id: The session ID for agent context
            operation: Type of suggestions ("answers" or "questions")
            n: Number of suggestions to generate
            conversation_history: List of messages
            
        Returns:
            List of generated suggestions
        """
        logger.info(f"[_generate_suggestions] Generating {n} {operation} for discovery key={key}, user={user_id}")
        
        # Load conversation history into memory
        if conversation_history:
            logger.info(f"[_generate_suggestions] Loading {len(conversation_history)} messages into memory")
            await self.memory.clear(key)
            for i, msg in enumerate(conversation_history):
                role = "USER" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "").strip()
                if content:
                    transcript = self.memory.memory.get(key, "")
                    new_entry = f"{role}: {content}\n"
                    self.memory.memory[key] = transcript + new_entry
                    logger.debug(f"[_generate_suggestions] Added message {i+1}: {role}, length {len(content)} chars")

        transcript = self.memory.get_transcript(key)
        if not transcript or len(transcript.strip()) < 20:
            logger.warning(f"[_generate_suggestions] No valid transcript for key={key}")
            return self._get_default_suggestions(operation)
            
        logger.info(f"[_generate_suggestions] Transcript length: {len(transcript)} chars")
        
        # Summarize if needed
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[_generate_suggestions] Summary length: {len(summarized)} chars")
        
        try:
            logger.info(f"[_generate_suggestions] Running agent for {operation}")
            
            # Use unified run_agent() API - NO hardcoded prompts!
            result = await run_agent(
                user_id=user_id,
                session_id=session_id,
                input=f"Generate {n} {operation} for discovery",
                agent_type="project_discovery_suggestions",
                provider="google",
                model_id="gemini-2.0-flash-exp",
                operation=f"{operation}_suggestions",
                template_context={
                    "conversation_summary": summarized,
                    "n": n,
                    "suggestion_type": operation
                }
            )
            
            if result and result.run_output:
                response_text = result.run_output.content if hasattr(result.run_output, 'content') else str(result.run_output)
                logger.info(f"[_generate_suggestions] Agent response length: {len(response_text)} chars")
                
                # Parse suggestions from response
                suggestions = [
                    line.strip().strip('"\'').strip('*').strip('-')
                    for line in response_text.split('\n')
                    if line.strip() 
                    and not line.strip().startswith('#') 
                    and not line.strip().lower().startswith('here are')
                    and not line.strip().lower().startswith('example')
                    and len(line.strip()) > 10
                ]
                
                logger.info(f"[_generate_suggestions] Parsed {len(suggestions)} suggestions")
                
                if suggestions and len(suggestions) >= 1:
                    final_suggestions = suggestions[:n]
                    logger.info(f"[_generate_suggestions] Returning {len(final_suggestions)} {operation}: {final_suggestions}")
                    return final_suggestions
                else:
                    logger.warning(f"[_generate_suggestions] No valid suggestions parsed")
                    return self._get_default_suggestions(operation)
            
            logger.warning(f"[_generate_suggestions] No response from agent")
            return self._get_default_suggestions(operation)
            
        except Exception as e:
            logger.error(f"[_generate_suggestions] Error generating {operation}: {str(e)}", exc_info=True)
            return self._get_default_suggestions(operation)
    
    def _get_default_suggestions(self, operation: str) -> List[str]:
        """Get default suggestions based on operation type."""
        if operation == "answers":
            return self._get_default_discovery_answers()
        else:
            return self._get_default_discovery_questions()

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
        return await self._generate_suggestions(
            key=key,
            user_id=user_id,
            session_id=session_id,
            operation="answers",
            n=n,
            conversation_history=conversation_history
        )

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
        return await self._generate_suggestions(
            key=key,
            user_id=user_id,
            session_id=session_id,
            operation="questions",
            n=n,
            conversation_history=conversation_history
        )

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
