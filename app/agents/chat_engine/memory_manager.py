from typing import Dict
from app.agents.gemini_flash_utils import summarize_with_gemini_flash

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