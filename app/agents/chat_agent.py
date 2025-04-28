"""
Chat Agent System

This module implements a chat agent system that maintains conversation context and history
while providing personalized responses based on user information and previous interactions.
"""

import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, List
import json

import os
from dotenv import load_dotenv
# Load environment variables
load_dotenv()

project = os.getenv("GOOGLE_PROJECT_ID")
location = os.getenv("GOOGLE_LOCATION")

from agno.agent import Agent

from pydantic import BaseModel

from app.convex_toolkit import ConvexToolkit
from app.utility import load_prompts, safe_json_load, safe_json_save, get_timestamp

from agno.models.google import Gemini
from app.agents.gemini_flash_utils import get_gemini_flash_client

# All Gemini client usage should now use get_gemini_flash_client().

# Setup paths
BASE_DIR = Path(__file__).parent.parent.parent
APP_DIR = BASE_DIR / "app"
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR = BASE_DIR / "data"
TMP_DIR = BASE_DIR / "tmp"

for directory in [OUTPUT_DIR, DATA_DIR, TMP_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Initialize toolkit only
convex_toolkit = ConvexToolkit()

class ChatResponse(BaseModel):
    chat_response: str
    suggestions: List[str]

class ChatAgent:
    def __init__(self):
        self.agents: Dict[str, Agent] = {}
        # Store conversation memory per session_id or user_id
        self.conversation_memory: Dict[str, str] = {}
        # Threshold for summarizing long messages (characters)
        self.summarize_threshold = 8000

    def _get_memory_key(self, user_id: str, session_id: str = None):
        return session_id or user_id

    def _append_to_conversation(self, key: str, speaker: str, message: str):
        transcript = self.conversation_memory.get(key, "")
        transcript += f"{speaker}: {message}\n"
        self.conversation_memory[key] = transcript

    def _summarize_if_needed(self, text: str) -> str:
        if len(text) <= self.summarize_threshold:
            return text
        from app.agents.gemini_flash_utils import summarize_with_gemini_flash
        return summarize_with_gemini_flash(text)

        
    def get_agent(self, user_id: str, session_id: Optional[str] = None) -> Optional[Agent]:
        """Get an existing agent from memory or storage."""
        print(f"[get_agent] Looking for agent with user_id={user_id}, session_id={session_id}")

        # Check memory cache first
        if user_id in self.agents:
            print(f"[get_agent] Found agent in memory cache for user_id={user_id}")
            return self.agents[user_id]

        print("[get_agent] No agent in memory, skipping storage (in-memory only)...")
        return None

    def create_agent(self, user_id: str, session_id: Optional[str] = None, user_info: Optional[str] = None) -> Agent:
        """Create a new agent with the given user_id and session_id."""
        print(f"[create_agent] Creating new agent for user_id={user_id}, session_id={session_id}")
        
        session_id = session_id or str(uuid.uuid4())
        prompts = load_prompts(type="chat")

        # Process user info for context
        context = {
            "user_id": user_id,
            "session_id": session_id
        }
        
        if user_info and isinstance(user_info, str):
            try:
                user_info_dict = json.loads(user_info)
                context.update({
                    "name": user_info_dict.get("name", ""),
                    "email": user_info_dict.get("email", ""),
                    "social_accounts": [
                        {
                            "platform": account.get("platform", ""),
                            "username": account.get("username", ""),
                            "followers": account.get("metadata", {}).get("followers", 0)
                        }
                        for account in user_info_dict.get("socialAccounts", [])
                    ]
                })
            except json.JSONDecodeError:
                context["info"] = user_info[:500] if len(user_info) > 500 else user_info

        try:
            from app.agents.gemini_flash_utils import get_gemini_flash_client
            client = get_gemini_flash_client()
            agent = Agent(
                model=Gemini(id="gemini-2.0-flash", vertexai=True, project_id=project, location=location,
                             client=client),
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

            if agent:
                print(f"[create_agent] Successfully created agent for user {user_id}")
                self.agents[user_id] = agent
                return agent
            else:
                raise Exception("[create_agent] Failed to create new agent")
        except Exception as e:
            print(f"[create_agent] Error creating agent: {e}")
            raise

    def get_or_create_agent(self, user_id: str, session_id: Optional[str] = None, user_info: Optional[str] = None) -> Agent:
        """Get an existing agent or create a new one if none exists."""
        print(f"[get_or_create_agent] Called for user_id={user_id}, session_id={session_id}")

        existing_agent = self.get_agent(user_id, session_id)
        if existing_agent:
            return existing_agent

        return self.create_agent(user_id, session_id, user_info)

    def process_message(self, input_text: str, user_id: str, user_info: Optional[str] = None,
                       is_first_message: bool = False, session_id: Optional[str] = None) -> Dict:
        """
        Process a chat message and return the response.
        """
        agent = self.get_or_create_agent(user_id, session_id, user_info=user_info if is_first_message else None)
        mem_key = self._get_memory_key(user_id, session_id)

        # Fast user info formatting
        def format_user_info():
            if not is_first_message:
                return input_text
            if not user_info:
                return f"[User Info: Not provided]\n\n{input_text}"
            try:
                user_info_dict = json.loads(user_info) if isinstance(user_info, str) else user_info
                social_accounts = []
                if "socialAccounts" in user_info_dict:
                    social_accounts = [
                        {
                            "platform": a.get("platform", ""),
                            "username": a.get("username", ""),
                            "followers": a.get("metadata", {}).get("followers", 0)
                        }
                        for a in user_info_dict.get("socialAccounts", [])
                    ]
                elif "social_accounts" in user_info_dict:
                    social_accounts = user_info_dict.get("social_accounts", [])
                simplified = {
                    "name": user_info_dict.get("name", ""),
                    "email": user_info_dict.get("email", ""),
                    "social_accounts": social_accounts
                }
                return f"[User Info: {json.dumps(simplified)}]\n\n{input_text}"
            except Exception:
                return f"[User Info: Error processing user data]\n\n{input_text}"

        user_message = self._summarize_if_needed(format_user_info())
        self._append_to_conversation(mem_key, "User", user_message)
        transcript = self.conversation_memory[mem_key]

        # Run agent (single try/except for only the agent run)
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