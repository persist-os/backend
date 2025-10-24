"""
Centralized Suggestion Agent for Chat Engine.

Handles both question and answer suggestion generation using the agent factory pattern.
Provides a unified interface for generating conversation suggestions.
"""
from typing import List, Dict, Optional, Any
from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.utility.util_functions import load_prompt
import logging

logger = logging.getLogger(__name__)


class SuggestionAgent:
    """
    Centralized agent for generating conversation suggestions.
    
    Uses the agent factory pattern to create a unified suggestion generation system
    that can produce both questions and answers with high-quality prompts.
    """
    
    def __init__(self, memory_manager: MemoryManager):
        self.memory = memory_manager
    
    async def generate_suggestions(
        self,
        memory_key: str,
        user_id: str,
        session_id: Optional[str] = None,
        suggestion_type: str = "mixed",
        n: int = 3,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> List[str]:
        """
        Generate conversation suggestions using a centralized agent.
        
        Args:
            memory_key: Memory key for conversation
            user_id: User identifier
            session_id: Optional session identifier
            suggestion_type: Type of suggestions ("questions", "answers", "mixed")
            n: Number of suggestions to generate
            conversation_history: Optional conversation history
            
        Returns:
            List of suggestions
        """
        try:
            # Load conversation transcript
            transcript = await self._prepare_conversation_transcript(
                memory_key, conversation_history
            )
            
            if not transcript:
                logger.warning(f"[SuggestionAgent] No transcript found for key={memory_key}")
                return []
            
            # Create agent using factory pattern
            agent_config = AgentConfig(
                agent_type="suggestion_generation",
                provider=ModelProvider.GOOGLE,
                debug_mode=False,
                add_datetime_to_context=True
            )
            
            agent = create_agent(
                user_id=user_id,
                session_id=session_id,
                agent_config=agent_config,
                response_model=None,  # Raw text output
                parse_response=False
            )
            
            # Generate suggestions based on type
            if suggestion_type == "questions":
                suggestions = await self._generate_question_suggestions(
                    agent, transcript, n
                )
            elif suggestion_type == "answers":
                suggestions = await self._generate_answer_suggestions(
                    agent, transcript, n
                )
            else:  # mixed
                suggestions = await self._generate_mixed_suggestions(
                    agent, transcript, n
                )
            
            logger.info(f"[SuggestionAgent] Generated {len(suggestions)} {suggestion_type} suggestions")
            return suggestions
            
        except Exception as e:
            logger.error(f"[SuggestionAgent] Error generating suggestions: {str(e)}", exc_info=True)
            return []
    
    async def _prepare_conversation_transcript(
        self,
        memory_key: str,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> str:
        """Prepare conversation transcript for suggestion generation."""
        # If conversation history is provided, load it into memory
        if conversation_history:
            logger.info(f"[SuggestionAgent] Loading {len(conversation_history)} messages into memory")
            await self.memory.clear(memory_key)
            for i, msg in enumerate(conversation_history):
                role = "USER" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "").strip()
                if content:
                    transcript = self.memory.memory.get(memory_key, "")
                    new_entry = f"{role}: {content}\n"
                    self.memory.memory[memory_key] = transcript + new_entry
        
        # Get the transcript from memory
        transcript = self.memory.get_transcript(memory_key)
        if not transcript:
            return ""
        
        # Summarize if needed
        return self.memory.summarize_if_needed(transcript)
    
    async def _generate_question_suggestions(
        self,
        agent,
        transcript: str,
        n: int
    ) -> List[str]:
        """Generate question-based suggestions."""
        prompt_template = load_prompt("chat/conversation_suggestions")
        prompt = prompt_template.format(conversation_summary=transcript, n=n)
        
        response = agent.run(
            input=prompt,
            stream=False,
            add_to_memory=False
        )
        
        if response:
            suggestions = [
                line.strip('- ').strip().strip('"\'')
                for line in response.get_content_as_string().split('\n')
                if line.strip()
            ]
            return suggestions[:n]
        return []
    
    async def _generate_answer_suggestions(
        self,
        agent,
        transcript: str,
        n: int
    ) -> List[str]:
        """Generate answer-based suggestions."""
        prompt_template = load_prompt("chat/answer_suggestions")
        prompt = prompt_template.format(conversation_summary=transcript, n=n)
        
        response = agent.run(
            input=prompt,
            stream=False,
            add_to_memory=False
        )
        
        if response:
            suggestions = [
                line.strip().strip('"\'')
                for line in response.get_content_as_string().split('\n')
                if line.strip()
            ]
            return suggestions[:n]
        return []
    
    async def _generate_mixed_suggestions(
        self,
        agent,
        transcript: str,
        n: int
    ) -> List[str]:
        """Generate mixed question and answer suggestions."""
        # Load the enhanced mixed suggestions prompt
        prompt_template = load_prompt("chat/mixed_suggestions")
        prompt = prompt_template.format(conversation_summary=transcript, n=n)
        
        response = agent.run(
            input=prompt,
            stream=False,
            add_to_memory=False
        )
        
        if response:
            suggestions = [
                line.strip().strip('"\'')
                for line in response.get_content_as_string().split('\n')
                if line.strip()
            ]
            return suggestions[:n]
        return []


def create_suggestion_agent(memory_manager: MemoryManager) -> SuggestionAgent:
    """Create a suggestion agent instance."""
    return SuggestionAgent(memory_manager)
