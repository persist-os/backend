import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, List
import json

from app.convex_toolkit import ConvexToolkit

from app.config import GROQ_API_KEY, OPENAI_API_KEY
from agno.run.response import RunResponse
from agno.agent import Agent
from agno.models.groq import Groq
from agno.models.openai import OpenAIChat
from pydantic import BaseModel
from fastapi import APIRouter
from agno.storage.agent.sqlite import SqliteAgentStorage
from app.utility import (
    load_prompts,
    safe_json_load,
    safe_json_save,
    validate_required_fields,
    safe_operation,
    get_timestamp,
)

# ************* Setup Paths *************
BASE_DIR = Path(__file__).parent.parent.parent
APP_DIR = BASE_DIR / "app"
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR = BASE_DIR / "data"
TMP_DIR = BASE_DIR / "tmp"

for directory in [OUTPUT_DIR, DATA_DIR, TMP_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# ************* Agent Storage & Memory Configuration *************
agent_storage = SqliteAgentStorage(
    table_name="agent_sessions",
    db_file=str(DATA_DIR / "agents.db"),
    schema_version=1,
    auto_upgrade_schema=True
)

agent_storage.create()

agents: Dict[str, Agent] = {}
convex_toolkit = ConvexToolkit()
router = APIRouter()

class ChatResponse(BaseModel):
    chat_response: str
    suggestions: List[str]

def get_agent(user_id: str, session_id: Optional[str] = None) -> Optional[Agent]:
    """Get an existing agent from memory or storage."""
    print(f"[get_agent] Looking for agent with user_id={user_id}, session_id={session_id}")

    # Check memory cache first
    if user_id in agents:
        print(f"[get_agent] Found agent in memory cache for user_id={user_id}")
        return agents[user_id]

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

def create_agent(user_id: str, session_id: Optional[str] = None, user_info: Optional[str] = None) -> Agent:
    """Create a new agent with the given user_id and session_id."""
    print(f"[create_agent] Creating new agent for user_id={user_id}, session_id={session_id}")
    
    session_id = session_id or str(uuid.uuid4())
    prompts = load_prompts(type="chat")

    # Process user info for context
    context = {
        "user_id": user_id,  # Always include user_id in context
        "session_id": session_id  # Include session_id in context
    }
    
    if user_info and isinstance(user_info, str):
        try:
            # If user_info is a JSON string, parse it once and keep it simple
            user_info_dict = json.loads(user_info)
            # Extract only necessary fields to avoid deep nesting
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
            # If not JSON, keep it as is but truncate if too long
            context["info"] = user_info[:500] if len(user_info) > 500 else user_info

    try:
        agent = Agent(
            model=OpenAIChat(
                id="gpt-4o",
                api_key=OPENAI_API_KEY),
            tools=[convex_toolkit],
            response_model=ChatResponse,
            structured_outputs=True,
            parse_response=True,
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
            agents[user_id] = agent
            return agent
        else:
            raise Exception("[create_agent] Failed to create new agent")
    except Exception as e:
        print(f"[create_agent] Error creating agent: {e}")
        raise

def get_or_create_agent(user_id: str, session_id: Optional[str] = None, user_info: Optional[str] = None) -> Agent:
    """Get an existing agent or create a new one if none exists."""
    print(f"[get_or_create_agent] Called for user_id={user_id}, session_id={session_id}")

    # Try to get existing agent
    existing_agent = get_agent(user_id, session_id)
    if existing_agent:
        return existing_agent

    # If no existing agent, create a new one
    return create_agent(user_id, session_id, user_info)


def run_orchestrator(input_text: str, user_id: str, user_info: Optional[str] = None,
                     is_first_message: bool = False, session_id: Optional[str] = None) -> str:
    try:
        print(f"[run_orchestrator] Running for user_id={user_id}, session_id={session_id}, input_text='{input_text[:50]}...")
        agent = get_or_create_agent(user_id, session_id, user_info=user_info if is_first_message else None)

        # Only include user info in the message if it's not already in the context
        enhanced_input = input_text
        if is_first_message and user_info and not agent.context:
            try:
                user_info_dict = json.loads(user_info)
                simplified_user_info = {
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
                }
                enhanced_input = f"[User Info: {json.dumps(simplified_user_info)}]\n\n{input_text}"
            except json.JSONDecodeError:
                enhanced_input = f"[User Info: {user_info[:500]}]\n\n{input_text}"

        print(f"[run_orchestrator] Sending input to agent: {enhanced_input[:100]}...")

        # Run the agent directly without safe_operation wrapper
        try:
            final_output = agent.run(
                message=enhanced_input,
                stream=False,
                add_to_memory=True
            )
            
            if final_output:
                response = final_output.get_content_as_string() or "[run_orchestrator] No response generated."
                print(f"[run_orchestrator] Response generated successfully: {response[:100]}...")
                return response
            else:
                return "[run_orchestrator] Agent could not generate a response."
        except Exception as run_error:
            print(f"[run_orchestrator] Error during agent run: {run_error}")
            return f"[run_orchestrator] Error during agent run: {str(run_error)}"
            
    except Exception as e:
        print(f"[run_orchestrator] Error: {e}")
        return f"[run_orchestrator] Something went wrong: {str(e)}"


class ChatRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False
    session_id: Optional[str] = None

    def validate(self):
        if self.is_first_message and self.session_id is not None:
            raise ValueError("session_id must be None for first messages")
        if not self.is_first_message and self.session_id is None:
            raise ValueError("session_id is required for non-first messages")
        return True

@router.post("/chat")
async def chat_with_agent(request: ChatRequest):
    try:
        print(f"[chat_with_agent] Received request from user_id={request.user_id}, session_id={request.session_id}")

        if not validate_required_fields(request.dict(), ['user_id', 'query']):
            return {"response": "Invalid request parameters", "status": "error"}

        # Validate session_id rules
        try:
            request.validate()
        except ValueError as e:
            return {"response": str(e), "status": "error"}

        user_info = None
        if request.is_first_message:
            try:
                user_info = convex_toolkit.get_creator_by_id(request.user_id)
                print(f"[chat_with_agent] Retrieved user info: {user_info}")
            except Exception as e:
                print(f"[chat_with_agent] Error fetching user info: {e}")

        response = run_orchestrator(request.query, request.user_id, user_info, request.is_first_message, request.session_id)

        history_file = DATA_DIR / f"chat_history_{request.user_id}.json"
        history_entry = {"timestamp": get_timestamp(), "query": request.query, "response": response}

        try:
            history = safe_json_load(history_file) if history_file.exists() else {"messages": []}
            history["messages"].append(history_entry)
            safe_json_save(history, history_file)
            print(f"[chat_with_agent] Chat history saved to {history_file}")
        except Exception as e:
            print(f"[chat_with_agent] Error saving chat history: {e}")

        # Get the session_id from the agent
        agent = get_or_create_agent(request.user_id, request.session_id)
        session_id = agent.session_id if agent else None

        return {
            "response": response, 
            "status": "success",
            "session_id": session_id
        }
    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}