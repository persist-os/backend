"""
Chat Orchestrator System

Coordinates chat memory, user info, and agent generation
to process messages and maintain conversation state.

Side effects:
    - Interacts with Convex and Gemini APIs.
"""
import json
from typing import Optional, Dict, Any, List

from .memory_manager import MemoryManager
from .user_info_fetcher import get_user_info
from .agent_factory import create_agent

class ChatOrchestrator:
    """
    Coordinates memory management, agent setup, and message processing for a chat session.

    Attributes:
        memory (MemoryManager): Stores and summarizes conversation history.
    """
    def __init__(self):
        self.memory = MemoryManager()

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
                user_info = await get_user_info(user_id)
            except Exception as e:
                user_info = None
                print(f"Error fetching user info: {str(e)}")

        agent = create_agent(user_id, session_id, user_info)
        mem_key = self.memory.get_key(user_id, session_id)

        def format_user_info():
            if not user_info:
                return input_text
            try:
                # User section
                user_section = ""
                user = user_info["user"] if isinstance(user_info, dict) and user_info.get("user") else None
                if user:
                    user_section = (
                        f"User Info:\n"
                        f"  Name: {user.get('name', 'N/A')}\n"
                        f"  Email: {user.get('email', 'N/A')}\n"
                        f"  User ID: {user.get('userId', 'N/A')}\n"
                    )
                else:
                    user_section = "User Info: Not provided\n"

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
                        persona_section = (
                            "Persona:\n"
                            f"  Name: {persona.get('name', 'N/A')}\n"
                            f"  User ID: {persona.get('userId', 'N/A')}\n"
                            f"  Current Persona: {persona.get('currentPersona', {}).get('description', 'N/A')}\n"
                            f"  Future Vision: {persona.get('futureVision', {}).get('description', 'N/A')}\n"
                        )
                    else:
                        persona_section = f"Persona: {str(persona)}\n"
                else:
                    persona_section = "Persona: Not provided\n"

                return f"[Context]\n{user_section}{persona_section}\n\n{input_text}"
            except Exception:
                return f"[User Info: Error processing user data]\n\n{input_text}"

        user_message = self.memory.summarize_if_needed(format_user_info())
        self.memory.append(mem_key, "User", user_message)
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
        self.memory.append(mem_key, "Assistant", assistant_message)

        result = {
            "response": response,
            "status": "success",
            "session_id": agent.session_id
        }

        # Add suggestions if requested
        if include_suggestions:
            suggestions = self.memory.get_conversation_suggestions(mem_key, user_id, session_id)
            if suggestions:
                result["suggestions"] = suggestions

        return result

    async def get_user_info(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Async: Fetches user information from Convex using the given user ID.

        Parameters:
            user_id (str): Unique user identifier.

        Returns:
            dict or None: Parsed user info if found, else None.
        """
        return await get_user_info(user_id)