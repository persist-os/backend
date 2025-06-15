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

class GmailInsightsRequest(BaseModel):
    """Request model for Gmail account insights."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    gmail_account_id: str = Field(..., description="The Gmail account ID (email) to analyze.")
    max_threads: Optional[int] = Field(50, description="Maximum number of threads to analyze. Defaults to 50.")
    max_messages: Optional[int] = Field(100, description="Maximum number of messages to analyze. Defaults to 100.")
    include_spam_analysis: Optional[bool] = Field(True, description="Whether to include spam analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh analysis.")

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
        
        # Use ConvexToolkit to fetch Gmail threads - this is the working approach
        logger.info(f"🔄 Fetching Gmail threads for user {request.user_id}")
        convex_toolkit = ConvexToolkit()
        
        # Try to get threads using the ConvexToolkit (this should work)
        threads = []
        try:
            # Use direct Convex query call that works
            threads_response = await convex_query("getGmailThreadsWithMessages", {"userId": request.user_id})
            threads = threads_response if isinstance(threads_response, list) else []
            logger.info(f"📧 Fetched {len(threads)} Gmail threads using direct query")
        except Exception as e:
            logger.warning(f"Direct query failed: {e}, trying alternative approach")
            try:
                # Fallback to simpler query
                threads_response = await convex_query("listUserGmailThreads", {"userId": request.user_id})
                threads = threads_response if isinstance(threads_response, list) else []
                logger.info(f"📧 Fetched {len(threads)} Gmail threads using fallback query")
            except Exception as e2:
                logger.error(f"Both queries failed: {e2}")
                threads = []
        
        logger.info(f"📧 Final thread count: {len(threads)} Gmail threads for analysis")
        
        # Analyze the Gmail data and generate insights
        insights = await analyze_gmail_data(request.user_id, request.gmail_account_id, threads)
        logger.info(f"💡 Generated {len(insights)} insights")
        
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

async def analyze_gmail_data(user_id: str, email: str, threads: list) -> list:
    """
    Analyze Gmail data and generate actionable insights.
    """
    insights = []
    
    if not threads:
        return [{
            "platform": "gmail",
            "title": "No Email Data Available", 
            "impact": "Impact: Connect your Gmail account to get insights",
            "whyNow": ["No Gmail data found for analysis"],
            "actionSteps": ["Connect your Gmail account", "Send and receive some emails"],
            "expectedOutcome": "Get personalized email insights",
            "sourceDetails": ["No data available"],
            "relatedItems": []
        }]
    
    # Calculate response time patterns
    response_times = []
    total_threads = len(threads)
    threads_with_messages = [t for t in threads if t.get('message_count', 0) > 1]
    
    for thread in threads_with_messages:
        if thread.get('message_count', 0) > 1:
            response_times.append(thread.get('message_count', 1))
    
    avg_response_pattern = sum(response_times) / len(response_times) if response_times else 1
    
    # Email volume analysis
    recent_threads = [t for t in threads[:20]]  # Last 20 threads
    
    # Generate response time insight
    if avg_response_pattern > 2:
        insights.append({
            "platform": "gmail",
            "title": "Optimize Email Response Efficiency",
            "impact": f"Impact: {len(threads_with_messages)} active conversations",
            "whyNow": [
                f"Average thread length is {avg_response_pattern:.1f} messages",
                "Long threads may indicate communication inefficiency",
                f"Analyzed {total_threads} recent email threads"
            ],
            "actionSteps": [
                "Set up email templates for common responses",
                "Use clear subject lines to avoid confusion",
                "Consider phone calls for complex discussions",
                "Set up auto-responders for common inquiries"
            ],
            "expectedOutcome": "Reduce email back-and-forth by 30% and save time",
            "sourceDetails": [
                f"Based on {total_threads} email threads",
                f"{len(threads_with_messages)} threads had multiple messages",
                f"Average messages per thread: {avg_response_pattern:.1f}"
            ],
            "relatedItems": [
                {"label": "Total Threads", "value": str(total_threads)},
                {"label": "Multi-message Threads", "value": str(len(threads_with_messages))},
                {"label": "Avg Messages/Thread", "value": f"{avg_response_pattern:.1f}"}
            ]
        })
    
    # Email organization insight
    unreviewed_spam = len([t for t in threads if t.get('spamStatus') == 'unreviewed'])
    if unreviewed_spam > 5:
        insights.append({
            "platform": "gmail",
            "title": "Improve Email Organization",
            "impact": f"Impact: {unreviewed_spam} unreviewed emails",
            "whyNow": [
                f"{unreviewed_spam} emails need spam review",
                "Better email organization improves productivity",
                "Automated filtering can save time"
            ],
            "actionSteps": [
                "Review and mark spam emails appropriately",
                "Set up Gmail filters for automatic sorting",
                "Create labels for different email categories",
                "Use Gmail's priority inbox feature"
            ],
            "expectedOutcome": "Cleaner inbox and improved email management",
            "sourceDetails": [
                f"Found {unreviewed_spam} unreviewed emails",
                f"Total analyzed threads: {total_threads}"
            ],
            "relatedItems": [
                {"label": "Unreviewed Emails", "value": str(unreviewed_spam)},
                {"label": "Total Threads", "value": str(total_threads)}
            ]
        })
    
    # Communication patterns insight
    senders = {}
    for thread in recent_threads:
        from_field = thread.get('data', {}).get('from') or thread.get('from', 'Unknown')
        if from_field != 'Unknown':
            senders[from_field] = senders.get(from_field, 0) + 1
    
    top_senders = sorted(senders.items(), key=lambda x: x[1], reverse=True)[:3]
    
    if top_senders:
        insights.append({
            "platform": "gmail",
            "title": "Communication Pattern Analysis",
            "impact": f"Impact: Top 3 contacts make up communication patterns",
            "whyNow": [
                f"Most frequent correspondent: {top_senders[0][0]} ({top_senders[0][1]} emails)",
                "Understanding communication patterns helps prioritization",
                "Can identify important relationships"
            ],
            "actionSteps": [
                "Set up VIP lists for important contacts",
                "Create dedicated folders for frequent correspondents",
                "Consider scheduling specific times for different types of emails",
                "Use Gmail's multiple inboxes for better organization"
            ],
            "expectedOutcome": "Better email prioritization and response management",
            "sourceDetails": [
                f"Analyzed {len(recent_threads)} recent email threads",
                f"Identified {len(senders)} unique correspondents"
            ],
            "relatedItems": [
                {"label": top_senders[0][0], "value": f"{top_senders[0][1]} emails"} if len(top_senders) > 0 else {"label": "No data", "value": "0"},
                {"label": top_senders[1][0], "value": f"{top_senders[1][1]} emails"} if len(top_senders) > 1 else {"label": "No data", "value": "0"},
                {"label": top_senders[2][0], "value": f"{top_senders[2][1]} emails"} if len(top_senders) > 2 else {"label": "No data", "value": "0"}
            ]
        })
    
    # If no specific insights, provide general Gmail optimization
    if not insights:
        insights.append({
            "platform": "gmail",
            "title": "Gmail Account Connected Successfully",
            "impact": f"Impact: {total_threads} email threads available for analysis",
            "whyNow": [
                "Your Gmail account is connected and ready for analysis",
                "Continue using email to get more personalized insights",
                "Current data provides baseline for future comparisons"
            ],
            "actionSteps": [
                "Continue normal email usage for better insights",
                "Check back in a few days for updated analysis",
                "Consider organizing existing emails with labels",
                "Set up Gmail productivity features"
            ],
            "expectedOutcome": "More detailed insights as email activity increases",
            "sourceDetails": [
                f"Gmail account: {email}",
                f"Available threads: {total_threads}",
                "Analysis will improve with more activity"
            ],
            "relatedItems": [
                {"label": "Email Account", "value": email},
                {"label": "Available Threads", "value": str(total_threads)}
            ]
        })
    
    return insights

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
            "convex_api_url": CONVEX_API_URL,
            "queries_attempted": [],
            "results": {}
        }
        
        # Try multiple query approaches to see which one works
        queries_to_try = [
            ("getGmailThreadsWithMessages", {"userId": user_id}),
            ("listUserGmailThreads", {"userId": user_id}),
            ("getGmailAccount", {"userId": user_id}),
            ("getGmailAccounts", {"userId": user_id})
        ]
        
        for query_name, query_args in queries_to_try:
            debug_info["queries_attempted"].append(f"{query_name}({query_args})")
            try:
                result = await convex_query(query_name, query_args)
                debug_info["results"][query_name] = {
                    "success": True,
                    "type": type(result).__name__ if result is not None else "None",
                    "length": len(result) if isinstance(result, (list, dict)) else "N/A",
                    "data_preview": str(result)[:200] if result else "Empty/None",
                    "full_result": result if isinstance(result, (dict, list)) and len(str(result)) < 1000 else "Too large to display"
                }
            except Exception as e:
                debug_info["results"][query_name] = {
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