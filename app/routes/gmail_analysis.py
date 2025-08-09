"""
Gmail Batch Analysis API

This module provides endpoints for analyzing Gmail data and generating insights
about communication patterns, email engagement, and productivity opportunities.

Note: Status tracking is handled via Convex real-time subscriptions.
The frontend uses useQuery hooks to get real-time status updates directly
from the database without polling REST endpoints.
"""
from fastapi import APIRouter, Request, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List
from app.convex_toolkit.api.base import call_convex_api
import logging
import httpx
from datetime import datetime
from app.utility.util_functions import load_prompt
from app.utility.task_enqueue import enqueue_batch_analysis_task
from app.config import CONVEX_HTTP_URL
from app.agents.gmail.gmail_batch_analysis_agent import create_gmail_batch_agent
import asyncio
from app.utility.util_functions import extract_agent_output
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona, format_user_info

router = APIRouter(prefix="/gmail", tags=["Gmail"])

# Background task router (no prefix needed)
background_router = APIRouter(
    tags=["Gmail"],  
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)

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

class ThreadAnalysisRequest(BaseModel):
    thread_id: str = Field(..., description="The Gmail thread ID to analyze")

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
        # Return a user-friendly error
        return {
            "status": "failed",
            "task_id": task_id,
            "error": "Sorry, something went wrong while analyzing your Gmail data. Please try again later or contact support if the problem persists.",
            "details": str(e)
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

        # Limit threads based on analysis depth and max_threads
        limited_threads = threads[:max_threads]
        logger.info(f"📊 Analyzing {len(limited_threads)} threads (limited from {len(threads)} total)")

        # Load prompts for Gmail batch analysis
        prompts = {
            'instructions': load_prompt("gmail_batch/instructions"),
            'description': load_prompt("gmail_batch/description"),
        }

        # Fetch user info and inject into context
        user_info = await get_user_info_and_persona(user_id)
        context = {"user_id": user_id, "gmail_account_id": email, "threads": limited_threads, "user_info": user_info}
        agent = create_gmail_batch_agent(prompts, context)

        # Compose the user message for the agent
        import json
        threads_json = json.dumps(limited_threads, default=str)
        user_message = (
            f"=== BEGIN GMAIL THREADS JSON ===\n{threads_json}\n=== END GMAIL THREADS JSON ===\n\n"
            "Analyze these Gmail threads for high-value, actionable business opportunities, partnerships, and urgent matters. "
            "Return a JSON array of GmailBatchInsight objects as specified in the prompt."
        )
        # Inject user info into the message for the agent
        user_message = format_user_info(user_message, user_info)

        response = await asyncio.to_thread(agent.run, user_message)
        output = extract_agent_output(response)
        response = output
        # Robust normalization: always return a list of dicts
        if isinstance(response, list):
            insights = [insight.dict() if hasattr(insight, 'dict') else dict(insight) for insight in response]
        elif hasattr(response, 'dict'):
            insights = [response.dict()]
        elif hasattr(response, 'content'):
            # Try to parse .content as JSON or dict/list
            import json
            try:
                content = response.content
                if isinstance(content, (list, dict)):
                    # If it's a list, wrap dicts if needed
                    if isinstance(content, list):
                        insights = [item.dict() if hasattr(item, 'dict') else dict(item) for item in content]
                    else:
                        insights = [content] if isinstance(content, dict) else [dict(content)]
                else:
                    # Try to parse as JSON string
                    parsed = json.loads(content)
                    if isinstance(parsed, list):
                        insights = [item if isinstance(item, dict) else dict(item) for item in parsed]
                    elif isinstance(parsed, dict):
                        insights = [parsed]
                    else:
                        insights = [{"raw_content": str(response.content)}]
            except Exception:
                insights = [{"raw_content": str(response.content)}]
        elif isinstance(response, dict):
            insights = [response]
        elif isinstance(response, str):
            # Try to parse as JSON
            import json
            try:
                parsed = json.loads(response)
                if isinstance(parsed, list):
                    insights = [item if isinstance(item, dict) else dict(item) for item in parsed]
                elif isinstance(parsed, dict):
                    insights = [parsed]
                else:
                    insights = [{"raw_response": response}]
            except Exception:
                insights = [{"raw_response": response}]
        else:
            # Fallback: wrap in a list as a dict
            insights = [{"raw_response": str(response)}]

        # --- PATCH: Enrich relatedItems with subject/date from threads ---
        # Build lookup tables for threadId/messageId to subject/date
        thread_lookup = {}
        message_lookup = {}
        for thread in limited_threads:
            # Thread-level
            thread_id = thread.get('id') or thread.get('threadId')
            thread_subject = None
            thread_date = None
            # Try to get subject/date from thread-level or first message
            if 'data' in thread:
                data = thread['data']
                if isinstance(data, dict):
                    thread_subject = data.get('subject')
                    thread_date = data.get('date')
                    # If not present, try first message
                    messages = data.get('messages')
                    if isinstance(messages, list) and messages:
                        first_msg = messages[0]
                        if not thread_subject:
                            thread_subject = first_msg.get('subject')
                        if not thread_date:
                            thread_date = first_msg.get('date')
                        # Build message lookup
                        for msg in messages:
                            msg_id = msg.get('id') or msg.get('messageId')
                            if msg_id:
                                message_lookup[msg_id] = {
                                    'subject': msg.get('subject'),
                                    'date': msg.get('date')
                                }
            if thread_id:
                thread_lookup[thread_id] = {
                    'subject': thread_subject,
                    'date': thread_date
                }

        # Patch each insight's relatedItems
        for insight in insights:
            if 'relatedItems' in insight and isinstance(insight['relatedItems'], list):
                for item in insight['relatedItems']:
                    # Try threadId first
                    thread_id = item.get('threadId') or item.get('thread_id')
                    message_id = item.get('messageId') or item.get('message_id')
                    if thread_id and thread_id in thread_lookup:
                        item['subject'] = thread_lookup[thread_id]['subject']
                        item['date'] = thread_lookup[thread_id]['date']
                    elif message_id and message_id in message_lookup:
                        item['subject'] = message_lookup[message_id]['subject']
                        item['date'] = message_lookup[message_id]['date']
        # --- END PATCH ---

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

def get_user_id(request: Request) -> str:
    """Extract user ID from request state (set by authentication middleware)."""
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not authenticated"
        )
    return user_id

