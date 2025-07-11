"""
Gmail Refresh API

Clean, modular Gmail processing endpoints for partnership opportunity discovery.
Optimized for Google Cloud Run with Redis caching and production-ready architecture.

RECOMMENDED FLOW:
- `/smart-refresh` - Single optimized endpoint for complete Gmail processing
- Health monitoring endpoints for Cloud Run

LEGACY MULTI-STEP FLOW (for progress tracking):  
- `/fetch-emails`, `/analyze-emails`, `/store-emails`, `/finalize-emails`
- `/reprocess-emails` - Reprocessing with learning
"""

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
import logging
from typing import Dict, Any, Optional

from ..gmail_toolkit.processing import GmailProcessor
from ..gmail_toolkit.gmail_service import GmailService
from ..utility.health_monitor import get_system_health, get_performance_metrics
from ..gmail_toolkit.gmail_labeling import (
    detect_user_label_feedback,
    learn_from_user_behavior
)
from ..gmail_toolkit.credentials import get_gmail_credentials
from googleapiclient.discovery import build

router = APIRouter(prefix="/gmail", tags=["Gmail"])
logger = logging.getLogger(__name__)

# Initialize services
gmail_processor = GmailProcessor()
gmail_service = GmailService()

# ==============================================================================
# MAIN ENDPOINTS
# ==============================================================================

def _get_user_id(request: Request) -> Optional[str]:
    """Extract user_id from request state or body."""
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return user_id
    
    # Fallback to reading from request body
    try:
        import asyncio
        # Create a future to handle async body reading in sync context
        # This is handled properly in the actual endpoint methods
        return None
    except Exception:
        return None


@router.post("/smart-refresh")
async def smart_refresh_emails(request: Request):
    """
    Optimized single-endpoint Gmail processing that:
    1. Learns from user behavior 2. Fetches unprocessed emails (cached)
    3. Classifies with AI + persona 4. Stores categorized emails
    5. Applies labels and marks as processed
    """
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
                max_threads = body.get("max_threads", 200)
            except Exception:
                user_id = None
                max_threads = 200
        else:
            max_threads = 200
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        result = await gmail_processor.smart_refresh_workflow(user_id, max_threads)
        return result
        
    except Exception as e:
        logger.exception(f"[SMART REFRESH] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ==============================================================================
# SEQUENTIAL PROCESSING ENDPOINTS (Legacy support)
# ==============================================================================

@router.post("/fetch-emails")
async def fetch_emails(request: Request):
    """Step 1: Fetch Gmail threads and filter processed messages."""
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception:
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        result = await gmail_processor.sequential_fetch_workflow(user_id)
        return result
        
    except Exception as e:
        logger.exception(f"[FETCH EMAILS] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/analyze-emails")  
async def analyze_emails(request: Request):
    """Step 2: Run AI classification on fetched emails using user persona."""
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception:
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        result = await gmail_processor.sequential_analyze_workflow(user_id)
        return result
        
    except Exception as e:
        logger.exception(f"[ANALYZE EMAILS] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/store-emails")
async def store_emails(request: Request):
    """Step 3: Store analyzed emails and threads in Convex."""
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception:
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        result = await gmail_processor.sequential_store_workflow(user_id)
        return result
        
    except Exception as e:
        logger.exception(f"[STORE EMAILS] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/finalize-emails")
async def finalize_emails(request: Request):
    """Step 4: Apply labels, mark as processed, and cleanup."""
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception:
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        result = await gmail_processor.sequential_finalize_workflow(user_id)
        return result
        
    except Exception as e:
        logger.exception(f"[FINALIZE EMAILS] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/reprocess-emails")
async def reprocess_emails(request: Request):
    """Reprocess emails with learning and optional filtering."""
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
                max_threads = body.get("max_threads", 200)
                force_reprocess = body.get("force_reprocess", False)
                category_filter = body.get("category_filter", None)
            except Exception:
                user_id = None
                max_threads = 200
                force_reprocess = False
                category_filter = None
        else:
            max_threads = 200
            force_reprocess = False
            category_filter = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        result = await gmail_processor.reprocess_workflow(
            user_id, max_threads, force_reprocess, category_filter
        )
        return result
        
    except Exception as e:
        logger.exception(f"[REPROCESS EMAILS] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ==============================================================================
# LEARNING AND FEEDBACK ENDPOINTS
# ==============================================================================

@router.post("/learn-from-user-behavior")
async def learn_from_user_behavior_endpoint(request: Request):
    """Analyze user label modifications to learn from their corrections."""
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
            except Exception:
                user_id = None
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        learning_result = await gmail_service.process_user_learning(user_id)
        
        return {
            "status": "success",
            "step": "learning_complete",
            "learning_result": learning_result,
            "message": f"📚 Analyzed user behavior and detected {learning_result.get('feedback_count', 0)} learning signals!"
        }
        
    except Exception as e:
        logger.exception(f"[LEARNING] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


@router.post("/detect-user-feedback")
async def detect_user_feedback_endpoint(request: Request):
    """Detect specific user feedback on processed messages."""
    try:
        user_id = getattr(request.state, "user_id", None)
        if not user_id:
            try:
                body = await request.json()
                user_id = body.get("user_id")
                message_ids = body.get("message_ids", [])
            except Exception:
                user_id = None
                message_ids = []
        else:
            message_ids = []
        
        if not user_id:
            raise HTTPException(status_code=400, detail="No user_id provided")
        
        # Get Gmail credentials and service
        credentials = await get_gmail_credentials(user_id)
        service = build('gmail', 'v1', credentials=credentials)
        
        # If no specific message IDs provided, get all processed messages
        if not message_ids:
            from ..gmail_toolkit.gmail_labeling import ensure_processed_label_exists, get_processed_message_ids
            processed_label_id = await ensure_processed_label_exists(service)
            processed_message_ids = list(await get_processed_message_ids(service, processed_label_id))
        else:
            processed_message_ids = message_ids
        
        # Detect user feedback
        feedback = await detect_user_label_feedback(service, processed_message_ids)
        
        return {
            "status": "success",
            "step": "feedback_detected",
            "processed_messages_checked": len(processed_message_ids),
            "feedback": feedback,
            "feedback_summary": {k: len(v) for k, v in feedback.items()},
            "message": f"🔍 Checked {len(processed_message_ids)} messages and found {sum(len(v) for v in feedback.values())} feedback signals!"
        }
        
    except Exception as e:
        logger.exception(f"[FEEDBACK] Error for user {getattr(request.state, 'user_id', 'unknown')}")
        return JSONResponse(status_code=500, content={"status": "error", "error": str(e)})


# ==============================================================================
# HEALTH AND MONITORING ENDPOINTS 
# ==============================================================================

@router.get("/health")
async def health_check():
    """Health check endpoint optimized for Cloud Run health probes."""
    return await get_system_health()


@router.get("/metrics")
async def get_metrics():
    """Performance metrics endpoint for monitoring Gmail processing."""
    return await get_performance_metrics()

# ==============================================================================
