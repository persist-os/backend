"""
Centralized Suggestion Agent for Chat Engine.

Generates mixed conversation suggestions (questions and responses) using the unified run_agent() pattern.
"""
from typing import List, Dict, Optional
from app.agents.agent_factory import run_agent
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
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
            logger.info(f"[SuggestionAgent] Starting generation for {n} suggestions")
            transcript = await self._prepare_conversation_transcript(
                memory_key, conversation_history
            )
            
            if not transcript:
                logger.warning(f"[SuggestionAgent] No transcript found for key={memory_key}")
                return []
            
            logger.info(f"[SuggestionAgent] Transcript length: {len(transcript)} chars")
            
            # Use unified run_agent() pattern with Universal Prompt System
            logger.info(f"[SuggestionAgent] Calling run_agent with provider=azure, model=llama-4-scout-17b-16e")
            result = await run_agent(
                user_id=user_id,
                session_id=session_id,
                input=f"Generate {n} conversation suggestions",
                agent_type="suggestion_generation",
                provider="azure",
                model_id="llama-4-scout-17b-16e",
                template_context={
                    "conversation_summary": transcript,
                    "n": n
                }
            )
            
            logger.debug(f"[SuggestionAgent] run_agent returned: {type(result)}")
            
            if result and result.run_output:
                suggestions = [
                    line.strip('- ').strip().strip('"\'')
                    for line in result.run_output.content.split('\n')
                    if line.strip()
                ]
                result_list = suggestions[:n]
                logger.info(f"[SuggestionAgent] Generated {len(result_list)} mixed suggestions")
                return result_list
            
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
