from typing import Dict, List
from app.agents.gemini_flash_utils import get_gemini_flash_client, summarize_with_gemini_flash
from app.agents.chat_engine.agent_factory import create_agent

class MemoryManager:
    """
    Stores and manages in-memory chat transcripts keyed by user or session.
    Handles appending, retrieving, and summarizing messages.
    """
    def __init__(self, summarize_threshold: int = 8000):
        """
        Initializes the memory store and sets summarization threshold.

        Parameters:
            summarize_threshold (int): Max token length before summarizing a message.
        """
        self.memory: Dict[str, str] = {}
        self.summarize_threshold = summarize_threshold
        self.client = get_gemini_flash_client()

    def get_key(self, user_id: str, session_id: str = None) -> str:
        """
        Returns a unique key for a conversation based on session or user ID.
        """
        return session_id or user_id

    def append(self, key: str, speaker: str, message: str) -> None:
        """
        Appends a speaker's message to the transcript under a given key.
        """
        transcript = self.memory.get(key, "")
        transcript += f"{speaker}: {message}\n"
        self.memory[key] = transcript

    def get_transcript(self, key: str) -> str:
        """
        Retrieves the full transcript associated with a key.
        """
        return self.memory.get(key, "")

    def summarize_if_needed(self, text: str) -> str:
        """
        Returns summarized text if it exceeds the threshold; otherwise returns it unchanged.
        """
        if len(text) <= self.summarize_threshold:
            return text
        return summarize_with_gemini_flash(text)

    def get_conversation_suggestions(self, key: str, user_id: str, session_id: str = None, n: int = 3) -> List[str]:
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
        transcript = self.get_transcript(key)
        if not transcript:
            return []

        # Summarize the conversation if it's too long
        summarized = self.summarize_if_needed(transcript)
        print(summarized)
        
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
                return suggestions[:n]
            return []
        except Exception as e:
            print(f"Error generating suggestions: {str(e)}")
            return []