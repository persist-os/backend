"""
Gmail Batch Analysis API

This module provides endpoints for analyzing Gmail data and generating insights
about communication patterns, email engagement, and productivity opportunities.

Note: Status tracking is handled via Convex real-time subscriptions.
The frontend uses useQuery hooks to get real-time status updates directly
from the database without polling REST endpoints.
"""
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
import uuid
from datetime import datetime
from app.utility.util_functions import load_prompt
from app.utility.google_credentials import get_credentials
from app.utility.task_enqueue import enqueue_batch_analysis_task
from app.config import CONVEX_HTTP_URL
from app.agents.gmail.gmail_batch_analysis_agent import create_gmail_batch_agent, GmailBatchInsight
import asyncio
from app.utility.util_functions import extract_agent_output

router = APIRouter(prefix="/gmail", tags=["Gmail"])

# Background task router (no prefix needed)
background_router = APIRouter(
    tags=["Gmail"],  
    responses={404: {"description": "Not found"}},
)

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
    max_threads: Optional[int] = Field(5, description="Maximum number of threads to analyze. Hard limit: 20 threads.")
    max_messages: Optional[int] = Field(100, description="Maximum number of messages to analyze. Defaults to 100.")
    include_spam_analysis: Optional[bool] = Field(True, description="Whether to include spam analysis.")
    force_refresh: Optional[bool] = Field(False, description="Force refresh analysis.")
    analysis_depth: Optional[str] = Field("standard", description="Analysis depth: quick, standard, deep, comprehensive, all")

