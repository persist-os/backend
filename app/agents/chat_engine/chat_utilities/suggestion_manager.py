from typing import List
from app.agents.agent_factory import create_agent
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.utility.util_functions import load_prompt
import logging
from typing import Dict

logger = logging.getLogger(__name__)

class SuggestionManager:
    def __init__(self, memory: MemoryManager):
        self.memory = memory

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
        logger.info(f"[SuggestionManager] Generating {n} suggestions for key={key}, user_id={user_id}")
        
        # If conversation history is provided, ensure it's loaded into memory
        if conversation_history:
            logger.info(f"[SuggestionManager] Loading {len(conversation_history)} messages into memory")
            await self.memory.clear(key)
            for i, msg in enumerate(conversation_history):
                role = "USER" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "").strip()
                if content:  # Only add non-empty messages
                    # Don't call memory.append here as it tries to create/update Convex conversations
                    # Just add to in-memory transcript
                    transcript = self.memory.memory.get(key, "")
                    new_entry = f"{role}: {content}\n"
                    self.memory.memory[key] = transcript + new_entry
                    logger.debug(f"[SuggestionManager] Added message {i+1}/{len(conversation_history)}: {role}: length {len(content)} chars")
        
        # Get the transcript from memory
        transcript = self.memory.get_transcript(key)
        if not transcript:
            logger.warning(f"[SuggestionManager] No conversation transcript found for key={key}")
            return []

        logger.debug(f"[SuggestionManager] Current transcript length: {len(transcript)} chars")

        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[SuggestionManager] Generated conversation summary (length: {len(summarized)} chars)")
        
        # Load prompt template and format with actual values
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
                    line.strip('- ').strip().strip('"\'')
                    for line in response.get_content_as_string().split('\n')
                    if line.strip()
                ]
                # Return only the first n suggestions
                logger.info(f"Generated {len(suggestions[:n])} conversation suggestions for key={key}")
                return suggestions[:n]
            logger.warning(f"No suggestion content generated for key={key}")
            return []
        except Exception as e:
            logger.error(f"Error generating suggestions: {str(e)}")
            return []
            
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
        
        # If conversation history is provided, ensure it's loaded into memory
        if conversation_history:
            logger.info(f"[SuggestionManager] Loading {len(conversation_history)} messages into memory for answers")
            await self.memory.clear(key)
            for i, msg in enumerate(conversation_history):
                role = "USER" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "").strip()
                if content:  # Only add non-empty messages
                    # Don't call memory.append here as it tries to create/update Convex conversations
                    # Just add to in-memory transcript
                    transcript = self.memory.memory.get(key, "")
                    new_entry = f"{role}: {content}\n"
                    self.memory.memory[key] = transcript + new_entry
                    logger.debug(f"[SuggestionManager] Added message {i+1}/{len(conversation_history)}: {role}: length {len(content)} chars")
        
        # Get the transcript from memory
        transcript = self.memory.get_transcript(key)
        if not transcript:
            logger.warning(f"[SuggestionManager] No conversation transcript found for key={key}")
            return []
            
        logger.debug(f"[SuggestionManager] Current transcript for answers length: {len(transcript)} chars")
        
        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[SuggestionManager] Generated conversation summary for answers (length: {len(summarized)} chars)")
        
        # Load prompt template and format with actual values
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
                    if line.strip()
                ]
                # Return only the first n suggestions
                logger.info(f"Generated {len(suggestions[:n])} answer suggestions for key={key}")
                return suggestions[:n]
            logger.warning(f"No answer suggestions generated for key={key}")
            return []
        except Exception as e:
            logger.error(f"Error generating answer suggestions: {str(e)}")
            return []