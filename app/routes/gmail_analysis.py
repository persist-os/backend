from fastapi import APIRouter, HTTPException, Body, Request
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List
from app.agents.gmail_agent import create_gmail_agent, load_gmail_prompts, InboxAnalysis
from app.gmail_toolkit.core import GmailToolkit
from app.convex_toolkit.api.gmail_convex import store_gmail_thread
from app.convex_toolkit.core import ConvexToolkit
import logging
import os
import httpx

router = APIRouter(prefix="/gmail", tags=["Gmail"])
logger = logging.getLogger(__name__)

gmail_toolkit = GmailToolkit()

CONVEX_API_URL = os.getenv("CONVEX_API_URL")

async def convex_query(function_name, args):
    url = f"{CONVEX_API_URL}/api/query/{function_name}"
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=args)
        resp.raise_for_status()
        return resp.json()

async def convex_mutation(function_name, args):
    url = f"{CONVEX_API_URL}/api/mutation/{function_name}"
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=args)
        resp.raise_for_status()
        return resp.json()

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
    thread_id: str = Field(..., description="The Gmail thread ID to refresh")
    email_id: Optional[str] = Field(None, description="The Gmail message ID to refresh (optional)")

class BatchSpamFlagRequest(BaseModel):
    user_id: str = Field(..., description="The ID of the user")
    batch_size: int = Field(25, description="Number of threads to process")
    mode: str = Field("thread", description="Mode: 'thread' or 'message'")

class BatchSpamFlagResponse(BaseModel):
    status: str
    flagged: List[Dict[str, Any]]
    totalFlagged: int
    nextBatchAvailable: bool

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
async def refresh_gmail_thread(
    refresh_request: GmailRefreshRequest,
    request: Request
):
    """
    Refreshes (fetches and stores) the latest Gmail thread/message data for a given user.
    """
    try:
        # Get authenticated user_id from middleware
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            raise HTTPException(status_code=401, detail="Authentication required")
        thread = await gmail_toolkit.get_thread(user_id=user_id, thread_id=refresh_request.thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")
        if refresh_request.email_id:
            messages = [msg for msg in thread.get("messages", []) if msg.get("id") == refresh_request.email_id]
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
            user_id=user_id,
            email=email,
            thread_id=refresh_request.thread_id,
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

@router.post("/batch-spam-flag", response_model=BatchSpamFlagResponse)
async def batch_spam_flag(request: BatchSpamFlagRequest):
    """
    Batch flag Gmail threads as spam using Gemini. Only flags, does not confirm as spam.
    """
    try:
        toolkit = ConvexToolkit()
        # Fetch up to batch_size unreviewed threads from Convex
        threads_response = await toolkit.get_unreviewed_gmail_threads(request.user_id, request.batch_size)
        threads = threads_response if isinstance(threads_response, list) else threads_response.get("data") or threads_response.get("result") or []
        if not threads:
            return BatchSpamFlagResponse(status="success", flagged=[], totalFlagged=0, nextBatchAvailable=False)

        # Prepare Gemini prompt and agent
        prompts = load_gmail_prompts()
        agent = create_gmail_agent(prompts)
        flagged = []
        for thread in threads:
            # Compose a prompt for Gemini
            subject = thread.get("subject", "")
            sender = thread.get("from", "")
            snippet = thread.get("snippet", "")
            prompt = f"Classify this email thread as spam or not spam.\nSubject: {subject}\nFrom: {sender}\nSnippet: {snippet}\nRespond with 'spam' or 'not spam' and a confidence score between 0 and 1."
            result = agent.model.generate_content(prompt)
            # Parse Gemini response
            import re
            match = re.search(r"(spam|not spam)[^\d]*(\d*\.?\d+)", result.text, re.IGNORECASE)
            if match:
                label = match.group(1).lower()
                score = float(match.group(2))
            else:
                label = "not spam"
                score = 0.0
            if label == "spam" and score >= 0.7:
                # Update Convex with spamStatus='flagged'
                await toolkit.update_gmail_thread_spam_status(
                    user_id=request.user_id,
                    thread_id=thread.get("threadId"),
                    spam_status="flagged",
                    spam_score=score,
                    reviewed_by_user=False,
                    reviewed_at=None
                )
                thread["spamStatus"] = "flagged"
                thread["spamScore"] = score
                flagged.append(thread)
        nextBatchAvailable = len(threads) == request.batch_size
        return BatchSpamFlagResponse(
            status="success",
            flagged=flagged,
            totalFlagged=len(flagged),
            nextBatchAvailable=nextBatchAvailable
        )
    except Exception as e:
        logger.exception("Error in batch spam flag")
        raise HTTPException(status_code=500, detail=f"Batch spam flag failed: {str(e)}") 