class BatchAnalysisTaskPayload(BaseModel):
    """Payload model for background batch analysis task."""
    user_id: str = Field(..., description="The ID of the user requesting the analysis.")
    task_id: str = Field(..., description="Unique task identifier.")
    analysis_params: Dict[str, Any] = Field(..., description="Parameters for the batch analysis.")
    enqueued_at: str = Field(..., description="When the task was enqueued.")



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
    Enqueue Gmail account analysis as a background task.
    
    This endpoint now immediately enqueues the analysis task and returns a task ID
    for tracking. The actual analysis runs in the background.
    """
    try:
        logger.info(f"Enqueueing Gmail account insights for user {request.user_id}, email {request.gmail_account_id}")
        
        # Enforce hard limit of 20 threads
        max_threads = request.max_threads or 5
        max_threads = min(max_threads, 20)
        
        # Prepare analysis parameters
        analysis_params = {
            "gmail_account_id": request.gmail_account_id,
            "max_threads": max_threads,
            "max_messages": request.max_messages,
            "include_spam_analysis": request.include_spam_analysis,
            "force_refresh": request.force_refresh,
            "analysis_depth": request.analysis_depth
        }
        
        # Enqueue the batch analysis task
        enqueue_result = enqueue_batch_analysis_task(
            user_id=request.user_id,
            platform="gmail",
            analysis_params=analysis_params
        )
        
        if not enqueue_result.get("success"):
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "error": f"Failed to enqueue analysis: {enqueue_result.get('error')}",
                    "task_id": enqueue_result.get("task_id")
                }
            )
        
        task_id = enqueue_result["task_id"]
        
        # Update the analysis status in the database
        try:
            await update_gmail_batch_analysis_status(
                user_id=request.user_id,
                gmail_account_id=request.gmail_account_id,
                task_id=task_id,
                status="processing",
                started_at=datetime.utcnow().isoformat()
            )
        except Exception as e:
            logger.warning(f"Failed to update batch analysis status: {str(e)}")
            # Continue even if status update fails
        
        logger.info(f"Successfully enqueued Gmail analysis with task_id: {task_id}")
        
        return {
            "status": "enqueued",
            "task_id": task_id,
            "message": "Gmail analysis has been enqueued and will run in the background",
            "enqueued_at": enqueue_result["enqueued_at"]
        }
        
    except Exception as e:
        error_msg = f"An unexpected error occurred while enqueueing Gmail analysis: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": error_msg}
        )



@background_router.post("/gmail/batch-analyze-task")
async def gmail_batch_analyze_task(payload: BatchAnalysisTaskPayload):
    """
    Background task handler for Gmail batch analysis.
    
    This endpoint runs the actual batch analysis in the background and updates
    the status throughout the process.
    """
    user_id = payload.user_id
    task_id = payload.task_id
    analysis_params = payload.analysis_params
    
    logger.info(f"Starting Gmail batch analysis task {task_id} for user {user_id}")
    
    try:
        # Update status to processing
        await update_gmail_batch_analysis_status(
            user_id=user_id,
            gmail_account_id=analysis_params["gmail_account_id"],
            task_id=task_id,
            status="processing",
            started_at=datetime.utcnow().isoformat(),
            progress=0
        )
        
        # Create a GmailInsightsRequest from the parameters
        insights_request = GmailInsightsRequest(
            user_id=user_id,
            gmail_account_id=analysis_params["gmail_account_id"],
            max_threads=analysis_params.get("max_threads", 50),
            max_messages=analysis_params.get("max_messages", 100),
            include_spam_analysis=analysis_params.get("include_spam_analysis", True),
            force_refresh=analysis_params.get("force_refresh", False),
            analysis_depth=analysis_params.get("analysis_depth", "standard")
        )
        
        # Run the original analysis logic
        logger.info(f"Running Gmail analysis for task {task_id}")
        
        # Update progress
        await update_gmail_batch_analysis_status(
            user_id=user_id,
            gmail_account_id=analysis_params["gmail_account_id"],
            task_id=task_id,
            status="processing",
            progress=25
        )
        
        # Run the existing analysis logic
        result = await run_gmail_batch_analysis(insights_request)
        
        if result.get("status") == "success":
            # Update status to completed with results
            await update_gmail_batch_analysis_status(
                user_id=user_id,
                gmail_account_id=analysis_params["gmail_account_id"],
                task_id=task_id,
                status="completed",
                completed_at=datetime.utcnow().isoformat(),
                progress=100,
                results=result.get("data")
            )
            
            logger.info(f"Successfully completed Gmail analysis task {task_id}")
            
            return {
                "status": "completed",
                "task_id": task_id,
                "results": result.get("data")
            }
        else:
            # Update status to failed
            error_msg = result.get("error", "Unknown error occurred")
            await update_gmail_batch_analysis_status(
                user_id=user_id,
                gmail_account_id=analysis_params["gmail_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=error_msg
            )
            
            logger.error(f"Gmail analysis task {task_id} failed: {error_msg}")
            
            return {
                "status": "failed",
                "task_id": task_id,
                "error": error_msg
            }
        
    except Exception as e:
        error_msg = f"Exception in Gmail analysis task {task_id}: {str(e)}"
        logger.exception(error_msg)
        
        # Update status to failed
        try:
            await update_gmail_batch_analysis_status(
                user_id=user_id,
                gmail_account_id=analysis_params["gmail_account_id"],
                task_id=task_id,
                status="failed",
                completed_at=datetime.utcnow().isoformat(),
                error=str(e)
            )
        except Exception as status_error:
            logger.error(f"Failed to update status after task failure: {str(status_error)}")
        
        return {
            "status": "failed",
            "task_id": task_id,
            "error": str(e)
        }

async def run_gmail_batch_analysis(request: GmailInsightsRequest) -> Dict[str, Any]:
    """
    Run the original Gmail batch analysis logic.
    
    This function contains the core analysis logic extracted from the
    original get_gmail_account_insights function.
    """
    try:
        logger.info(f"🔍 Gmail insights request started - user: {request.user_id}, email: {request.gmail_account_id}")
        
        # HARD LIMIT: Enforce maximum of 20 threads
        max_threads = request.max_threads or 5
        # Ensure valid integer and enforce hard limit
        if not isinstance(max_threads, int) or max_threads < 1:
            max_threads = 5
        
        # HARD LIMIT: Never allow more than 20 threads
        max_threads = min(max_threads, 20)
        
        # Use the working Gmail threads endpoint
        logger.info(f"🔄 Fetching Gmail threads for user {request.user_id} (limit: {max_threads})")
        threads = await get_gmail_threads(request.user_id, max_threads)
        logger.info(f"📧 Fetched {len(threads)} Gmail threads for analysis")
        
        # Analyze the Gmail data and generate insights
        insights = await analyze_gmail_data(request.user_id, request.gmail_account_id, threads, max_threads)
        logger.info(f"💡 Generated {len(insights)} insights")
        
        # Debug: Log the insight titles
        if insights:
            insight_titles = [insight.get('title', 'No title') for insight in insights]
            logger.info(f"🔍 Insight titles: {insight_titles}")
        
        # Import universal data structure helpers
        from app.models.batch_analysis_models import create_batch_analysis_response
        
        # Create optimization details
        optimizations = {
            "cachedPostsUsed": 0,  # Gmail doesn't use cached analyses yet
            "apiCallsSaved": 0,
            "rateLimited": False,
            "fallbackToCache": False
        }
        
        # Create standardized response using universal format
        logger.info(f"💾 Creating standardized response with universal format...")
        standardized_response = create_batch_analysis_response(
            platform="gmail",
            insights_array=insights,
            analyzed_count=len(insights),
            requested_count=max_threads,
            total_available=len(threads),
            task_id=f"gmail-batch-{request.user_id}",
            optimizations=optimizations
        )
        
        # Store the insights in Convex using universal format
        logger.info(f"💾 Storing insights in Convex with universal format...")
        store_response = await call_convex_api(
            "/api/gmail/batch_analysis",
            method="POST",
            args={
                "userId": request.user_id,
                "gmailAccountId": request.gmail_account_id,
                "insights": standardized_response
            }
        )
        
        logger.info(f"📤 Store response: {store_response}")
        
        if not store_response.get("success"):
            logger.warning(f"⚠️ Failed to store Gmail insights: {store_response}")
        
        logger.info(f"✅ Successfully generated {len(insights)} Gmail insights")
        
        # Return the standardized response
        return {
            "status": "success",
            "data": standardized_response
        }
        
    except Exception as e:
        error_msg = f"An unexpected error occurred during Gmail analysis: {str(e)}"
        logger.error(f"❌ Error generating Gmail insights: {error_msg}")
        return {"status": "error", "error": error_msg}

async def update_gmail_batch_analysis_status(
    user_id: str,
    gmail_account_id: str,
    task_id: str,
    status: str,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    progress: Optional[float] = None,
    error: Optional[str] = None,
    results: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Update the status of a Gmail batch analysis task.
    
    Args:
        user_id: User ID
        gmail_account_id: Gmail account ID (email)
        task_id: Unique task identifier
        status: Current status ('processing', 'completed', 'failed')
        started_at: When the task started (ISO string)
        completed_at: When the task completed (ISO string)
        progress: Progress percentage (0-100)
        error: Error message if failed
        results: Analysis results if completed
        
    Returns:
        Response from Convex
    """
    try:
        # Prepare status update data
        status_data = {
            "status": status,
            "task_id": task_id
        }
        
        if started_at is not None:
            status_data["started_at"] = started_at
        if completed_at is not None:
            status_data["completed_at"] = completed_at
        if progress is not None:
            status_data["progress"] = progress
        if error is not None:
            status_data["error"] = error

        args = {
            "userId": user_id,
            "gmailAccountId": gmail_account_id,
            "statusUpdate": status_data
        }
        
        # If we have results, include them
        if results is not None:
            args["insights"] = results

        response = await call_convex_api(
            "/api/gmail/batch_analysis_status",
            method="POST",
            args=args
        )
        
        return response
    except Exception as e:
        logger.error(f"Error updating Gmail batch analysis status: {str(e)}")
        return {"success": False, "error": str(e)}