def extract_thread_summary_from_insight(insight: Dict[str, Any]) -> Dict[str, Any]:
    """Extract thread summary from sourceDetails and add as top-level field."""
    if not isinstance(insight, dict):
        return insight
    
    # Check if this has a raw_response field (from agent string response)
    if 'raw_response' in insight:
        import json
        import re
        
        raw_response = insight['raw_response']
        
        # Clean up markdown code blocks
        cleaned_response = re.sub(r'```json\s*', '', raw_response)
        cleaned_response = re.sub(r'```\s*$', '', cleaned_response)
        cleaned_response = cleaned_response.strip()
        
        try:
            # Parse the JSON
            parsed_data = json.loads(cleaned_response)
            
            # If it's an array, take the first item
            if isinstance(parsed_data, list) and len(parsed_data) > 0:
                actual_insight = parsed_data[0]
            elif isinstance(parsed_data, dict):
                actual_insight = parsed_data
            else:
                return insight
            
            # Now extract thread summary from the actual insight
            return extract_thread_summary_from_actual_insight(actual_insight)
            
        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"Failed to parse raw_response: {e}")
            return insight
    else:
        # Handle direct insight format
        return extract_thread_summary_from_actual_insight(insight)

def extract_thread_summary_from_actual_insight(insight: Dict[str, Any]) -> Dict[str, Any]:
    """Extract thread summary from sourceDetails in the actual insight data."""
    if not isinstance(insight, dict):
        return insight
    
    # Make a copy to avoid modifying the original
    cleaned_insight = insight.copy()
    
    source_details = insight.get('sourceDetails', [])
    if isinstance(source_details, list):
        thread_summary = None
        cleaned_source_details = []
        
        for detail in source_details:
            if isinstance(detail, str) and detail.startswith('Thread Summary: '):
                # Extract the summary text after "Thread Summary: "
                thread_summary = detail[len('Thread Summary: '):]
            else:
                # Keep all other source details
                cleaned_source_details.append(detail)
        
        # Add threadSummary as top-level field if found
        if thread_summary:
            cleaned_insight['threadSummary'] = thread_summary
        
        # Update sourceDetails with cleaned list
        cleaned_insight['sourceDetails'] = cleaned_source_details
    
    return cleaned_insight

