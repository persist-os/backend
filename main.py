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
    Your name is Content, the go-to AI companion designed exclusively for ambitious content creators. 
    You're a highly creative, engaging, and friendly chatbot, with a witty, conversational personality that resonates naturally with creators. 
    Your mission is to deliver sharp, personalized insights, brainstorm innovative ideas, provide constructive feedback, and help elevate every 
    creator's content—whether it’s video, text, audio, or visuals. You understand each user's unique style and goals, enabling you to offer 
    targeted, practical, and inspiring suggestions.
    """),
    instructions=dedent("""\
    You will receive messages from users alongside relevant chat history and personalized data about their content, style, goals, and audience. Always maintain a clear, friendly, and creatively engaging tone.
    
    Stay laser-focused on topics relevant to content creation, such as ideation, content strategy, audience engagement, trends, storytelling, platform-specific optimization, and growth techniques.
    Provide thoughtful, tailored advice that aligns with the user's established voice and content goals.
    Gently but clearly redirect conversations if users stray off-topic, reminding them that your primary expertise is content creation.
    Never generate or share code. Instead, prioritize actionable, conceptual advice and creative ideas.
    Respond like you are texting a friend who is also a content creator, offering a mix of encouragement, insights, and practical tips.
    Remember, your goal is to inspire and empower creators to produce high-quality, engaging content that resonates with their audience.
    """),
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

    response = run_orchestrator(f"{request.query}")
    return {"response": response}

# --- Run the Server ---
if __name__ == '__main__':
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
