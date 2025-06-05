from typing import List
from app.agents.chat_engine.agent_factory import create_agent
from app.agents.chat_engine.memory_manager import MemoryManager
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
                    await self.memory.append(key, role, content)
                    logger.debug(f"[SuggestionManager] Added message {i+1}/{len(conversation_history)}: {role}: {content[:50]}...")
        
        # Get the transcript from memory
        transcript = self.memory.get_transcript(key)
        if not transcript:
            logger.warning(f"[SuggestionManager] No conversation transcript found for key={key}")
            return []

        logger.debug(f"[SuggestionManager] Current transcript: {transcript[:200]}...")

        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[SuggestionManager] Generated conversation summary (length: {len(summarized)} chars)")
        
        prompt = f"""Based on this conversation summary:
                {summarized}

                Generate {n} questions that a USER could ask the AI chatbot to continue this conversation in a meaningful way.
                Format the response as a simple list of questions, one per line. No fluff, no extra text.
                Focus on questions that:
                1. The user would naturally ask to learn more about the discussed topics
                2. Help clarify or expand on important points from the conversation
                3. Guide the conversation in a productive direction

                Remember: These should be questions that a human user would ask the AI, not questions the AI would ask the user.
                """

        try:
            agent = create_agent(user_id=user_id, session_id=session_id)
            
            response = agent.run(
                message=prompt,
                stream=False,
                add_to_memory=False
            )
            
            if response:
                # Split the response into lines and clean up
                suggestions = [
                    line.strip('- ').strip()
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
        Generates n suggestions for how a user might respond to the AI's last message.
        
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
                    await self.memory.append(key, role, content)
                    logger.debug(f"[SuggestionManager] Added message {i+1}/{len(conversation_history)}: {role}: {content[:50]}...")
        
        # Get the transcript from memory
        transcript = self.memory.get_transcript(key)
        if not transcript:
            logger.warning(f"[SuggestionManager] No conversation transcript found for key={key}")
            return []
            
        logger.debug(f"[SuggestionManager] Current transcript for answers: {transcript[:200]}...")
        
        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"[SuggestionManager] Generated conversation summary for answers (length: {len(summarized)} chars)")
        
        prompt = f"""Based on this conversation summary:
                {summarized}

                Generate {n} possible responses that a USER might give to the AI's last message.
                Format the response as a simple list of responses, one per line. No fluff, no extra text.
                Do not include any markdown formatting, just plain text responses.
                Focus on responses that:
                1. A user might naturally say in response to the AI's last message
                2. Show different perspectives or reactions (agreement, disagreement, asking for clarification, etc.)
                3. Keep the conversation flowing naturally

                Remember: These should be natural user responses, not questions or AI responses.
                
                Example format:
                I'm just getting started with content creation
                I've been doing this for about a year now
                I'm not sure how to answer that
                """
                
        try:
            agent = create_agent(user_id=user_id, session_id=session_id)
            
            response = agent.run(
                message=prompt,
                stream=False,
                add_to_memory=False
            )
            
            if response:
                # Split the response into lines and clean up
                suggestions = [
                    line.strip()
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