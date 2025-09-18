"""
Chat Orchestrator System

Coordinates chat memory, user info, and agent generation
to process messages and maintain conversation state.

Side effects:
    - Interacts with Convex and Gemini APIs.
"""
import logging
import time
from typing import Optional, Dict, Any

from app.agents.chat_engine.chat_utilities.memory_manager import MemoryManager
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona, format_user_info
from app.agents.agent_factory import create_agent
from app.agents.chat_engine.chat_utilities.suggestion_manager import SuggestionManager
from app.agents.chat_engine.chat_utilities.conversation_title_agent import ConversationTitleAgent
from app.convex_toolkit.api.chat_convex import create_conversation, add_message_to_conversation

logger = logging.getLogger(__name__)


class ChatOrchestrator:
    """
    Coordinates memory management, agent setup, and message processing for a chat session.

    Attributes:
        memory (MemoryManager): Stores and summarizes conversation history.
    """
    def __init__(self):
        self.memory = MemoryManager()
        self.suggestion_manager = SuggestionManager(self.memory)
        self.title_agent = ConversationTitleAgent()

    def extract_title_from_query(self, query: str, max_length: int = 50) -> str:
        """Generate a conversation title from the first user query"""
        if len(query) <= max_length:
            return query
        return query[:max_length-3] + "..."

    def _extract_user_question(self, input_text: str) -> str:
        """Extracts the user question from a formatted string."""
        if "User question:" in input_text:
            parts = input_text.split("User question:")
            if len(parts) > 1 and parts[-1].strip():
                return parts[-1].strip()
        return input_text

    def _prepend_notepad_content(self, user_message: str, notepad_context: Optional[Dict[str, Any]]) -> str:
        """
        Prepends notepad content to the user message to ensure AI model sees it explicitly.
        
        Args:
            user_message: The original user message
            notepad_context: Optional notepad context containing title and content
            
        Returns:
            Enhanced user message with notepad content prepended
        """
        if not notepad_context or not notepad_context.get('content'):
            return user_message
        
        notepad_title = notepad_context.get('title', 'Untitled Note')
        notepad_content = notepad_context.get('content', '')
        
        # Create enhanced message with notepad content
        enhanced_message = f"""[CURRENT NOTEPAD CONTENT]
Title: {notepad_title}
Content: {notepad_content}
[END NOTEPAD CONTENT]

User message: {user_message}"""
        
        print(f"[ChatOrchestrator] 📝 NOTEPAD CONTENT PREPENDED TO MESSAGE:")
        print(f"  - Notepad title: {notepad_title}")
        print(f"  - Notepad content length: {len(notepad_content)}")
        print(f"  - Enhanced message length: {len(enhanced_message)}")
        print(f"  - Enhanced message preview: {enhanced_message[:200]}...")
        
        return enhanced_message

    async def process_message(self, input_text: str, user_id: str,
                        user_info: Optional[str] = None,
                        is_first_message: bool = False,
                        session_id: Optional[str] = None,
                        include_suggestions: bool = True,
                        use_vector_search: bool = True,
                        notepad_context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Handles the full message-processing pipeline with proper Convex integration.

        Parameters:
            input_text (str): User's message.
            user_id (str): User identifier.
            user_info (str or dict, optional): User context.
            is_first_message (bool): If it's the first message of the session.
            session_id (str, optional): Session identifier (conversation ID for continuing chats).
            include_suggestions (bool): Whether to include follow-up suggestions (default: True)
            use_vector_search (bool): Whether to use vector search for context (default: True)
            notepad_context (dict, optional): Current notepad content and title for context

        Returns:
            dict: {
                'response': str,
                'status': str,
                'session_id': str,
                'user_message': str,  # Cleaned user message for UI display
                'suggestions': List[str] (optional)
            }

        Side effects:
            - Creates/updates conversations in Convex
            - Summarizes input/output if needed.
            - Calls Gemini via Agno.
            - Updates memory.
        """
        user_question = self._extract_user_question(input_text)
        try:
            if is_first_message:
                # Fetch user info for first messages if not already provided and search is enabled
                if user_info is None and use_vector_search:
                    try:
                        user_info = await get_user_info_and_persona(user_id)
                    except Exception as e:
                        user_info = None
                elif not use_vector_search:
                    user_info = None # Explicitly clear user_info if search is disabled
                
                # Generate AI response first
                agent = create_agent(user_id, None, user_info, "chat", notepad_context)
                mem_key = self.memory.get_key(user_id, None)
                
                # Format user message with context for the agent (but don't save this to database)
                user_message_for_agent = format_user_info(input_text, user_info)
                
                # Prepend notepad content to user message if available
                enhanced_user_message = self._prepend_notepad_content(user_message_for_agent, notepad_context)
                
                # Get conversation context for agent
                conversation_context = f"User: {enhanced_user_message}"
                
                # Generate AI response
                final_output = agent.run(
                    input=conversation_context,
                    stream=False,
                    add_to_memory=False
                )
                ai_response = final_output.get_content_as_string() if final_output else "I apologize, but I couldn't generate a response. Please try again."
                
                # Create conversation in Convex with BOTH user and AI messages
                # Store raw user message in content, context in separate field
                title = self.title_agent.generate_title(user_question, ai_response, user_id, user_info)
                current_timestamp = int(time.time() * 1000)
                
                # Store raw user message in content, assembled context separately
                messages = [
                    {
                        "content": user_question,  # Raw user message only
                        "context": user_message_for_agent,  # Assembled context with user info
                        "role": "user",
                        "timestamp": current_timestamp
                    },
                    {
                        "content": ai_response,
                        "role": "assistant",
                        "timestamp": current_timestamp + 1  # Slight offset for ordering
                    }
                ]
                
                convex_result = await create_conversation(user_id, title, messages)
                
                # Extract conversation ID from Convex response
                conversation_id = None
                if convex_result and isinstance(convex_result, dict):
                    if convex_result.get("success") and convex_result.get("data"):
                        conversation_id = convex_result["data"]
                    elif "conversationId" in convex_result:
                        conversation_id = convex_result["conversationId"]
                    elif "_id" in convex_result:
                        conversation_id = convex_result["_id"]
                
                if not conversation_id:
                    logger.error(f"Failed to get conversation ID from Convex response: {convex_result}")
                    return {
                        "response": "Sorry, I encountered an error creating the conversation. Please try again.",
                        "status": "error",
                        "session_id": None
                    }
                
                # Update memory with the conversation (use context for AI, raw for storage)
                await self.memory.append(mem_key, "User", input_text, user_id)
                await self.memory.append(mem_key, "Assistant", ai_response, user_id)
                
                # Store conversation mapping
                self.memory.convex_conversation_ids[mem_key] = conversation_id
                
                result = {
                    "response": ai_response,
                    "status": "success", 
                    "session_id": conversation_id,  # Return REAL Convex conversation ID
                    "user_message": user_question  # Echo back cleaned user message for UI
                }
                
            else:
                if not session_id:
                    return {
                        "response": "Session ID is required for subsequent messages.",
                        "status": "error",
                        "session_id": None
                    }
                
                # CRITICAL FIX: Load conversation history from Convex before processing
                mem_key = self.memory.get_key(user_id, session_id)
                
                # Check if conversation history is already loaded in memory
                existing_transcript = self.memory.get_transcript(mem_key)
                if not existing_transcript:
                    logger.info(f"[ChatOrchestrator] No conversation history in memory for session {session_id}, loading from Convex...")
                    
                    # Load conversation history from Convex
                    history_loaded = await self.memory.load_conversation_history(user_id, session_id)
                    
                    if not history_loaded:
                        logger.error(f"[ChatOrchestrator] Failed to load conversation history for session {session_id}")
                        return {
                            "response": "I couldn't load our conversation history. Please try again or start a new conversation.",
                            "status": "error",
                            "session_id": session_id
                        }
                    
                    logger.info(f"[ChatOrchestrator] Successfully loaded conversation history for session {session_id}")
                else:
                    logger.info(f"[ChatOrchestrator] Conversation history already loaded in memory for session {session_id}")
                
                # Add user message to existing conversation
                current_timestamp = int(time.time() * 1000)
                
                # Store raw user message in content, assembled context separately
                user_message_obj = {
                    "content": user_question,  # Raw user message only
                    "context": format_user_info(input_text, user_info),  # Assembled context with user info
                    "role": "user",
                    "timestamp": current_timestamp
                }
                
                add_user_result = await add_message_to_conversation(user_id, session_id, user_message_obj)
                
                # Update memory with user message (use context for AI, raw for storage)
                await self.memory.append(mem_key, "User", input_text, user_id)
                
                # Get conversation transcript for context - this now includes loaded history
                transcript = self.memory.get_transcript(mem_key)
                
                if not transcript:
                    logger.error(f"[ChatOrchestrator] No transcript available even after loading history")
                    return {
                        "response": "I couldn't access our conversation history. Please try again.",
                        "status": "error",
                        "session_id": session_id
                    }
                
                # Prepend notepad content to transcript if available
                enhanced_transcript = self._prepend_notepad_content(transcript, notepad_context)
                
                logger.info(f"[ChatOrchestrator] Using transcript with {len(enhanced_transcript)} characters for LLM context")
                logger.debug(f"[ChatOrchestrator] Enhanced transcript preview: {enhanced_transcript[:200]}...")
                
                # Generate AI response using full conversation context
                agent = create_agent(user_id, session_id, user_info, "chat", notepad_context)
                final_output = agent.run(
                    input=enhanced_transcript,
                    stream=False,
                    add_to_memory=False
                )
                ai_response = final_output.get_content_as_string() if final_output else "I apologize, but I couldn't generate a response. Please try again."
                
                # Add AI response to Convex
                ai_message_obj = {
                    "content": ai_response,
                    "role": "assistant",
                    "timestamp": current_timestamp + 1
                }
                
                add_ai_result = await add_message_to_conversation(user_id, session_id, ai_message_obj)
                
                # Update memory with AI response
                await self.memory.append(mem_key, "Assistant", ai_response, user_id)
                
                result = {
                    "response": ai_response,
                    "status": "success",
                    "session_id": session_id,  # Echo back the SAME conversation ID
                    "user_message": user_question  # Echo back cleaned user message for UI
                }
            
            # Add suggestions if requested
            if include_suggestions:
                # For continuing conversations, pass the loaded conversation history to suggestions
                conversation_history = None
                if not is_first_message and session_id:
                    # Convert transcript to conversation history format for suggestions
                    transcript = self.memory.get_transcript(self.memory.get_key(user_id, session_id))
                    if transcript:
                        conversation_history = []
                        lines = transcript.strip().split('\n')
                        for line in lines:
                            if line.startswith('User: '):
                                conversation_history.append({"role": "user", "content": line[6:]})
                            elif line.startswith('Assistant: '):
                                conversation_history.append({"role": "assistant", "content": line[11:]})
                        
                        logger.info(f"[ChatOrchestrator] Prepared {len(conversation_history)} messages for suggestions")
                
                suggestions = await self.suggestion_manager.get_conversation_suggestions(
                    mem_key if 'mem_key' in locals() else self.memory.get_key(user_id, session_id), 
                    user_id, 
                    session_id or result.get("session_id"),
                    conversation_history=conversation_history
                )
                if suggestions:
                    result["suggestions"] = suggestions
            
            return result
            
        except Exception as e:
            logger.error(f"Error in process_message: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                "response": f"Sorry, I encountered an error: {str(e)}",
                "status": "error",
                "session_id": session_id
            }

    def _format_persona_section(self, user_info: Optional[Dict[str, Any]]) -> str:
        """Format persona information into a readable section"""
        if not user_info or not isinstance(user_info, dict):
            return "Persona: Not provided\n"
            
        persona = user_info.get("persona")
        if not persona:
            return "Persona: Not provided\n"
            
        if isinstance(persona, list):
            persona_section = "Personas:\n"
            for idx, p in enumerate(persona, 1):
                persona_section += (
                    f"  Persona {idx}:\n"
                    f"    Name: {p.get('name', 'N/A')}\n"
                    f"    User ID: {p.get('userId', 'N/A')}\n"
                    f"    Current Persona: {p.get('currentPersona', {}).get('description', 'N/A')}\n"
                    f"    Future Vision: {p.get('futureVision', {}).get('description', 'N/A')}\n"
                )
        elif isinstance(persona, dict):
            # Get current persona description
            current_persona = persona.get('currentPersona', {})
            if isinstance(current_persona, str):
                current_persona_desc = current_persona
            elif isinstance(current_persona, dict):
                current_persona_desc = current_persona.get('description', 'N/A')
            else:
                current_persona_desc = 'N/A'
            
            # Get future vision description
            future_vision = persona.get('futureVision', {})
            if isinstance(future_vision, str):
                future_vision_desc = future_vision
            elif isinstance(future_vision, dict):
                future_vision_desc = future_vision.get('description', 'N/A')
            else:
                future_vision_desc = 'N/A'
            
            persona_section = (
                "Persona:\n"
                f"  Name: {persona.get('name', 'N/A')}\n"
                f"  User ID: {persona.get('userId', 'N/A')}\n"
                f"  Current Persona: {current_persona_desc}\n"
                f"  Future Vision: {future_vision_desc}\n"
            )
        else:
            persona_section = f"Persona: {str(persona)}\n"
            
        return persona_section