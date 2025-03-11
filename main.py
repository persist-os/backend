import json
import logging
import queue
from textwrap import dedent
from typing import Dict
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
from models import Creator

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
# Dictionary to store agent instances
agents: Dict[str, Agent] = {}
convex_toolkit = ConvexToolkit()

def get_or_create_agent(user_id: str) -> Agent:
    """
    Gets an existing agent instance or creates a new one if it doesn't exist.
    
    Args:
        user_id (str): The ID of the user to get/create an agent for
        
    Returns:
        Agent: The agent instance for this user
    """
    if user_id in agents:
        return agents[user_id]
    
    print(f"\n=== Creating new agent for user {user_id} ===")
    
    memory = AgentMemory(
        create_user_memories=True,
        update_user_memories_after_run=True,
        user_id=user_id,
        memory_id=f"memory_{user_id}"
    )
    
    description = load_prompt("description")
    instructions = load_prompt("instructions")
    
    agent = Agent(
        model=Groq(
            id="llama-3.3-70b-versatile",
            api_key=GROQ_API_KEY
        ),
        tools=[convex_toolkit],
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
    
    agent.initialize_agent()
    agents[user_id] = agent
    print(f"=== Successfully created and initialized agent for user {user_id} ===\n")
    
    return agent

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
                # Create a Creator instance from the user info
                creator = Creator(**user_info)
                # Get the context dictionary and format it nicely
                user_context = creator.to_context_dict()
                context_str = json.dumps(user_context, indent=2)
                # Create the enhanced input with proper string formatting
                enhanced_input = f"[User Information:\n{context_str}\n]\n\nUser Message: {input_text}"
                print(f"Enhanced first message with user info:\n{enhanced_input}")
            except Exception as e:
                print(f"Error processing user info in run_orchestrator: {e}")
                print(f"User info type: {type(user_info)}")
                print(f"User info content: {json.dumps(user_info, indent=2)}")
                enhanced_input = input_text
        else:
            enhanced_input = input_text
            
        print(f"\n=== Running agent with input: {enhanced_input} ===")
        
        try:
            # Ensure we're passing a string to the agent
            final_output: RunResponse = agent.run(
                str(enhanced_input),  # Explicitly convert to string
                stream=False,
                add_to_memory=True
            )
            
            if not final_output:
                return "I apologize, but I couldn't generate a response at this time. Please try again."
                
            response = final_output.get_content_as_string()
            if not response:
                return "I apologize, but I couldn't generate a meaningful response at this time. Please try again."
                
            print(f"\n=== Agent generated response successfully ===")
            return response
        except Exception as e:
            print(f"Error in agent.run: {e}")
            print(f"Input type: {type(enhanced_input)}")
            print(f"Input content: {enhanced_input}")
            return "I encountered an error while processing your request. Please try again."
    except Exception as e:
        print(f"Error in run_orchestrator: {e}")
        return "Something went wrong. Please try again later."

# --- Request Models ---
class ChatRequest(BaseModel):
    user_id: str
    query: str
    is_first_message: bool = False

class ReportRequest(BaseModel):
    input_text: str

# --- API Routes ---
@app.get("/")
async def root():
    return {"message": "Backend is running"}

@app.post("/chat")
async def chat_with_agent(request: ChatRequest):
    """Handle chat requests and return agent responses"""
    try:
        user_info = None
        if request.is_first_message:
            try:
                # Get user info from Convex
                response = convex_toolkit.get_creator_by_id(request.user_id)
                
                # Only try to parse user info if it's not an error
                if not response.startswith("Error:"):
                    try:
                        # Just parse JSON, no model validation needed
                        user_info = json.loads(response)
                    except json.JSONDecodeError as e:
                        print(f"Warning: Could not parse user info JSON: {e}")
                else:
                    print(f"Warning: Could not get user info: {response}")
            except Exception as e:
                print(f"Warning: Error accessing creator info: {str(e)}")
        
        # Continue with conversation regardless of user info status
        response = run_orchestrator(
            request.query,
            request.user_id,
            user_info,  # This might be None, and that's okay
            request.is_first_message
        )
        return {"response": response, "status": "success"}
    except Exception as e:
        print(f"Error in chat endpoint: {str(e)}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}

# --- Run the Server ---
if __name__ == '__main__':
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
