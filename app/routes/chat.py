import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from app.convex_toolkit import ConvexToolkit
from app.config import GROQ_API_KEY
from agno.run.response import RunResponse
from agno.agent import Agent
from agno.models.groq import Groq
from agno.memory.agent import AgentMemory
from pydantic import BaseModel
from fastapi import APIRouter
import json
from agno.storage.agent.sqlite import SqliteAgentStorage
from app.utility import (
    load_prompt,
    safe_json_load,
    safe_json_save,
    validate_required_fields,
    safe_operation,
    get_timestamp,
    parse_datetime,
    transform_creator_data
)

# ************* Setup Paths *************
# Define the base directory (workspace root)
BASE_DIR = Path(__file__).parent.parent.parent
APP_DIR = BASE_DIR / "app"

# Define output and data directories
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR = BASE_DIR / "data"
TMP_DIR = BASE_DIR / "tmp"

# Create necessary directories
for directory in [OUTPUT_DIR, DATA_DIR, TMP_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# ************* Agent Storage & Memory Configuration *************
# Configure SQLite storage with proper paths and settings
agent_storage = SqliteAgentStorage(
    table_name="agent_sessions",
    db_file=str(DATA_DIR / "agents.db"),
    schema_version=1,
    auto_upgrade_schema=True  # Automatically handle schema updates
)

# Create the storage table if it doesn't exist
agent_storage.create()

# --- Memory Database Configuration ---
memory_db_path = DATA_DIR / "memory.db"
memory_db = f"sqlite:///{memory_db_path}"

# --- Orchestrator AI Agent ---
agents: Dict[str, Agent] = {}
convex_toolkit = ConvexToolkit()

router = APIRouter()


def get_or_create_agent(user_id: str, session_id: Optional[str] = None) -> Agent:
    """
    Gets an existing agent instance or creates a new one if it doesn't exist.
    First tries to load from storage, then from memory, then creates new if needed.
    
    Args:
        user_id (str): The ID of the user to get/create an agent for
        session_id (Optional[str]): Session ID to associate with the agent
        
    Returns:
        Agent: The agent instance for this user
    """
    print(f"\n=== Looking up or creating agent for user {user_id} ===")
    
    # First check in-memory cache
    if user_id in agents:
        cached_agent = agents[user_id]
        print(f"Found existing agent in memory cache - Session ID: {cached_agent.session_id}")
        return cached_agent

    print("No agent found in memory cache, checking storage...")

    # Load prompts using utility function
    required_prompts = ['description', 'instructions']
    prompts = {}
    for prompt_name in required_prompts:
        try:
            prompts[prompt_name] = load_prompt(prompt_name)
            print(f"Loaded prompt: {prompt_name}")
        except FileNotFoundError as e:
            print(f"Error: Required prompt file '{prompt_name}' not found in {APP_DIR}/prompts/")
            raise

    # Try to load from storage using session IDs
    try:
        # Get all sessions for this user
        existing_sessions = agent_storage.get_all_sessions(user_id=user_id)
        if existing_sessions:
            # Use the most recent session
            latest_session = existing_sessions[0]  # Sessions are ordered by created_at desc
            session_id = latest_session.session_id
            print(f"Found existing session in storage: {session_id}")

            # Create agent with existing session
            agent = safe_operation(
                Agent,
                model=Groq(
                    id="llama-3.3-70b-versatile",
                    api_key=GROQ_API_KEY
                ),
                tools=[convex_toolkit],
                user_id=user_id,
                description=prompts['description'],
                instructions=prompts['instructions'],
                session_id=session_id,
                storage=agent_storage,
                show_tool_calls=True,
                tool_call_limit=3,
                read_chat_history=True,
                read_tool_call_history=True,
                add_history_to_messages=True,
                num_history_responses=5,
                add_datetime_to_instructions=True,
                add_state_in_messages=True,
                session_state=latest_session.session_data.get("session_state", {}) if latest_session.session_data else {}
            )
            
            if agent:
                print("Initializing agent with existing state...")
                agent.initialize_agent()
                agents[user_id] = agent
                return agent
            else:
                print("Error: Failed to create agent with existing session")
                raise Exception("Failed to create agent with existing session")

    except Exception as e:
        print(f"Error checking storage: {e}")
        print("Will proceed with creating new agent")

    # If no existing agent found, create new one
    session_id = session_id or str(uuid.uuid4())
    print(f"Creating new agent with session {session_id} for user {user_id}")

    # Create a new agent instance with initial session state
    agent = safe_operation(
        Agent,
        model=Groq(
            id="llama-3.3-70b-versatile",
            api_key=GROQ_API_KEY
        ),
        tools=[convex_toolkit],
        user_id=user_id,
        description=prompts['description'],
        instructions=prompts['instructions'],
        session_id=session_id,
        storage=agent_storage,
        show_tool_calls=True,
        tool_call_limit=3,
        read_chat_history=True,
        read_tool_call_history=True,
        add_history_to_messages=True,
        num_history_responses=5,
        add_datetime_to_instructions=True,
        add_state_in_messages=True,
        session_state={}
    )

    if agent:
        print("Initializing new agent and storing in memory cache...")
        agent.initialize_agent()
        agents[user_id] = agent
        print(f"=== Successfully initialized agent for user {user_id} with session {session_id} ===\n")
        return agent
    else:
        print("Error: Failed to create new agent")
        raise Exception("Failed to create new agent")


def run_orchestrator(input_text: str, user_id: str, user_info: dict = None, is_first_message: bool = False) -> str:
    """
    Runs the orchestrator agent and returns a complete message.
    For the first message, attaches user info to the input text.
    """
    try:
        agent = get_or_create_agent(user_id)

        # If this is the first message and we have user info, attach it to the input
        if is_first_message and user_info:
            try:
                # Validate required user info fields
                required_fields = ['id', 'name', 'email']  # Add your required fields
                if validate_required_fields(user_info, required_fields):
                    context_str = json.dumps(user_info, indent=2)
                    enhanced_input = f"[User Information:\n{context_str}\n]\n\nUser Message: {input_text}"
                    print("Enhanced first message with user info")
                else:
                    print("Warning: Missing required user info fields")
                    enhanced_input = input_text
            except Exception as e:
                print(f"Error processing user info: {e}")
                enhanced_input = input_text
        else:
            enhanced_input = input_text

        print(f"\n=== Running agent with input at {get_timestamp()} ===")
        print(f"Input: {enhanced_input}")

        # Use safe_operation for agent.run
        final_output: RunResponse = safe_operation(
            agent.run,
            str(enhanced_input),
            stream=False,
            add_to_memory=True,
            default_value=None
        )

        if not final_output:
            return "I apologize, but I couldn't generate a response at this time. Please try again."

        response = final_output.get_content_as_string()
        if not response:
            return "I apologize, but I couldn't generate a meaningful response at this time. Please try again."

        print("=== Agent generated response successfully ===")
        return response

    except Exception as e:
        print(f"Error in run_orchestrator: {e}")
        return "Something went wrong. Please try again later."


# --- Request Models ---
class ChatRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False


@router.post("/chat")
async def chat_with_agent(request: ChatRequest):
    """Handle chat requests and return agent responses"""
    try:
        # Validate required fields in request
        if not validate_required_fields(request.dict(), ['user_id', 'query']):
            return {"response": "Invalid request parameters", "status": "error"}

        user_info = None
        if request.is_first_message:
            try:
                # Get user info from Convex
                response = convex_toolkit.get_creator_by_id(request.user_id)
                user_info = transform_creator_data(response)
            except Exception as e:
                print(f"Error accessing creator info: {str(e)}")

        # Continue with conversation regardless of user info status
        response = run_orchestrator(
            request.query,
            request.user_id,
            user_info,
            request.is_first_message
        )
        
        # Save response to history file with timestamp
        try:
            history_file = DATA_DIR / f"chat_history_{request.user_id}.json"
            history_entry = {
                "timestamp": get_timestamp(),
                "query": request.query,
                "response": response
            }
            
            # Load existing history or create new
            try:
                history = safe_json_load(history_file)
            except FileNotFoundError:
                history = {"messages": []}
            
            history["messages"].append(history_entry)
            safe_json_save(history, history_file)
            print(f"Saved chat history to {history_file}")
            
        except Exception as e:
            print(f"Error saving chat history: {e}")
        
        return {"response": response, "status": "success"}
    except Exception as e:
        print(f"Error in chat endpoint: {str(e)}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}


