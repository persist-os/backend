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

tools_failed = set()  # Set to track users where tools have failed
convex_toolkit = ConvexToolkit()  # Create a single instance to be reused

def create_agent(user_id: str, use_tools: bool = True, user_info: str = "") -> Agent:
    """
    Creates an agent instance with the specified user ID.
    This agent will maintain chat history across conversations.
    
    Args:
        user_id (str): The ID of the user to associate with the agent
        use_tools (bool): Whether to include tools in the agent configuration
        user_info (str): JSON string containing user information from Convex API
        
    Returns:
        Agent: Configured agent instance
    """
    print(f"\n=== Creating new agent for user {user_id} ===")
    
    # Initialize memory with proper configuration for chat history
    memory = AgentMemory(
        create_user_memories=True,
        update_user_memories_after_run=True,
        user_id=user_id,
        memory_id=f"memory_{user_id}"
    )
    
    # Load prompts
    description = load_prompt("description")
    instructions = load_prompt("instructions")
    
    # Process user info into context
    context = {}
    if user_info:
        try:
            creator_data = json.loads(user_info)
            creator = Creator(**creator_data)
            context = creator.to_context_dict()
            print(f"\n=== Loaded initial context for agent ===")
            print(f"Context: {json.dumps(context, indent=2)}")
        except Exception as e:
            print(f"Error processing user info in create_agent: {e}")
            context = {"error": "Failed to process user information"}
    
    # Create the agent with memory configuration
    agent = Agent(
        model=Groq(
            id="llama-3.3-70b-versatile",
            api_key=GROQ_API_KEY
        ),
        tools=[convex_toolkit] if use_tools else [],  # Use the same toolkit instance
        user_id=user_id,
        description=description,
        instructions=instructions,
        show_tool_calls=True,
        tool_call_limit=3,
        memory=memory,
        read_chat_history=True,
        add_history_to_messages=True,
        num_history_responses=5,
        add_datetime_to_instructions=True,
        context=context
    )
    
    # Initialize the agent
    agent.initialize_agent()
    print(f"=== Successfully created and initialized agent for user {user_id} with context ===\n")
    
    return agent

def run_orchestrator(input_text: str, user_id: str, user_info: str) -> str:
    """
    Runs the orchestrator agent in non-streaming mode and returns a complete message.
    
    Args:
        input_text (str): The input text to process
        user_id (str): The ID of the user making the request
        user_info (str): JSON string containing user information from Convex API
    
    Returns:
        str: The AI's response
    """
    try:
        # Process user info into context before creating agent
        context = {}
        if user_info:
            try:
                creator_data = json.loads(user_info)
                creator = Creator(**creator_data)
                context = creator.to_context_dict()
                print(f"\n=== Loaded context for user {user_id} ===")
                print(f"Context: {json.dumps(context, indent=2)}")
            except Exception as e:
                print(f"Error processing user info in orchestrator: {e}")
                context = {"error": "Failed to process user information"}
        
        # Get or create agent instance with persistent chat history
        print(f"\n=== Getting/creating agent for user {user_id} ===")
        agent = create_agent(user_id, True, user_info)
        
        # Run the agent with the input text
        print(f"\n=== Running agent with input: {input_text} ===")
        try:
            final_output: RunResponse = agent.run(
                input_text,
                stream=False,
                add_to_memory=True,  # Always add to memory
                context=context  # Pass the context directly to the run method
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
            return "I encountered an error while processing your request. Please try again."
    except Exception as e:
        print(f"Error in run_orchestrator: {e}")
        return "Something went wrong. Please try again later."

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
    try:
        # Get user info from Convex using the toolkit instance
        try:
            user_info = convex_toolkit.get_creator_by_id(request.user_id)
            if not user_info:
                return {"response": "I couldn't find your user information. Please check your user ID and try again.", "error": "User not found"}
            
            # Validate the user info structure before converting to JSON
            if isinstance(user_info, dict) and "_id" in user_info:
                # Convert dictionary to JSON string
                user_info = json.dumps(user_info)
            else:
                print(f"Invalid user info structure: {user_info}")
                return {"response": "There was an error processing your user information.", "error": "Invalid user info structure"}
                
        except Exception as e:
            print(f"Error getting creator info: {str(e)}")
            return {"response": "There was an error accessing your user information.", "error": f"Convex API error: {str(e)}"}
            
        # Run the orchestrator with the user info
        try:
            response = run_orchestrator(request.query, request.user_id, user_info)
            return {"response": response, "status": "success"}
        except Exception as e:
            print(f"Error in orchestrator: {str(e)}")
            return {"response": "I encountered an error while processing your request. Please try again.", "error": str(e)}
            
    except Exception as e:
        print(f"Error in chat endpoint: {str(e)}")
        return {"response": "Something went wrong. Please try again later.", "error": str(e)}

# --- Run the Server ---
if __name__ == '__main__':
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
