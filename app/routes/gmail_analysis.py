from fastapi import APIRouter, HTTPException, Body, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List
from app.agents.gmail_agent import create_gmail_agent, load_gmail_prompts, InboxAnalysis
from app.gmail_toolkit.core import GmailToolkit
from app.convex_toolkit.api.gmail_convex import store_gmail_thread
from app.convex_toolkit.core import ConvexToolkit
from app.convex_toolkit.api.base import call_convex_api
import logging
import os
import httpx
from datetime import datetime
from app.utility.util_functions import load_prompt
from app.utility.google_credentials import get_credentials
from app.config import CONVEX_HTTP_URL

router = APIRouter(prefix="/gmail", tags=["Gmail"])
logger = logging.getLogger(__name__)

gmail_toolkit = GmailToolkit()

# Use the correct Convex HTTP endpoints that actually exist
async def get_gmail_threads(user_id: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Get Gmail threads using the correct HTTP endpoint"""
    try:
        # Build the API path with limit parameter if provided
        api_path = f"/api/users/{user_id}/gmail/threads"
        if limit and limit > 0:
            api_path += f"?limit={limit}"
            
        response = await call_convex_api(
            api_path,
            method="GET"
        )
        if response.get("success"):
            # The actual data is nested inside the response
            data = response.get("data", {})
            # Check if threads are in the expected location
            if "threads" in response:
                threads = response["threads"]
            elif isinstance(data, list):
                threads = data
            elif isinstance(data, dict):
                # Check for common patterns
                threads = data.get("threads", data.get("data", []))
                threads = threads if isinstance(threads, list) else []
            else:
                logger.warning(f"Unexpected data type: {type(data)}")
                threads = []
                
            # Debug: Log the actual thread structure we're getting from Convex
            logger.info(f"🔍 Retrieved {len(threads)} threads from Convex (limit: {limit or 'none'})")
            if threads and len(threads) > 0:
                # Log first thread structure to understand format
                sample_thread = threads[0]
                logger.info(f"🔍 Sample thread structure keys: {list(sample_thread.keys()) if isinstance(sample_thread, dict) else 'Not a dict'}")
                
                # Log data structure if it exists
                if isinstance(sample_thread, dict) and 'data' in sample_thread:
                    thread_data = sample_thread['data']
                    logger.info(f"🔍 Sample thread.data keys: {list(thread_data.keys()) if isinstance(thread_data, dict) else 'Not a dict'}")
                    
                    # Log messages structure if it exists
                    if isinstance(thread_data, dict) and 'messages' in thread_data:
                        messages = thread_data['messages']
                        logger.info(f"🔍 Sample thread has {len(messages) if isinstance(messages, list) else 0} messages")
                        if isinstance(messages, list) and len(messages) > 0:
                            sample_message = messages[0]
                            logger.info(f"🔍 Sample message keys: {list(sample_message.keys()) if isinstance(sample_message, dict) else 'Not a dict'}")
                
            return threads
        else:
            logger.error(f"Failed to get Gmail threads: {response}")
            return []
    except Exception as e:
        logger.error(f"Error getting Gmail threads: {e}")
        return []

async def convex_query(function_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Query a Convex function"""
    url = f"{CONVEX_HTTP_URL}/api/query/{function_name}"
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=args)
        return response.json()

