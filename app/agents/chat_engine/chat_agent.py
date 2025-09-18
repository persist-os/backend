"""
Main Chat Agent Implementation

Handles the core chat processing logic using the agent factory.
This is the main chat agent that processes user messages and generates responses.
"""
import json
from typing import Dict, Any, Optional
from app.agents.agent_factory import create_agent
from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
from app.agents.chat_engine.chat_utilities.conversation_title_agent import ConversationTitleAgent
from app.convex_toolkit.api.chat_convex import (
    create_conversation, add_message_to_conversation
)
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona, format_user_info
from app.utils.runoutput_utils import extract_content_from_runoutput, process_agent_result_with_fallback
import logging

logger = logging.getLogger(__name__)


class ChatAgent:
    """Main chat agent for processing user messages and generating responses."""
    
    def __init__(self):
        self.memory = MemoryManager()
        self.suggestion_manager = SuggestionManager(self.memory)
        self.title_agent = ConversationTitleAgent()
    
    async def process_message(
        self,
        input_text: str,
        user_id: str,
        is_first_message: bool = True,
        session_id: Optional[str] = None,
        user_info: Optional[str] = None,
        use_vector_search: bool = True,
        notepad_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Process a user message and generate a response.
        
        Args:
            input_text: The user's message
            user_id: The user ID
            is_first_message: Whether this is the first message in the conversation
            session_id: Optional session/conversation ID
            user_info: Optional user context information
            use_vector_search: Whether to use vector search for context
            notepad_context: Optional notepad context
            
        Returns:
            Dictionary containing response and metadata
        """
        try:
            logger.info(f"[ChatAgent] Processing message for user {user_id}, session {session_id}")
            
            # Get memory key for this conversation
            memory_key = self.memory.get_key(user_id, session_id)
            
            # Load conversation history if session_id provided and this isn't the first message
            if session_id and not is_first_message:
                await self.memory.load_conversation_history(user_id, session_id)
            
            # Get or enhance user info if not provided
            if not user_info and use_vector_search:
                try:
                    user_data = await get_user_info_and_persona(user_id)
                    if user_data:
                        # Format the user info for the agent context
                        user_info = format_user_info("", user_data)
                    else:
                        user_info = ""
                except Exception as e:
                    logger.warning(f"[ChatAgent] Failed to fetch user info: {str(e)}")
                    user_info = ""
            
            # Create agent with context
            agent = create_agent(
                user_id=user_id,
                session_id=session_id,
                user_info=user_info,
                agent_type="chat",
                notepad_context=notepad_context
            )
            
            # Add user message to memory
            await self.memory.append(memory_key, "User", input_text, user_id)
            
            # Get conversation history for context
            conversation_history = self.memory.get_transcript(memory_key)
            
            # Prepare the full context for the agent
            agent_input = self._prepare_agent_input(
                input_text, conversation_history, user_info, notepad_context
            )
            
            # Generate response using the agent
            response = agent.run(
                input=agent_input,
                stream=False,
                add_to_memory=False
            )
            
            # Extract response content
            response_content = extract_content_from_runoutput(
                response, 
                fallback_content="I'm here to help! What would you like to discuss?"
            )
            
            # Add AI response to memory
            await self.memory.append(memory_key, "Assistant", response_content, user_id)
            
            # Generate conversation title if this is the first message
            conversation_title = None
            if is_first_message:
                conversation_title = self.title_agent.generate_title(
                    input_text, response_content, user_id, user_info
                )
            
            # Handle conversation persistence
            final_session_id = await self._handle_conversation_persistence(
                user_id, session_id, is_first_message, input_text, 
                response_content, conversation_title
            )
            
            # Generate conversation suggestions
            suggestions = await self._generate_suggestions(
                memory_key, user_id, final_session_id
            )
            
            # Prepare final response
            result = {
                "response": response_content,
                "status": "success",
                "session_id": final_session_id,
                "metadata": {
                    "is_first_message": is_first_message,
                    "used_vector_search": use_vector_search,
                    "has_notepad_context": bool(notepad_context),
                    "conversation_title": conversation_title
                }
            }
            
            if suggestions:
                result["suggestions"] = suggestions
            
            logger.info(f"[ChatAgent] Successfully processed message for user {user_id}")
            return result
            
        except Exception as e:
            logger.error(f"[ChatAgent] Error processing message: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                "response": "I apologize, but I encountered an error processing your message. Please try again.",
                "status": "error",
                "session_id": session_id,
                "metadata": {"error": str(e)}
            }
    
    def _prepare_agent_input(
        self, 
        input_text: str, 
        conversation_history: str, 
        user_info: Optional[str], 
        notepad_context: Optional[Dict[str, Any]]
    ) -> str:
        """Prepare the input for the agent with full context."""
        context_parts = []
        
        if conversation_history:
            context_parts.append(f"Conversation History:\n{conversation_history}")
        
        if user_info:
            context_parts.append(f"User Context:\n{user_info}")
        
        if notepad_context:
            context_parts.append(f"Current Notepad - {notepad_context.get('title', 'Untitled')}:\n{notepad_context.get('content', '')}")
        
        if context_parts:
            return "\n\n".join(context_parts) + f"\n\nUser: {input_text}"
        else:
            return f"User: {input_text}"
    
    async def _handle_conversation_persistence(
        self,
        user_id: str,
        session_id: Optional[str],
        is_first_message: bool,
        user_message: str,
        ai_response: str,
        conversation_title: Optional[str]
    ) -> str:
        """Handle saving the conversation to Convex."""
        try:
            if is_first_message and not session_id:
                # Create new conversation
                conversation_result = await create_conversation(
                    user_id=user_id,
                    title=conversation_title or "New Conversation",
                    messages=[
                        {"role": "user", "content": user_message},
                        {"role": "assistant", "content": ai_response}
                    ]
                )
                if conversation_result.get("success"):
                    return conversation_result["conversation_id"]
                else:
                    logger.error(f"[ChatAgent] Failed to create conversation: {conversation_result.get('error')}")
                    return session_id
            
            elif session_id:
                # Add user message to existing conversation
                await add_message_to_conversation(
                    user_id=user_id,
                    conversation_id=session_id,
                    message={"role": "user", "content": user_message}
                )
                
                # Add AI response to existing conversation
                await add_message_to_conversation(
                    user_id=user_id,
                    conversation_id=session_id,
                    message={"role": "assistant", "content": ai_response}
                )
                
                # Note: Title updates would need a separate function if needed
                # For now, we'll skip title updates for existing conversations
                
                return session_id
            
            return session_id
            
        except Exception as e:
            logger.error(f"[ChatAgent] Error handling conversation persistence: {str(e)}")
            return session_id
    
    async def _generate_suggestions(
        self, 
        memory_key: str, 
        user_id: str, 
        session_id: Optional[str]
    ) -> Optional[list]:
        """Generate conversation suggestions."""
        try:
            suggestions = await self.suggestion_manager.get_conversation_suggestions(
                memory_key, user_id, session_id, n=3
            )
            return suggestions if suggestions else None
        except Exception as e:
            logger.error(f"[ChatAgent] Error generating suggestions: {str(e)}")
            return None


# Create singleton instance
chat_agent = ChatAgent()