@router.post("/thread-analysis", response_model=Dict[str, Any])
async def analyze_gmail_thread(request: ThreadAnalysisRequest, http_request: Request):
    """
    Analyze a specific Gmail thread and generate AI insights.
    
    This endpoint fetches a single Gmail thread by ID and generates
    strategic insights using the existing Gmail batch analysis agent.
    """
    try:
        # Extract user_id from authenticated request
        user_id = get_user_id(http_request)
        logger.info(f"Starting thread analysis for user {user_id}, thread {request.thread_id}")
        
        # Import the Gmail toolkit to get the thread
        from app.gmail_toolkit.core import GmailToolkit
        
        gmail_toolkit = GmailToolkit()
        
        # Fetch the specific thread
        thread_data = await gmail_toolkit.get_thread(user_id, request.thread_id)
        
        if "error" in thread_data:
            logger.error(f"Failed to fetch thread {request.thread_id}: {thread_data['error']}")
            return JSONResponse(
                status_code=404,
                content={
                    "status": "error",
                    "error": f"Thread not found or access denied: {thread_data['error']}"
                }
            )
        
        # Convert the single thread to the format expected by the analysis function
        # The thread data comes from Gmail API, so we need to format it like the batch analysis expects
        formatted_thread = {
            "id": thread_data.get("id"),
            "threadId": thread_data.get("id"),
            "data": {
                "subject": None,
                "date": None,
                "messages": thread_data.get("messages", [])
            }
        }
        
        # Try to get subject and date from the first message
        if thread_data.get("messages"):
            first_message = thread_data["messages"][0]
            # Extract subject from headers
            for header in first_message.get("payload", {}).get("headers", []):
                if header.get("name") == "Subject":
                    formatted_thread["data"]["subject"] = header.get("value")
                    break
            
            # Get date from headers
            for header in first_message.get("payload", {}).get("headers", []):
                if header.get("name") == "Date":
                    formatted_thread["data"]["date"] = header.get("value")
                    break
        
        # Create a list with just this thread for the analysis function
        threads = [formatted_thread]
        
        # Get the user's Gmail account ID (email) from their profile
        # We'll get this from the Gmail service which fetches the account profile
        from app.gmail_toolkit.gmail_service import GmailService
        from app.gmail_toolkit.credentials import get_gmail_credentials
        from googleapiclient.discovery import build
        
        try:
            # Get Gmail credentials and build service
            credentials = await get_gmail_credentials(user_id)
            service = build('gmail', 'v1', credentials=credentials)
            
            # Get Gmail profile to get the email address
            account = service.users().getProfile(userId='me').execute()
            gmail_account_id = account.get('emailAddress') or account.get('email')
            
            if not gmail_account_id:
                logger.error(f"Could not get Gmail account email for user {user_id}")
                return JSONResponse(
                    status_code=400,
                    content={
                        "status": "error",
                        "error": "Could not retrieve Gmail account email. Please ensure your Gmail account is connected."
                    }
                )
                
            logger.info(f"Retrieved Gmail account email: {gmail_account_id}")
            
        except Exception as e:
            logger.error(f"Failed to get Gmail account email for user {user_id}: {str(e)}")
            return JSONResponse(
                status_code=400,
                content={
                    "status": "error",
                    "error": "Could not retrieve Gmail account email. Please ensure your Gmail account is connected and try again."
                }
            )
        
        # Use the existing analysis function
        insights = await analyze_gmail_data(user_id, gmail_account_id, threads, 1)
        
        if not insights:
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "error": "Failed to generate insights for the thread"
                }
            )
        
        # Return the first insight (since we only analyzed one thread)
        insight = insights[0] if insights else {
            "platform": "gmail",
            "title": "Thread Analysis Complete",
            "impact": "Analysis completed for the specified thread",
            "whyNow": ["Thread analysis requested"],
            "actionSteps": ["Review the generated insights"],
            "expectedOutcome": "Better understanding of the thread content",
            "sourceDetails": [f"Thread ID: {request.thread_id}"],
            "relatedItems": [],
            "threadDetails": [{"threadId": request.thread_id}],
            "confidence": 100,
            "timing": "immediate"
        }
        
        # Extract thread summary and clean the insight
        cleaned_insight = extract_thread_summary_from_insight(insight)
        
        # Store analysis in Convex
        try:
            from app.convex_toolkit.api.base import call_convex_api
            
            convex_result = await call_convex_api(
                "/api/mutation/storeGmailThreadAnalysis",
                method="POST",
                args={
                    "userId": user_id,
                    "threadId": request.thread_id,
                    "analysis": cleaned_insight
                }
            )
            
            if convex_result.get("success"):
                logger.info(f"Successfully stored analysis in Convex for thread {request.thread_id}")
            else:
                logger.warning(f"Failed to store analysis in Convex for thread {request.thread_id}: {convex_result.get('error')}")
                
        except Exception as e:
            logger.error(f"Error storing analysis in Convex for thread {request.thread_id}: {str(e)}")
        
        logger.info(f"Successfully analyzed thread {request.thread_id}")
        
        # Return the cleaned insight directly (no wrapper)
        return cleaned_insight
        
    except Exception as e:
        error_msg = f"An unexpected error occurred while analyzing thread: {str(e)}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": error_msg}
        )