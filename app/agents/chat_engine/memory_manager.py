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

    async def append(self, key: str, speaker: str, message: str) -> Optional[str]:
        """
        Appends a speaker's message to the transcript under a given key.
        Also saves the message to Convex if a conversation exists or creates a new one.
        
        Args:
            key (str): The conversation key (user_id or session_id)
            speaker (str): The speaker identifier ("USER" or "AI")
            message (str): The message content
            
        Returns:
            Optional[str]: The conversation ID from Convex if a new one was created, None otherwise
        """
        # Update in-memory transcript
        transcript = self.memory.get(key, "")
        transcript += f"{speaker}: {message}\n"
        self.memory[key] = transcript
        
        # Track if we created a new conversation to return the ID
        created_conversation_id = None
        
        # Extract user_id from key (assuming key is either user_id or session_id)
        user_id = key
        
        # Format message for Convex
        formatted_message = {
            "role": speaker.lower(),
            "content": message,
            "timestamp": time.time()  # Add required timestamp field (float64)
        }
        
        try:
            # If conversation already exists in Convex, add message to it
            if key in self.convex_conversation_ids:
                try:
                    conversation_id = self.convex_conversation_ids[key]
                    logger.info(f"Adding message to existing conversation {conversation_id} for key {key}")
                    
                    result = await add_message_to_conversation(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        message=formatted_message
                    )
                    
                    # Always prioritize the Convex-returned conversation ID
                    if isinstance(result, dict) and result.get("success"):
                        data = result.get("data", {})
                        if isinstance(data, dict) and data.get("conversationId"):
                            returned_conversation_id = data.get("conversationId")
                            # Always update with the latest Convex conversation ID
                            if returned_conversation_id != conversation_id:
                                logger.warning(f"Updating conversation ID from {conversation_id} to Convex-returned ID: {returned_conversation_id}")
                                self.convex_conversation_ids[key] = returned_conversation_id
                            logger.info(f"Successfully added message to Convex conversation: {returned_conversation_id}")
                        else:
                            logger.info(f"Successfully added message to conversation (no ID in response): {result}")
                    elif isinstance(result, str):
                        # String response could be the message ID or confirmation
                        logger.info(f"Successfully added message, string response: {result}")
                    else:
                        logger.error(f"Failed to add message or unexpected response format: {result}")
                except Exception as e:
                    logger.error(f"Error adding message to existing conversation: {str(e)}")
            else:
                # Create new conversation with the first message
                logger.info(f"Creating new conversation for key {key}")
                
                # Create a new conversation with more robust error handling
                try:
                    # Log the creation attempt
                    logger.info(f"Attempting to create conversation for key {key} with message: {formatted_message}")
                    
                    result = await create_conversation(
                        user_id=user_id,
                        title=f"Conversation {key}",  # Default title
                        messages=[formatted_message]
                    )
                    
                    # Print the raw result for debugging
                    print(f"Raw create_conversation result: {result!r}")
                    
                    # Extract the Convex-generated conversation ID
                    conversation_id = None
                    
                    # Handle string response (direct conversation ID)
                    if isinstance(result, str):
                        conversation_id = result
                    # Otherwise, check if it's a dict with the expected structure
                    elif isinstance(result, dict) and result.get("success"):
                        data = result.get("data")
                        # Check if data itself is the string ID
                        if isinstance(data, str):
                            conversation_id = data
                        # If data is a dict with an id field (original expected format)
                        elif isinstance(data, dict) and data.get("id"):
                            conversation_id = data.get("id")
                    
                    if conversation_id:
                        self.convex_conversation_ids[key] = conversation_id
                        created_conversation_id = conversation_id
                        logger.info(f"Created new conversation with Convex-generated ID: {conversation_id} for key {key}")
                    else:
                        logger.error(f"Failed to extract conversation ID from Convex response: {result}")
                except Exception as e:
                    logger.error(f"Error creating conversation in Convex: {str(e)}")
        except Exception as e:
            logger.error(f"Error persisting message to Convex: {str(e)}")
            # Continue execution - in-memory transcript is still updated
            
        # Return the conversation ID if we created a new one
        return created_conversation_id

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
