import json
import logging
import queue
from textwrap import dedent
from config import GROQ_API_KEY, CONVEX_HTTP_URL

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
import uvicorn

from convex_utils import get_user_data
from agno.run.response import RunResponse
from agno.agent import Agent
from agno.models.groq import Groq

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
orchestrator_agent = Agent(
    model=Groq(id="llama-3.3-70b-versatile"),
    description=dedent("""\
        Your name is Content, and you are an AI assistant for content creators. 
        Your goal is to be a creative, engaging, and fun chatbot that provides insights based on user data.
    """),
    instructions=dedent("""\
        You receive a message from the user and any chat history.
        You can use the `get_user_data(user_id)` function to personalize responses.
        Stay focused on content creation advice and redirect the user if they go off-topic.
        Do not generate code.
    """),
    markdown=True,
)

def run_orchestrator(input_text: str) -> str:
    """
    Runs the orchestrator agent in non-streaming mode and returns a complete message,
    including any captured logs.
    """
    final_output: RunResponse = orchestrator_agent.run(input_text, stream=False)

    # Collect log messages
    logs = []
    while not log_queue.empty():
        logs.append(log_queue.get())

    # Combine logs and final AI output
    return "\n".join(logs) + "\n" + final_output.get_content_as_string()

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
    """Handles AI agent queries with Convex user data."""
    user_data = get_user_data(request.user_id)

    if "error" in user_data:
        raise HTTPException(status_code=400, detail=user_data["error"])

    response = run_orchestrator(f"{request.query}\nContext: {user_data}")
    return {"response": response}

@app.post("/report", response_class=PlainTextResponse)
def generate_report(request: ReportRequest):
    """
    Returns the full Markdown output (including logs) from the AI agent as a single response.
    """
    return run_orchestrator(request.input_text)

# --- Run the Server ---
if __name__ == '__main__':
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
