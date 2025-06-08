from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional
from app.agents.gmail_agent import create_gmail_agent, load_gmail_prompts, InboxAnalysis
from app.gmail_toolkit.core import GmailToolkit
from app.convex_toolkit.api.gmail_convex import store_gmail_thread
import logging

router = APIRouter(prefix="/api/v1/gmail", tags=["Gmail"])
logger = logging.getLogger(__name__)

gmail_toolkit = GmailToolkit()

class InboxAnalysisRequest(BaseModel):
    """Request model for Gmail inbox analysis."""
    user_id: str = Field(..., description="The ID of the user whose inbox to analyze.")
    max_results: int = Field(50, description="Maximum number of emails to fetch and analyze.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user123",
                    "max_results": 50
                }
            ]
        }
    }

class GmailAnalyzeRequest(BaseModel):
    user_id: str = Field(..., description="The ID of the user")
    thread_id: str = Field(..., description="The Gmail thread ID to analyze")
    email_id: Optional[str] = Field(None, description="The Gmail message ID to analyze (optional)")

class GmailRefreshRequest(BaseModel):
    user_id: str = Field(..., description="The ID of the user")
    thread_id: str = Field(..., description="The Gmail thread ID to refresh")
    email_id: Optional[str] = Field(None, description="The Gmail message ID to refresh (optional)")

@router.post("/analyze-inbox", response_model=InboxAnalysis)
async def analyze_inbox(request: InboxAnalysisRequest = Body(...)):
    """
    Analyze a user's Gmail inbox using the agentic workflow.
    """
    try:
        emails = await gmail_toolkit.get_emails(user_id=request.user_id, max_results=request.max_results)
        if not emails or (isinstance(emails, list) and 'error' in emails[0]):
            raise HTTPException(status_code=500, detail=f"Failed to fetch emails: {emails[0]['error'] if emails and 'error' in emails[0] else 'Unknown error'}")
        prompts = load_gmail_prompts()
        agent = create_gmail_agent(prompts)
        result = agent.run(
            f"Analyze these emails and provide a summary and suggested actions: {emails}",
            stream=False,
        )
        if hasattr(result, 'content'):
            return result.content
        return result
    except Exception as e:
        logger.exception("Error analyzing inbox")
        raise HTTPException(status_code=500, detail=f"Gmail agent analysis failed: {str(e)}")

@router.post("/analyze", response_model=Dict[str, Any])
async def analyze_gmail_thread(request: GmailAnalyzeRequest):
    """
    Analyze a specific Gmail thread (or message) using the AI agent.
    """
    try:
        thread = await gmail_toolkit.get_thread(user_id=request.user_id, thread_id=request.thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")
        if request.email_id:
            messages = [msg for msg in thread.get("messages", []) if msg.get("id") == request.email_id]
            if not messages:
                raise HTTPException(status_code=404, detail="Message not found in thread")
        else:
            messages = thread.get("messages", [])
        prompts = load_gmail_prompts()
        agent = create_gmail_agent(prompts)
        result = agent.run(
            f"Analyze this Gmail thread and provide a summary, urgency, and suggested actions: {messages}",
            stream=False,
        )
        return {"status": "success", "analysis": result}
    except Exception as e:
        logger.exception("Error analyzing Gmail thread")
        raise HTTPException(status_code=500, detail=f"Gmail agent analysis failed: {str(e)}")

@router.post("/refresh", response_model=Dict[str, Any])
async def refresh_gmail_thread(request: GmailRefreshRequest):
    """
    Refreshes (fetches and stores) the latest Gmail thread/message data for a given user.
    """
    try:
        thread = await gmail_toolkit.get_thread(user_id=request.user_id, thread_id=request.thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")
        if request.email_id:
            messages = [msg for msg in thread.get("messages", []) if msg.get("id") == request.email_id]
            if not messages:
                raise HTTPException(status_code=404, detail="Message not found in thread")
        else:
            messages = thread.get("messages", [])
        # Extract email
        email = None
        if thread.get("messages"):
            for msg in thread["messages"]:
                headers = msg.get("payload", {}).get("headers", [])
                for h in headers:
                    if h.get("name", "").lower() == "from":
                        email = h.get("value")
                        break
                if email:
                    break
        if not email:
            logger.warning("Could not extract email from thread, using fallback.")
            email = "unknown@example.com"

        result = await store_gmail_thread(
            user_id=request.user_id,
            email=email,
            thread_id=request.thread_id,
            snippet=thread.get("snippet"),
            historyId=thread.get("historyId"),
            labelIds=thread.get("labelIds"),
            message_count=len(thread.get("messages", [])),
            messages=thread.get("messages"),
            threadData=thread,
        )
        return {"status": "success", "convex": result, "thread": thread}
    except Exception as e:
        logger.exception("Error refreshing Gmail thread")
        raise HTTPException(status_code=500, detail=f"Gmail refresh failed: {str(e)}") 