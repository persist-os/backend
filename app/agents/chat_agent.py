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
from agno.storage.agent.sqlite import SqliteAgentStorage
from pydantic import BaseModel

from app.convex_toolkit import ConvexToolkit
from app.utility import load_prompts, safe_json_load, safe_json_save, get_timestamp

from app.utility.google_credentials import get_credentials
from agno.models.google import Gemini
import os
from google import genai

# Setup paths
BASE_DIR = Path(__file__).parent.parent.parent
APP_DIR = BASE_DIR / "app"
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR = BASE_DIR / "data"
TMP_DIR = BASE_DIR / "tmp"

for directory in [OUTPUT_DIR, DATA_DIR, TMP_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Initialize storage and toolkit
agent_storage = SqliteAgentStorage(
    table_name="agent_sessions",
    db_file=str(DATA_DIR / "agents.db"),
    schema_version=1,
    auto_upgrade_schema=True
)
agent_storage.create()

convex_toolkit = ConvexToolkit()

class ChatResponse(BaseModel):
    chat_response: str
    suggestions: List[str]

class ChatAgent:
    def __init__(self):
        self.agents: Dict[str, Agent] = {}
        
    def get_agent(self, user_id: str, session_id: Optional[str] = None) -> Optional[Agent]:
        """Get an existing agent from memory or storage."""
        print(f"[get_agent] Looking for agent with user_id={user_id}, session_id={session_id}")

        # Check memory cache first
        if user_id in self.agents:
            print(f"[get_agent] Found agent in memory cache for user_id={user_id}")
            return self.agents[user_id]

        print("[get_agent] No agent in memory, checking storage...")

        try:
            existing_sessions = agent_storage.get_all_sessions(user_id=user_id)
            if existing_sessions:
                latest_session = existing_sessions[0]
                session_id = latest_session.session_id
                print(f"[get_agent] Found session in storage: {session_id}")
                return None  # Return None to indicate we found a session but need to create a new agent
            else:
                print("[get_agent] No stored session found")
                return None
        except Exception as e:
            print(f"[get_agent] Error retrieving agent from storage: {e}")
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

            credentials = get_credentials()
            client = genai.Client(
                vertexai=True,
                project=project,
                location=location,
                credentials=credentials
            )
            agent = Agent(
                model=Gemini(id="gemini-2.0-flash", vertexai=True, project_id=project, location=location,
                             client=client),
                user_id=user_id,
                description=prompts['description'],
                instructions=prompts['instructions'],
                session_id=session_id,
                storage=agent_storage,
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
        
        Args:
            input_text: The user's message
            user_id: The ID of the user
            user_info: Optional user information as a JSON string
            is_first_message: Whether this is the first message in the conversation
            session_id: Optional session ID
            
        Returns:
            Dict containing the response, status, and session_id
        """
        try:
            print(f"[process_message] Running for user_id={user_id}, session_id={session_id}, input_text='{input_text[:50]}...")
            agent = self.get_or_create_agent(user_id, session_id, user_info=user_info if is_first_message else None)

            # Enhance input with user info
            enhanced_input = input_text
            if is_first_message:
                if user_info:
                    try:
                        user_info_dict = json.loads(user_info) if isinstance(user_info, str) else user_info
                        
                        # Extract user profile data
                        name = user_info_dict.get("name", "")
                        email = user_info_dict.get("email", "")
                        
                        # Extract social accounts with different possible structures
                        social_accounts = []
                        
                        # Try standard socialAccounts field
                        if "socialAccounts" in user_info_dict:
                            social_accounts = [
                                {
                                    "platform": account.get("platform", ""),
                                    "username": account.get("username", ""),
                                    "followers": account.get("metadata", {}).get("followers", 0)
                                }
                                for account in user_info_dict.get("socialAccounts", [])
                            ]
                        # Try alternative social_accounts field
                        elif "social_accounts" in user_info_dict:
                            social_accounts = user_info_dict.get("social_accounts", [])
                            
                        simplified_user_info = {
                            "name": name,
                            "email": email,
                            "social_accounts": social_accounts
                        }
                        
                        print(f"[process_message] Parsed user info: {simplified_user_info}")
                        enhanced_input = f"[User Info: {json.dumps(simplified_user_info)}]\n\n{input_text}"
                    except Exception as e:
                        print(f"[process_message] Error processing user info: {e}")
                        enhanced_input = f"[User Info: Error processing user data]\n\n{input_text}"
                else:
                    enhanced_input = f"[User Info: Not provided]\n\n{input_text}"

            print(f"[process_message] Sending input to agent: {enhanced_input[:100]}...")

            # Run the agent
            try:
                final_output = agent.run(
                    message=enhanced_input,
                    stream=False,
                    add_to_memory=True
                )
                
                if final_output:
                    response = final_output.get_content_as_string() or "[process_message] No response generated."
                    print(f"[process_message] Response generated successfully: {response[:100]}...")
                else:
                    response = "[process_message] Agent could not generate a response."
            except Exception as run_error:
                print(f"[process_message] Error during agent run: {run_error}")
                response = f"[process_message] Error during agent run: {str(run_error)}"

            # Save chat history
            history_file = DATA_DIR / f"chat_history_{user_id}.json"
            history_entry = {"timestamp": get_timestamp(), "query": input_text, "response": response}

            try:
                history = safe_json_load(history_file) if history_file.exists() else {"messages": []}
                history["messages"].append(history_entry)
                safe_json_save(history, history_file)
                print(f"[process_message] Chat history saved to {history_file}")
            except Exception as e:
                print(f"[process_message] Error saving chat history: {e}")

            return {
                "response": response,
                "status": "success",
                "session_id": agent.session_id if agent else None
            }

        except Exception as e:
            print(f"[process_message] Error: {e}")
            return {
                "response": "Something went wrong. Please try again later.",
                "status": "error",
                "error": str(e)
            }

# Create a singleton instance
chat_agent = ChatAgent() 