async def get_gmail_batch_analysis_data(user_id: str, gmail_account_id: str) -> Dict[str, Any]:
    """
    Get Gmail batch analysis data from Convex.
    
    Args:
        user_id: User ID
        gmail_account_id: Gmail account ID (email)
        
    Returns:
        Response containing the analysis data
    """
    try:
        response = await call_convex_api(
            f"/api/gmail/batch_analysis?userId={user_id}&gmailAccountId={gmail_account_id}",
            method="GET",
            args=None
        )
        return response
    except Exception as e:
        logger.error(f"Error getting Gmail batch analysis data: {str(e)}")
        return {"success": False, "error": str(e)}

async def analyze_gmail_data(user_id: str, email: str, threads: list, max_threads: int = 50) -> list:
    """
    Analyze Gmail data using the Gemini-powered Gmail batch analysis agent to generate strategic insights.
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

        # Load prompts for Gmail batch analysis
        prompts = {
            'instructions': load_prompt("gmail_batch/instructions"),
            'description': load_prompt("gmail_batch/description"),
        }
        context = {"user_id": user_id, "gmail_account_id": email, "threads": limited_threads}
        agent = create_gmail_batch_agent(prompts, context)

        # Compose the user message for the agent
        import json
        threads_json = json.dumps(limited_threads, default=str)
        user_message = (
            f"=== BEGIN GMAIL THREADS JSON ===\n{threads_json}\n=== END GMAIL THREADS JSON ===\n\n"
            "Analyze these Gmail threads for high-value, actionable business opportunities, partnerships, and urgent matters. "
            "Return a JSON array of GmailBatchInsight objects as specified in the prompt."
        )

        response = await asyncio.to_thread(agent.run, user_message)
        output = extract_agent_output(response)
        response = output
        # Robust normalization: always return a list of dicts
        if isinstance(response, list):
            return [insight.dict() if hasattr(insight, 'dict') else dict(insight) for insight in response]
        elif hasattr(response, 'dict'):
            return [response.dict()]
        elif hasattr(response, 'content'):
            # Try to parse .content as JSON or dict/list
            import json
            try:
                content = response.content
                if isinstance(content, (list, dict)):
                    # If it's a list, wrap dicts if needed
                    if isinstance(content, list):
                        return [item.dict() if hasattr(item, 'dict') else dict(item) for item in content]
                    else:
                        return [content] if isinstance(content, dict) else [dict(content)]
                # Try to parse as JSON string
                parsed = json.loads(content)
                if isinstance(parsed, list):
                    return [item if isinstance(item, dict) else dict(item) for item in parsed]
                elif isinstance(parsed, dict):
                    return [parsed]
            except Exception:
                return [{"raw_content": str(response.content)}]
        elif isinstance(response, dict):
            return [response]
        elif isinstance(response, str):
            # Try to parse as JSON
            import json
            try:
                parsed = json.loads(response)
                if isinstance(parsed, list):
                    return [item if isinstance(item, dict) else dict(item) for item in parsed]
                elif isinstance(parsed, dict):
                    return [parsed]
            except Exception:
                return [{"raw_response": response}]
        else:
            # Fallback: wrap in a list as a dict
            return [{"raw_response": str(response)}]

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
        result = await asyncio.to_thread(agent.run,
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
        result = await asyncio.to_thread(agent.run,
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

@router.post("/account-insights-local", response_model=Dict[str, Any])
async def get_gmail_account_insights_local(request: GmailInsightsRequest):
    """
    Local synchronous Gmail account insights for testing.
    
    This endpoint runs the analysis synchronously without background tasks
    for easier local development and testing.
    
    Returns:
        Dict containing the analysis results in the new universal format
    """
    try:
        print(f"🧪 LOCAL_TEST: === SYNCHRONOUS GMAIL BATCH ANALYSIS ===")
        print(f"🧪 LOCAL_TEST: User ID: {request.user_id}")
        print(f"🧪 LOCAL_TEST: Gmail Account ID: {request.gmail_account_id}")
        print(f"🧪 LOCAL_TEST: Max threads: {request.max_threads}")
        logger.info(f"Running synchronous Gmail batch analysis for user {request.user_id}")
        
        # Generate a test task ID for consistency
        import uuid
        task_id = f"gmail-local-{uuid.uuid4().hex[:8]}"
        print(f"🧪 LOCAL_TEST: Generated task ID: {task_id}")
        
        # Run the batch analysis directly
        print(f"🧪 LOCAL_TEST: Starting batch analysis...")
        result = await run_gmail_batch_analysis(request)
        print(f"🧪 LOCAL_TEST: Batch analysis completed with status: {result.get('status')}")
        
        if result.get("status") == "success":
            print(f"🧪 LOCAL_TEST: Success! Data keys: {list(result.get('data', {}).keys())}")
            
            # Store the results in Convex for consistency
            try:
                print(f"🧪 LOCAL_TEST: Storing results in Convex...")
                from app.convex_toolkit.api.gmail_convex import store_gmail_batch_analysis
                await store_gmail_batch_analysis(
                    user_id=request.user_id,
                    gmail_account_id=request.gmail_account_id,
                    insights=result.get("data")
                )
                print(f"🧪 LOCAL_TEST: Results stored successfully in Convex")
            except Exception as store_error:
                print(f"🧪 LOCAL_TEST: WARNING - Failed to store in Convex: {str(store_error)}")
                # Don't fail the entire request if storage fails
            
            # Return the data directly for immediate testing
            return {
                "status": "success",
                "task_id": task_id,
                "data": result.get("data"),
                "message": "Analysis completed synchronously (local test mode)"
            }
        else:
            error_msg = result.get("error", "Unknown error occurred")
            print(f"🧪 LOCAL_TEST: Analysis failed: {error_msg}")
            
            return {
                "status": "error",
                "task_id": task_id,
                "error": error_msg,
                "message": "Analysis failed (local test mode)"
            }
        
    except Exception as e:
        error_msg = f"Exception in local Gmail batch analysis: {str(e)}"
        print(f"🧪 LOCAL_TEST: EXCEPTION: {error_msg}")
        logger.exception(error_msg)
        
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": str(e),
                "message": "Analysis failed with exception (local test mode)"
            }
        ) 