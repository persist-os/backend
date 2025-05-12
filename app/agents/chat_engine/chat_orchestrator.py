"""
Chat Orchestrator System

Coordinates chat memory, user info, and agent generation
to process messages and maintain conversation state.

Side effects:
    - Interacts with Convex and Gemini APIs.
"""
import json
import logging
from typing import Optional, Dict, Any, List, Union

from .memory_manager import MemoryManager
from .user_info_fetcher import get_user_info, format_user_info
from .agent_factory import create_agent
from .suggestion_manager import SuggestionManager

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

    async def process_message(self, input_text: str, user_id: str,
                        user_info: Optional[str] = None,
                        is_first_message: bool = False,
                        session_id: Optional[str] = None,
                        include_suggestions: bool = True) -> Dict[str, Any]:
        """
        Handles the full message-processing pipeline.

        Parameters:
            input_text (str): User's message.
            user_id (str): User identifier.
            user_info (str or dict, optional): User context.
            is_first_message (bool): If it's the first message of the session.
            session_id (str, optional): Session identifier.
            include_suggestions (bool): Whether to include follow-up suggestions (default: True)

        Returns:
            dict: {
                'response': str,
                'status': str,
                'session_id': str,
                'suggestions': List[str] (optional)
            }

        Side effects:
            - Summarizes input/output if needed.
            - Calls Gemini via Agno.
            - Updates memory.
        """
        if is_first_message:
            try:
                print(f"[process_message] This is first message, fetching user_info for user_id={user_id}")
                user_info = await get_user_info(user_id)
                print(f"[process_message] Successfully fetched user info: {user_info!r}")
                
                # Validate that we have usable information
                if user_info is None or (isinstance(user_info, dict) and not any(user_info.values())):
                    print(f"[process_message] Warning: Fetched user_info is empty or invalid: {user_info!r}")
            except Exception as e:
                user_info = None
                print(f"[process_message] Error fetching user info: {str(e)}")
        else:
            print(f"[process_message] Not first message, skipping user_info fetch, using: {user_info!r}")

        agent = create_agent(user_id, session_id, user_info)
        mem_key = self.memory.get_key(user_id, session_id)

        # Persona section
        persona_section = ""
        persona = user_info.get("persona") if isinstance(user_info, dict) else None
        if persona:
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
                # Get current persona description - handle both direct and nested structures
                current_persona = persona.get('currentPersona', {})
                if isinstance(current_persona, str):
                    current_persona_desc = current_persona
                elif isinstance(current_persona, dict):
                    current_persona_desc = current_persona.get('description', 'N/A')
                else:
                    current_persona_desc = 'N/A'
                
                # Get future vision description - handle both direct and nested structures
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
        else:
            persona_section = "Persona: Not provided\n"

        # Format the user message with context information
        user_message = self.memory.summarize_if_needed(format_user_info(input_text, user_info, persona_section))
        
        # Store message in memory and potentially get a new session_id if this is first message
        new_session_id = await self.memory.append(mem_key, "User", user_message)
        
        # If this is the first message and we got a session ID from Convex, use it
        if new_session_id and is_first_message:
            logger.info(f"Received new session_id from Convex: {new_session_id}")
            session_id = new_session_id
            # Update the memory key with the new session ID
            mem_key = self.memory.get_key(user_id, session_id)
        
        transcript = self.memory.get_transcript(mem_key)

        try:
            final_output = agent.run(
                message=transcript,
                stream=False,
                add_to_memory=False
            )
            response = final_output.get_content_as_string() if final_output else "[process_message] Agent could not generate a response."
        except Exception as run_error:
            response = f"[process_message] Error during agent run: {str(run_error)}"

        assistant_message = self.memory.summarize_if_needed(response)
        await self.memory.append(mem_key, "Assistant", assistant_message)
        
        # Use the session_id returned by the agent, which may have been updated after Convex communication
        # or received from input if this wasn't the first message
        result = {
            "response": response,
            "status": "success",
            "session_id": session_id  # Use the original session_id or the one set during processing
        }

        # Add suggestions if requested
        if include_suggestions:
            suggestions = await self.suggestion_manager.get_conversation_suggestions(mem_key, user_id, session_id)
            if suggestions:
                result["suggestions"] = suggestions

        return result