"""
Chat Agent System

Implements a chat agent that maintains conversation context and history,
fetches user information, and generates responses using the Agno framework
and Gemini model.

Side effects:
    - Interacts with Convex and Gemini APIs.
"""

import uuid
from typing import Dict, Optional, Any
import json

from agno.agent import Agent

from app.convex_toolkit import ConvexToolkit
from app.utility import load_prompts

from agno.models.google import Gemini
from app.agents.gemini_flash_utils import get_gemini_flash_client

from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION

# Initialize toolkit only
convex_toolkit = ConvexToolkit()

class ChatAgent:
    """
    Manages chat conversation memory, user context, and agent instantiation.

    Attributes:
        conversation_memory (Dict[str, str]): Stores chat transcripts by session/user.
        summarize_threshold (int): Max transcript length before summarization.

    Side effects:
        - Stores conversation history in memory.
    """
    def __init__(self):
        """
        Initializes conversation memory and summarization threshold.
        """
        self.conversation_memory: Dict[str, str] = {}
        self.summarize_threshold = 8000

    @staticmethod
    def get_user_info(user_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetches and parses user information from Convex.

        Parameters:
            user_id (str): The user's unique identifier.

        Returns:
            dict or None: User info dictionary if found, else None.

        Side effects:
            - Calls Convex API.

        Exceptions:
            - Handles and logs exceptions internally.
        """
        try:
            response = convex_toolkit.get_user_by_id(user_id)
            # Handle direct user object response (no wrapper)
            if isinstance(response, dict) and "email" in response:
                print(f"[get_user_info] Received direct user object")
                return response
            # Handle string response (JSON)
            if isinstance(response, str):
                try:
                    parsed = json.loads(response)
                    # Check for direct user object in parsed JSON
                    if isinstance(parsed, dict) and "email" in parsed:
                        print(f"[get_user_info] Parsed user object from JSON")
                        return parsed
                    # Check for wrapped response with success/data fields
                    if parsed.get("success") and parsed.get("data"):
                        print(f"[get_user_info] Found user data in wrapped response")
                        return parsed["data"]
                except json.JSONDecodeError:
                    print(f"[get_user_info] Failed to parse user info response: {response}")
                    return None
            # Handle dict with success/data fields
            elif isinstance(response, dict):
                if response.get("success") and response.get("data"):
                    print(f"[get_user_info] Found user data in dict response")
                    return response["data"]
            print(f"[get_user_info] Unrecognized response format: {response}")
            return None
        except Exception as e:
            print(f"[get_user_info] Error fetching user info: {e}")
            return None

    def _get_memory_key(self, user_id: str, session_id: str = None) -> str:
        """
        Computes a unique key for conversation memory.

        Parameters:
            user_id (str): User identifier.
            session_id (str, optional): Session identifier.

        Returns:
            str: Key for conversation memory.
        """
        return session_id or user_id

    def _append_to_conversation(self, key: str, speaker: str, message: str) -> None:
        """
        Appends a message to the conversation transcript.

        Parameters:
            key (str): Conversation memory key.
            speaker (str): "User" or "Assistant".
            message (str): Message content.

        Side effects:
            - Updates in-memory transcript.
        """
        transcript = self.conversation_memory.get(key, "")
        transcript += f"{speaker}: {message}\n"
        self.conversation_memory[key] = transcript

    def _summarize_if_needed(self, text: str) -> str:
        """
        Summarizes text if it exceeds the threshold.

        Parameters:
            text (str): Input text.

        Returns:
            str: Original or summarized text.

        Side effects:
            - Calls Gemini summarizer if needed.
        """
        if len(text) <= self.summarize_threshold:
            return text
        from app.agents.gemini_flash_utils import summarize_with_gemini_flash
        return summarize_with_gemini_flash(text)

    def _create_agent(self, user_id: str, session_id: Optional[str] = None, user_info: Optional[str] = None) -> Agent:
        """
        Instantiates a new Agno Agent with context and prompts.

        Parameters:
            user_id (str): User identifier.
            session_id (str, optional): Session identifier.
            user_info (str or dict, optional): User context.

        Returns:
            Agent: Configured Agno agent instance.

        Side effects:
            - Loads prompts and model clients.
        """
        session_id = session_id or str(uuid.uuid4())
        prompts = load_prompts(type="chat")
        context = {
            "user_id": user_id,
            "session_id": session_id
        }
        # Attach user_info as a string or dict for context if provided
        if user_info:
            try:
                context["user_info"] = json.loads(user_info) if isinstance(user_info, str) else user_info
            except Exception:
                context["user_info"] = user_info
        client = get_gemini_flash_client()
        agent = Agent(
            model=Gemini(id="gemini-2.0-flash", 
                vertexai=True, 
                project_id=GOOGLE_PROJECT_ID, 
                location=GOOGLE_LOCATION, 
                client=client
                ),
            user_id=user_id,
            description=prompts['description'],
            instructions=prompts['instructions'],
            session_id=session_id,
            debug_mode=True,
            add_context=True,
            add_state_in_messages=True,
            add_datetime_to_instructions=True,
            context=context
        )
        return agent

    def process_message(self, input_text: str, user_id: str, user_info: Optional[str] = None,
                       is_first_message: bool = False, session_id: Optional[str] = None) -> Dict:
        """
        Processes a user message and returns the assistant's response.

        Parameters:
            input_text (str): User's message.
            user_id (str): User identifier.
            user_info (str or dict, optional): User info for context.
            is_first_message (bool): Whether this is the session's first message.
            session_id (str, optional): Session identifier.

        Returns:
            dict: Response with keys 'response', 'status', 'session_id'.

        Side effects:
            - Updates conversation memory.
            - Calls agent and summarizer.

        Exceptions:
            - Handles agent errors internally.
        """
        agent = self._create_agent(user_id, session_id, user_info if is_first_message else None)
        mem_key = self._get_memory_key(user_id, session_id)

        def format_user_info():
            if not is_first_message:
                return input_text
            if not user_info:
                return f"[User Info: Not provided]\n\n{input_text}"
            try:
                parsed = json.loads(user_info) if isinstance(user_info, str) else user_info
                return f"[User Info: {json.dumps(parsed)}]\n\n{input_text}"
            except Exception:
                return f"[User Info: Error processing user data]\n\n{input_text}"

        user_message = self._summarize_if_needed(format_user_info())
        self._append_to_conversation(mem_key, "User", user_message)
        transcript = self.conversation_memory[mem_key]

        try:
            final_output = agent.run(
                message=transcript,
                stream=False,
                add_to_memory=False
            )
            response = final_output.get_content_as_string() if final_output else "[process_message] Agent could not generate a response."
        except Exception as run_error:
            response = f"[process_message] Error during agent run: {str(run_error)}"

        assistant_message = self._summarize_if_needed(response)
        self._append_to_conversation(mem_key, "Assistant", assistant_message)

        return {
            "response": response,
            "status": "success",
            "session_id": agent.session_id if agent else None
        }

# Create a singleton instance
chat_agent = ChatAgent() 