from typing import List
from app.agents.chat_engine.agent_factory import create_agent
from app.agents.chat_engine.memory_manager import MemoryManager
import logging

logger = logging.getLogger(__name__)

class SuggestionManager:
    def __init__(self, memory: MemoryManager):
        self.memory = memory

    async def get_conversation_suggestions(self, key: str, user_id: str, session_id: str = None, n: int = 3) -> List[str]:
        """
        Generates n suggestions for follow-up questions based on the conversation history.
        
        Parameters:
            key (str): The conversation key
            user_id (str): The user ID for agent context
            session_id (str, optional): The session ID for agent context
            n (int): Number of suggestions to generate (default: 3)
            
        Returns:
            List[str]: List of suggested follow-up questions
        """
        transcript = self.memory.get_transcript(key)
        if not transcript:
            return []

        # Summarize the conversation if it's too long
        summarized = self.memory.summarize_if_needed(transcript)
        logger.info(f"Generated conversation summary for suggestions, key={key}")
        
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