async def convex_mutation(function_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Call a Convex mutation"""
    url = f"{CONVEX_HTTP_URL}/api/mutation/{function_name}"
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=args)
        return response.json()

class GmailInsightsRequest(BaseModel):
    """Request model for Gmail account insights."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    gmail_account_id: str = Field(..., description="The Gmail account ID (email) to analyze.")
    max_threads: Optional[int] = Field(50, description="Maximum number of threads to analyze. Defaults to 50.")
    max_messages: Optional[int] = Field(100, description="Maximum number of messages to analyze. Defaults to 100.")
    include_spam_analysis: Optional[bool] = Field(True, description="Whether to include spam analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh analysis.")
    analysis_depth: Optional[str] = Field("standard", description="Analysis depth: quick, standard, deep, comprehensive, all")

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

@router.post("/account-insights", response_model=Dict[str, Any])
async def get_gmail_account_insights(request: GmailInsightsRequest):
    """
    Analyze a Gmail account and generate insights about email patterns,
    response times, and communication efficiency.
    Following the same pattern as Instagram account-insights.
    """
    try:
        logger.info(f"🔍 Gmail insights request started - user: {request.user_id}, email: {request.gmail_account_id}")
        
        # Use the working Gmail threads endpoint
        logger.info(f"🔄 Fetching Gmail threads for user {request.user_id}")
        threads = await get_gmail_threads(request.user_id, request.max_threads)
        logger.info(f"📧 Fetched {len(threads)} Gmail threads for analysis")
        
        # Analyze the Gmail data and generate insights
        insights = await analyze_gmail_data(request.user_id, request.gmail_account_id, threads, request.max_threads)
        logger.info(f"💡 Generated {len(insights)} insights")
        
        # Debug: Log the insight titles
        if insights:
            insight_titles = [insight.get('title', 'No title') for insight in insights]
            logger.info(f"🔍 Insight titles: {insight_titles}")
        
        # Store the insights in Convex (following Instagram pattern)
        logger.info(f"💾 Storing insights in Convex...")
        store_response = await call_convex_api(
            "/api/gmail/batch_analysis",
            method="POST",
            args={
                "userId": request.user_id,
                "gmailAccountId": request.gmail_account_id,
                "insights": {"insights": insights}
            }
        )
        
        logger.info(f"📤 Store response: {store_response}")
        
        if not store_response.get("success"):
            logger.warning(f"⚠️ Failed to store Gmail insights: {store_response}")
        
        logger.info(f"✅ Successfully generated {len(insights)} Gmail insights")
        return {
            "status": "success",
            "data": {
                "insights": insights
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        error_msg = f"An unexpected error occurred during Gmail analysis: {str(e)}"
        logger.error(f"❌ Error generating Gmail insights: {error_msg}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": error_msg}
        )

async def analyze_gmail_data(user_id: str, email: str, threads: list, max_threads: int = 50) -> list:
    """
    Analyze Gmail data using the Gmail batch analysis agent to generate strategic insights.
    """
    try:
        logger.info(f"🔍 Starting strategic Gmail analysis for user {user_id} with {len(threads)} threads (max: {max_threads})")
        
        if not threads:
            return [{
                "platform": "gmail",
                "title": "No Email Data Available",
                "impact": "Impact: Connect your Gmail account to get strategic insights",
                "whyNow": ["No Gmail data found for analysis"],
                "actionSteps": ["Connect your Gmail account", "Send and receive business emails"],
                "expectedOutcome": "Get strategic opportunity insights from your inbox",
                "sourceDetails": ["No data available"],
                "relatedItems": []
            }]
        
        # Limit threads based on analysis depth
        limited_threads = threads[:max_threads]
        logger.info(f"📊 Analyzing {len(limited_threads)} threads (limited from {len(threads)} total)")
        
        # Use Gmail batch analysis agent for strategic opportunity identification
        from app.agents.gmail.gmail_batch_analysis import analyze_gmail_batch
        insights = await analyze_gmail_batch(limited_threads, user_id)
        
        logger.info(f"✅ Generated {len(insights)} strategic Gmail insights for user {user_id}")
        
        # Debug: Log what insights were generated
        if insights:
            for i, insight in enumerate(insights, 1):
                title = insight.get('title', 'No title')
                logger.info(f"🔍 Insight {i}: {title}")
        
        return insights
        
    except Exception as e:
        logger.error(f"❌ Error in Gmail strategic analysis for user {user_id}: {str(e)}")
        # Return fallback insight on error
        return [{
            "platform": "gmail",
            "title": "Gmail Analysis Temporarily Unavailable",
            "impact": "Impact: Unable to analyze Gmail data at this time",
            "whyNow": [
                "Technical issue preventing Gmail analysis",
                "Your Gmail connection is still active",
                "Analysis will resume once the issue is resolved"
            ],
            "actionSteps": [
                "Try refreshing the analysis in a few minutes",
                "Check your Gmail connection status",
                "Contact support if the issue persists",
                "Continue monitoring your inbox manually for opportunities"
            ],
            "expectedOutcome": "Restored Gmail analysis functionality",
            "sourceDetails": [
                f"Error details: {str(e)}",
                "Gmail connection status: Active",
                "Analysis system: Temporarily unavailable"
            ],
            "relatedItems": [
                {"label": "Status", "value": "Error"},
                {"label": "Action Required", "value": "Retry"}
            ]
        }]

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

@router.get("/debug/{user_id}")
async def debug_gmail_data(user_id: str):
    """
    Debug endpoint to check what Gmail data exists for a user.
    """
    try:
        debug_info = {
            "user_id": user_id,
            "convex_http_url": CONVEX_HTTP_URL,
            "endpoints_tested": [],
            "results": {}
        }
        
        # Test the working Gmail threads endpoint
        debug_info["endpoints_tested"].append(f"GET /api/users/{user_id}/gmail/threads")
        try:
            threads = await get_gmail_threads(user_id)
            debug_info["results"]["gmail_threads"] = {
                "success": True,
                "type": type(threads).__name__,
                "length": len(threads) if isinstance(threads, list) else "N/A",
                "data_preview": str(threads)[:200] if threads else "Empty/None",
                "sample_thread": threads[0] if threads and len(threads) > 0 else None
            }
        except Exception as e:
            debug_info["results"]["gmail_threads"] = {
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__
            }
        
        return {
            "status": "debug_complete",
            "debug_info": debug_info
        }
        
    except Exception as e:
        return {
            "status": "debug_error",
            "error": str(e),
            "user_id": user_id
        } 