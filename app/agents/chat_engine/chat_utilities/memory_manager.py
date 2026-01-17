from typing import Dict, Optional
from app.agents.gemini_flash_utils import get_gemini_flash_client, summarize_with_gemini_flash
from app.convex_toolkit.api.chat_convex import get_conversation_by_id
from app.services.context_cache_service import context_cache_service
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
        self._client = None  # Lazy initialization

    @property
    def client(self):
        """Lazily initialize the Gemini client."""
        if self._client is None:
            self._client = get_gemini_flash_client()
        return self._client

    def get_key(self, user_id: str, session_id: str = None) -> str:
        """
        Returns a unique key for a conversation based on session or user ID.
        Validates that the resolved key is a non-empty string.
        """
        key_candidate = session_id or user_id
        if not isinstance(key_candidate, str) or not key_candidate.strip():
            raise TypeError("memory key must be a non-empty string; check user_id/session_id inputs")
        return key_candidate.strip()

    async def load_conversation_history(self, user_id: str, conversation_id: str) -> bool:
        """
        Load conversation history with cache-first approach for optimal performance.
        
        Args:
            user_id (str): The user ID who owns the conversation
            conversation_id (str): The conversation ID to load
            
        Returns:
            bool: True if conversation was loaded successfully, False otherwise
        """
        try:
            logger.info(f"[MemoryManager] Loading conversation history for conversation {conversation_id}")
            
            # Check in-memory cache first
            mem_key = self.get_key(user_id, conversation_id)
            if mem_key in self.memory:
                logger.debug(f"[MemoryManager] Conversation already in memory - conv: {conversation_id}")
                return True
            
            # Try Redis cache with fallback to Convex
            async def _fetch_from_convex():
                """Fetch conversation from Convex (fallback function)"""
                conversation_result = await get_conversation_by_id(user_id, conversation_id)
                
                if not conversation_result.success:
                    logger.error(f"[MemoryManager] Failed to load conversation {conversation_id}: {conversation_result.error}")
                    return None
                
                return conversation_result.data if isinstance(conversation_result.data, dict) else None
            
            # Use cache-first approach
            conversation = await context_cache_service.get_conversation_cached(
                conversation_id, 
                fetch_func=_fetch_from_convex
            )
            
            if not conversation:
                logger.error(f"[MemoryManager] No conversation data found for {conversation_id}")
                return False
            
            messages = conversation.get("messages", [])
            if not messages:
                logger.warning(f"[MemoryManager] No messages found in conversation {conversation_id}")
                return True  # Empty conversation is valid
            
            # Clear existing memory for this conversation
            self.memory[mem_key] = ""
            
            # Load messages into memory transcript
            transcript_entries = []
            for msg in messages:
                role = msg.get("role", "")
                content = msg.get("content", "")
                context = msg.get("context", "")  # New context field for AI processing
                
                # Convert role to our format
                if role == "user":
                    speaker = "User"
                elif role == "assistant":
                    speaker = "Assistant"
                else:
                    speaker = role.capitalize()
                
                # For AI processing, use context if available (contains user info), otherwise use content
                # This ensures the AI has full context while keeping content clean for UI
                message_for_ai = context if context and role == "user" else content
                
                if message_for_ai:  # Only add non-empty messages
                    transcript_entries.append(f"{speaker}: {message_for_ai}")
            
            # Set the full transcript
            self.memory[mem_key] = "\n".join(transcript_entries) + "\n"
            
            # Store the conversation mapping
            self.convex_conversation_ids[mem_key] = conversation_id
            
            logger.info(f"[MemoryManager] Successfully loaded {len(messages)} messages from conversation {conversation_id}")
            logger.debug(f"[MemoryManager] Transcript length: {len(self.memory[mem_key])} chars")
            
            return True
            
        except Exception as e:
            logger.error(f"[MemoryManager] Exception loading conversation history: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        
    async def clear(self, key: str) -> None:
        """
        Clears the conversation history for the given key.
        
        Args:
            key (str): The conversation key to clear
        """
        if not isinstance(key, str) or not key.strip():
            raise TypeError("memory key must be a non-empty string")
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
        if not isinstance(key, str) or not key.strip():
            raise TypeError("memory key must be a non-empty string")
        # Update in-memory transcript
        transcript = self.memory.get(key, "")
        new_entry = f"{speaker}: {message}\n"
        self.memory[key] = transcript + new_entry
        
        # Log for debugging (metadata only for privacy)
        logger.info(f"[MemoryManager] Added {speaker} message to key {key}: length {len(message)} chars")
        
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
