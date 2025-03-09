import json
import logging
import queue
from textwrap import dedent
from config import GROQ_API_KEY, CONVEX_HTTP_URL, OPENAI_API_KEY

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
import uvicorn

from agno.run.response import RunResponse
from agno.agent import Agent
from agno.models.groq import Groq
from agno.memory.agent import AgentMemory

from convex_toolkit import ConvexToolkit

import weave

# --- Initialize Weave for Monitoring ---
weave.init("content-backend")

# --- Log Capturing Setup ---
log_queue = queue.Queue()

class QueueHandler(logging.Handler):
    def emit(self, record):
        try:
            msg = self.format(record)
            log_queue.put(msg)
        except Exception:
            self.handleError(record)

handler = QueueHandler()
formatter = logging.Formatter('LOG: %(message)s')
handler.setFormatter(formatter)
logging.getLogger().addHandler(handler)

# --- Load Agent Prompts ---
def load_prompt(filename: str) -> str:
    """
    Load a prompt file from the prompts directory using an absolute path.
    
    Args:
        filename (str): Name of the prompt file without .txt extension
        
    Returns:
        str: The contents of the prompt file
    """
    import os
    current_dir = os.path.dirname(os.path.abspath(__file__))
    prompt_path = os.path.join(current_dir, "prompts", f"{filename}.txt")
    with open(prompt_path, "r") as f:
        return f.read().strip()

# --- FastAPI App Initialization ---
app = FastAPI(title="AI Influencer Agent API")

# Enable CORS for all origins (adjust for production security)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Orchestrator AI Agent ---
# Dictionary to store agent instances and their states by user_id
agent_instances = {}
tools_failed = set()  # Set to track users where tools have failed

def create_agent(user_id: str, use_tools: bool = True) -> Agent:
    """
    Creates an agent instance with the specified user ID.
    This agent will maintain chat history across conversations.
    
    Args:
        user_id (str): The ID of the user to associate with the agent
        use_tools (bool): Whether to include tools in the agent configuration
        
    Returns:
        Agent: Configured agent instance
    """
    logging.info(f"Creating new agent for user {user_id}")
    
    # Initialize memory with proper configuration for chat history
    memory = AgentMemory(
        create_user_memories=True,
        update_user_memories_after_run=True,
        # create_session_summary=True,
        # update_session_summary_after_run=True,
        user_id=user_id,
        memory_id=f"memory_{user_id}"  # Add memory_id
    )
    
    # Load prompts
    description = load_prompt("description")
    instructions = load_prompt("instructions")
    
    # Create the agent with memory configuration
    agent = Agent(
        model=Groq(
            id="llama-3.3-70b-versatile",
            api_key=GROQ_API_KEY
        ),
        tools=[ConvexToolkit()] if use_tools else [],
        user_id=user_id,
        description=description,
        instructions=instructions,
        show_tool_calls=True,
        tool_call_limit=3,
        memory=memory,
        read_chat_history=True,
        add_history_to_messages=True,
        num_history_responses=5,
        add_datetime_to_instructions=True
    )
    
    # Initialize the agent
    agent.initialize_agent()
    logging.info(f"Successfully created and initialized agent for user {user_id}")
    
    return agent

def get_or_create_agent(user_id: str) -> Agent:
    """
    Gets an existing agent instance or creates a new one if it doesn't exist.
    Handles API failures gracefully by falling back to non-tools mode.
    
    Args:
        user_id (str): The ID of the user
        
    Returns:
        Agent: The agent instance for this user
    """
    if user_id not in agent_instances:
        try:
            # Always start with a non-tools agent for reliability
            logging.info(f"Creating new agent for user {user_id} without tools")
            agent = create_agent(user_id, use_tools=False)
            
            # Only try to upgrade to tools version if tools haven't failed before
            if user_id not in tools_failed:
                try:
                    creator_data = ConvexToolkit().get_creator_by_id(user_id)
                    if not isinstance(creator_data, dict) or "error" in creator_data:
                        raise Exception(f"Invalid creator data: {creator_data}")
                    
                    # If we successfully got creator data, upgrade to tools version
                    logging.info(f"Successfully got creator data, upgrading to tools version")
                    agent = create_agent(user_id, use_tools=True)
                    
                except Exception as e:
                    logging.warning(f"Failed to get creator data for {user_id}, continuing without tools: {str(e)}")
                    tools_failed.add(user_id)
                    # Keep the non-tools agent we created earlier
            
            agent_instances[user_id] = agent
            
        except Exception as e:
            logging.error(f"Error in get_or_create_agent: {str(e)}", exc_info=True)
            # Final fallback - create basic agent without tools
            logging.info("Creating fallback agent without tools")
            agent = create_agent(user_id, use_tools=False)
            agent_instances[user_id] = agent
    
    return agent_instances[user_id]

def run_orchestrator(input_text: str, user_id: str) -> str:
    """
    Runs the orchestrator agent in non-streaming mode and returns a complete message.
    
    Args:
        input_text (str): The input text to process
        user_id (str): The ID of the user making the request
    
    Returns:
        str: The AI's response
    """
    # Get or create agent instance with persistent chat history
    logging.info(f"Getting/creating agent for user {user_id}")
    agent = get_or_create_agent(user_id)
    
    # Run the agent with the input text
    logging.info(f"Running agent with input: {input_text}")
    final_output: RunResponse = agent.run(
        input_text,
        stream=False,
        add_to_memory=True  # Always add to memory
    )
    
    response = final_output.get_content_as_string()
    logging.info(f"Agent generated response successfully: {response[:100]}...")
    return response

# --- Request Models ---
class ChatRequest(BaseModel):
    user_id: str
    query: str

class ReportRequest(BaseModel):
    input_text: str

# --- API Routes ---
@app.get("/")
async def root():
    return {"message": "Backend is running"}

@app.post("/chat")
async def chat_with_agent(request: ChatRequest):
    response = run_orchestrator(request.query, request.user_id)
    return {"response": response}

# --- Run the Server ---
if __name__ == '__main__':
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
