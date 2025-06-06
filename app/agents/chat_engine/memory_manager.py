from typing import Dict, List, Optional, Any, Tuple
import asyncio
import time
from app.agents.gemini_flash_utils import get_gemini_flash_client, summarize_with_gemini_flash
from app.agents.chat_engine.agent_factory import create_agent
from app.convex_toolkit.api.chat_convex import create_conversation, add_message_to_conversation
from agno.utils.log import logger

class MemoryManager:
    """
    Stores and manages chat transcripts keyed by user or session.
    Handles appending, retrieving, and summarizing messages.
    Persists conversations to Convex database.
    """
    def __init__(self, summarize_threshold: int = 8000):
        """
        Initializes the memory store and sets summarization threshold.

        Parameters:
            summarize_threshold (int): Max token length before summarizing a message.
        """
        self.memory: Dict[str, str] = {}
        # Maps memory keys to convex conversation IDs
        self.convex_conversation_ids: Dict[str, str] = {}
        self.summarize_threshold = summarize_threshold
        self.client = get_gemini_flash_client()

    def get_key(self, user_id: str, session_id: str = None) -> str:
        """
        Returns a unique key for a conversation based on session or user ID.
        """
        return session_id or user_id
        
    async def clear(self, key: str) -> None:
        """
        Clears the conversation history for the given key.
        
        Args:
            key (str): The conversation key to clear
        """
        logger.info(f"Clearing conversation history for key: {key}")
        if key in self.memory:
            del self.memory[key]
        if key in self.convex_conversation_ids:
            del self.convex_conversation_ids[key]

    async def append(self, key: str, speaker: str, message: str, user_id: str) -> Optional[str]:
        """
        Appends a speaker's message to the transcript under a given key.
        Note: Convex integration is now handled at the ChatOrchestrator level.
        
        Args:
            key (str): The conversation key (user_id or session_id)
            speaker (str): The speaker identifier ("USER" or "AI")
            message (str): The message content
            user_id (str): The actual user ID (kept for compatibility)
            
        Returns:
            Optional[str]: Always returns None since Convex is handled elsewhere
        """
        # Update in-memory transcript
        transcript = self.memory.get(key, "")
        new_entry = f"{speaker}: {message}\n"
        self.memory[key] = transcript + new_entry
        
        # Log for debugging
        logger.info(f"[MemoryManager] Added {speaker} message to key {key}: {message[:100]}...")
        
        # Convex integration is now handled in ChatOrchestrator
        return None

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
