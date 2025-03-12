import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from app.convex_toolkit import ConvexToolkit
from app.config import GROQ_API_KEY
from agno.run.response import RunResponse
from agno.agent import Agent
from agno.models.groq import Groq
from pydantic import BaseModel
from fastapi import APIRouter
from agno.storage.agent.sqlite import SqliteAgentStorage
from app.utility import (
    load_prompt,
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


def get_or_create_agent(user_id: str, session_id: Optional[str] = None) -> Agent:
    print(f"[get_or_create_agent] Called for user_id={user_id}, session_id={session_id}")

    if user_id in agents:
        print(f"[get_or_create_agent] Found agent in memory cache for user_id={user_id}")
        return agents[user_id]

    print("[get_or_create_agent] No agent in memory, checking storage...")

    try:
        existing_sessions = agent_storage.get_all_sessions(user_id=user_id)
        if existing_sessions:
            latest_session = existing_sessions[0]
            session_id = latest_session.session_id
            print(f"[get_or_create_agent] Found session in storage: {session_id}")
        else:
            print("[get_or_create_agent] No stored session found, creating new one.")
    except Exception as e:
        print(f"[get_or_create_agent] Error retrieving agent from storage: {e}")

    session_id = session_id or str(uuid.uuid4())
    prompts = {p: load_prompt(p) for p in ['description', 'instructions']}

    print(f"[get_or_create_agent] Initializing new agent for user {user_id} with session {session_id}")
    agent = safe_operation(
        Agent,
        model=Groq(id="llama-3.3-70b-versatile", api_key=GROQ_API_KEY),
        tools=[convex_toolkit],
        user_id=user_id,
        description=prompts['description'],
        instructions=prompts['instructions'],
        session_id=session_id,
        storage=agent_storage,
    )

    if agent:
        print(f"[get_or_create_agent] Successfully created agent for user {user_id}")
        agents[user_id] = agent
        return agent
    else:
        raise Exception("[get_or_create_agent] Failed to create new agent")


def run_orchestrator(input_text: str, user_id: str, user_info: Optional[str] = None,
                     is_first_message: bool = False) -> str:
    try:
        print(f"[run_orchestrator] Running for user_id={user_id}, input_text='{input_text[:50]}...")
        agent = get_or_create_agent(user_id)

        enhanced_input = f"[User Info: {user_info}]\n\n{input_text}" if is_first_message and user_info else input_text
        print(f"[run_orchestrator] Sending input to agent: {enhanced_input[:100]}...")

        final_output = safe_operation(agent.run, enhanced_input, stream=False, add_to_memory=True)
        if final_output:
            response = final_output.get_content_as_string() or "[run_orchestrator] No response generated."
            print(f"[run_orchestrator] Response generated successfully: {response[:100]}...")
            return response
        else:
            return "[run_orchestrator] Agent could not generate a response."
    except Exception as e:
        print(f"[run_orchestrator] Error: {e}")
        return "[run_orchestrator] Something went wrong."


class ChatRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False


@router.post("/chat")
async def chat_with_agent(request: ChatRequest):
    try:
        print(f"[chat_with_agent] Received request from user_id={request.user_id}")

        if not validate_required_fields(request.dict(), ['user_id', 'query']):
            return {"response": "Invalid request parameters", "status": "error"}

        user_info = None
        if request.is_first_message:
            try:
                user_info = convex_toolkit.get_creator_by_id(request.user_id)
                print(f"[chat_with_agent] Retrieved user info: {user_info}")
            except Exception as e:
                print(f"[chat_with_agent] Error fetching user info: {e}")

        response = run_orchestrator(request.query, request.user_id, user_info, request.is_first_message)

        history_file = DATA_DIR / f"chat_history_{request.user_id}.json"
        history_entry = {"timestamp": get_timestamp(), "query": request.query, "response": response}

        try:
            history = safe_json_load(history_file) if history_file.exists() else {"messages": []}
            history["messages"].append(history_entry)
            safe_json_save(history, history_file)
            print(f"[chat_with_agent] Chat history saved to {history_file}")
        except Exception as e:
            print(f"[chat_with_agent] Error saving chat history: {e}")

        return {"response": response, "status": "success"}
    except Exception as e:
        print(f"[chat_with_agent] Error processing request: {e}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}