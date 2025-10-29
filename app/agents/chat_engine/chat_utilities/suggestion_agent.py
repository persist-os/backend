"""
Centralized Suggestion Agent for Chat Engine.

Generates mixed conversation suggestions (questions and responses) using the agent factory pattern.
"""
from typing import List, Dict, Optional
from app.agents.agent_factory import create_agent, AgentConfig, ModelProvider
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.utility.util_functions import load_prompt
import logging

logger = logging.getLogger(__name__)


class SuggestionAgent:
    """
    Agent for generating mixed conversation suggestions.
    
    Always generates a mix of questions and responses using the suggestion_generation prompts.
    """
    
    def __init__(self, memory_manager: MemoryManager):
        self.memory = memory_manager
    
    async def generate_suggestions(
        self,
        memory_key: str,
        user_id: str,
        session_id: Optional[str] = None,
        n: int = 3,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> List[str]:
        """
        Generate mixed conversation suggestions (questions and responses).
        
        Args:
            memory_key: Memory key for conversation
            user_id: User identifier
            session_id: Optional session identifier
            n: Number of suggestions to generate
            conversation_history: Optional conversation history
            
        Returns:
            List of mixed suggestions (questions and responses)
        """
        try:
            transcript = await self._prepare_conversation_transcript(
                memory_key, conversation_history
            )
            
            if not transcript:
                logger.warning(f"[SuggestionAgent] No transcript found for key={memory_key}")
                return []
            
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
                response_model=None,
                parse_response=False
            )
            
            prompt_template = load_prompt("suggestion_generation/instructions")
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
                result = suggestions[:n]
                logger.info(f"[SuggestionAgent] Generated {len(result)} mixed suggestions")
                return result
            
            return []
            
        except Exception as e:
            logger.error(f"[SuggestionAgent] Error generating suggestions: {str(e)}", exc_info=True)
            return []
    
    async def _prepare_conversation_transcript(
        self,
        memory_key: str,
        conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> str:
        """Prepare conversation transcript for suggestion generation."""
        if conversation_history:
            logger.info(f"[SuggestionAgent] Loading {len(conversation_history)} messages into memory")
            await self.memory.clear(memory_key)
            for msg in conversation_history:
                role = "USER" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "").strip()
                if content:
                    transcript = self.memory.memory.get(memory_key, "")
                    new_entry = f"{role}: {content}\n"
                    self.memory.memory[memory_key] = transcript + new_entry
        
        transcript = self.memory.get_transcript(memory_key)
        if not transcript:
            return ""
        
        return self.memory.summarize_if_needed(transcript)


def create_suggestion_agent(memory_manager: MemoryManager) -> SuggestionAgent:
    """Create a suggestion agent instance."""
    return SuggestionAgent(memory_manager)
