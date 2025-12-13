from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional
import logging
import os
import json
import aiohttp
from datetime import datetime
import io
import httpx

from app.auth.auth_service import auth_service
from app.models.feedback_models import ChatMessageFeedbackRequest
from app.services.model_reward_calculator import normalize_rating
from app.background_jobs.job_triggers import (
    trigger_chat_model_feedback_with_rating,
    trigger_context_enrichment_feedback_with_rating,
)
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.utility.log_sanitizer import sanitize_user_id_for_log

logger = logging.getLogger(__name__)
router = APIRouter()

class FeedbackResponse(BaseModel):
    ok: bool
    message: str
    feedback_id: Optional[str] = None

@router.post("/submit", response_model=FeedbackResponse)
async def submit_feedback(
    request: Request,
    type: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    userEmail: str = Form(...),
    userName: str = Form(...),
    page: str = Form(...),
    userAgent: str = Form(...),
    timestamp: int = Form(...),
    screenshot_0: UploadFile = File(None),
    screenshot_1: UploadFile = File(None),
    screenshot_2: UploadFile = File(None)
):
    """
    Submit user feedback with optional Discord webhook notification.
    """
    try:
        # Get user ID from request state (set by auth middleware)
        user_id = getattr(request.state, "user_id", None)
        
        # Log the feedback submission (sanitize PII)
        user_hash = sanitize_user_id_for_log(user_id) if user_id else "anonymous"
        email_hash = sanitize_user_id_for_log(userEmail) if userEmail else "no-email"
        logger.info(f"Feedback submitted by user {user_hash} (email_hash: {email_hash[:8]}...): {type} - {title}")
        
        # Process uploaded screenshots
        screenshot_files = []
        for i in range(3):
            screenshot = locals().get(f'screenshot_{i}')
            if screenshot and screenshot.filename and screenshot.size > 0:
                content = await screenshot.read()
                
                # Upload screenshot to cloud storage and get URL
                try:
                    import aiohttp
                    import base64
                    
                    # Create form data for the cloud function
                    form_data = aiohttp.FormData()
                    form_data.add_field('file', content, filename=screenshot.filename, content_type=screenshot.content_type or "image/png")
                    
                    # Upload to cloud function
                    async with aiohttp.ClientSession() as session:
                        async with session.post(
                            'https://us-central1-content-454219.cloudfunctions.net/save_image',
                            data=form_data
                        ) as response:
                            if response.status == 200:
                                result = await response.json()
                                if result.get('success') and result.get('data', {}).get('url'):
                                    screenshot_files.append({
                                        "name": screenshot.filename,
                                        "size": len(content),
                                        "type": screenshot.content_type or "image/png",
                                        "url": result['data']['url']
                                    })
                                    logger.info(f"Uploaded screenshot {i}: {screenshot.filename} -> {result['data']['url']}")
                                else:
                                    logger.error(f"Cloud function returned error for screenshot {i}: {result}")
                                    # Fallback: store without URL
                                    screenshot_files.append({
                                        "name": screenshot.filename,
                                        "size": len(content),
                                        "type": screenshot.content_type or "image/png"
                                    })
                            else:
                                logger.error(f"Failed to upload screenshot {i}: HTTP {response.status}")
                                # Fallback: store without URL
                                screenshot_files.append({
                                    "name": screenshot.filename,
                                    "size": len(content),
                                    "type": screenshot.content_type or "image/png"
                                })
                except Exception as e:
                    logger.error(f"Error uploading screenshot {i}: {e}")
                    # Fallback: store without URL
                    screenshot_files.append({
                        "name": screenshot.filename,
                        "size": len(content),
                        "type": screenshot.content_type or "image/png"
                    })
            else:
                logger.info(f"No screenshot {i} or empty file")
        
        # Auto-assign priority based on content
        def get_priority_for_feedback(feedback_type: str, feedback_description: str) -> str:
            urgent_keywords = ['crash', 'broken', 'urgent', 'critical', 'error', 'fail', 'not working']
            high_keywords = ['bug', 'issue', 'problem']
            low_keywords = ['suggestion', 'nice to have', 'feature request', 'praise']
            
            text = feedback_description.lower()
            
            if any(keyword in text for keyword in urgent_keywords):
                return 'urgent'
            elif feedback_type == 'bug' or any(keyword in text for keyword in high_keywords):
                return 'high'
            elif feedback_type == 'praise' or any(keyword in text for keyword in low_keywords):
                return 'low'
            else:
                return 'medium'

        # Auto-assign team member based on type and priority
        def get_assignee_for_feedback(feedback_type: str, priority: str) -> str:
            if priority == 'urgent':
                return 'shreyash'  # Lead developer for urgent issues
            elif feedback_type == 'bug':
                return 'dev1'  # Developer for bugs
            elif feedback_type == 'feature_request':
                return 'designer'  # Designer for features
            else:
                return 'dev2'  # Default assignment

        auto_priority = get_priority_for_feedback(type, description)
        auto_assignee = get_assignee_for_feedback(type, auto_priority)

        # Store feedback in database (you can extend this to use Convex or another database)
        feedback_data = {
            "id": f"feedback_{timestamp}_{user_id or 'anonymous'}",
            "type": type,
            "title": title,
            "description": description,
            "userEmail": userEmail,
            "userName": userName,
            "page": page,
            "userAgent": userAgent,
            "timestamp": timestamp,
            "screenshots": screenshot_files,
            "userId": user_id,
            "priority": auto_priority,
            "assignedTo": auto_assignee,
            "createdAt": datetime.now().isoformat()
        }
        
        # Store in Convex database
        try:
            logger.info("Attempting to save feedback to Convex")
            discord_message_id = await save_to_convex(feedback_data)
            logger.info("Feedback saved to Convex successfully")
            # Update feedback_data with Discord message ID if we have it
            if discord_message_id:
                feedback_data["discordMessageId"] = discord_message_id
        except Exception as e:
            logger.error(f"Failed to save feedback to Convex: {e}")
            # Don't fail the request if Convex fails
        
        # TODO: Store in your preferred database (Convex, PostgreSQL, etc.)
        # For now, we'll just log it
        logger.info(f"Feedback data: {json.dumps({**feedback_data, 'screenshots': [{'name': s['name'], 'size': s['size'], 'type': s['type']} for s in screenshot_files]}, indent=2)}")
        
        # Send to Discord webhook if configured
        discord_webhook_url = os.getenv("DISCORD_FEEDBACK_WEBHOOK_URL")
        if discord_webhook_url:
            try:
                await send_to_discord_with_files(feedback_data, discord_webhook_url)
                logger.info("Feedback sent to Discord successfully")
            except Exception as e:
                logger.error(f"Failed to send feedback to Discord: {e}")
                # Don't fail the request if Discord fails
        
        return FeedbackResponse(
            ok=True,
            message="Feedback submitted successfully",
            feedback_id=feedback_data["id"]
        )
        
    except Exception as e:
        logger.exception(f"Error submitting feedback: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to submit feedback: {str(e)}")

async def send_to_discord_with_files(feedback_data: dict, webhook_url: str):
    """
    Send feedback to Discord webhook with file uploads.
    """
    color_map = {
        "bug": 0xFF0000,  # Red
        "feature_request": 0x0099FF,  # Blue
        "general": 0x808080,  # Gray
        "praise": 0x00FF00  # Green
    }
    
    # Create Discord embed
    embed = {
        "title": f"📝 New Feedback: {feedback_data['title']}",
        "description": feedback_data['description'][:2000],  # Discord limit
        "color": color_map.get(feedback_data['type'], 0x808080),
        "fields": [
            {
                "name": "Type",
                "value": feedback_data['type'].replace('_', ' ').title(),
                "inline": True
            },
            {
                "name": "User",
                "value": feedback_data['userName'],
                "inline": True
            },
            {
                "name": "Email",
                "value": feedback_data['userEmail'],
                "inline": True
            },
            {
                "name": "Page",
                "value": feedback_data['page'],
                "inline": True
            },
            {
                "name": "Screenshots",
                "value": f"{len(feedback_data['screenshots'])} attached" if feedback_data['screenshots'] else "None",
                "inline": True
            },
            {
                "name": "User ID",
                "value": feedback_data.get('userId', 'Anonymous'),
                "inline": True
            }
        ],
        "footer": {
            "text": "HeyContent Feedback System"
        },
        "timestamp": datetime.fromtimestamp(feedback_data['timestamp'] / 1000).isoformat()
    }
    
    # Add screenshots info if present
    if feedback_data['screenshots']:
        screenshot_info = "\n".join([
            f"• {s['name']} ({s['size']} bytes, {s['type']})"
            for s in feedback_data['screenshots']
        ])
        embed["fields"].append({
            "name": "Screenshot Details",
            "value": screenshot_info,
            "inline": False
        })
    
    # Prepare multipart form data for Discord
    data = aiohttp.FormData()
    data.add_field('payload_json', json.dumps({
        "embeds": [embed],
        "username": "HeyContent Feedback Bot",
        "avatar_url": "https://heycontext.co/favicon.ico"
    }))
    
    # Add files to the form data
    for i, screenshot in enumerate(feedback_data['screenshots']):
        if 'content' in screenshot:
            data.add_field(
                f'files[{i}]',
                io.BytesIO(screenshot['content']),
                filename=screenshot['name'],
                content_type=screenshot['type']
            )
            logger.info(f"Added file to Discord: {screenshot['name']} ({len(screenshot['content'])} bytes)")
        else:
            logger.warning(f"Screenshot {i} missing content")
    
    async with aiohttp.ClientSession() as session:
        async with session.post(webhook_url, data=data) as response:
            if response.status != 204:
                logger.error(f"Discord webhook failed: {response.status} - {await response.text()}")
                raise Exception(f"Discord webhook failed with status {response.status}")

async def save_to_convex(feedback_data: dict) -> str:
    """
    Save feedback to Convex database.
    Returns Discord message ID if available.
    """
    try:
        # Import the convex toolkit
        from app.convex_toolkit.api.base import call_convex_api
        
        # Prepare the data for Convex
        convex_data = {
            "type": feedback_data['type'],
            "title": feedback_data['title'],
            "description": feedback_data['description'],
            "userEmail": feedback_data['userEmail'],
            "userName": feedback_data['userName'],
            "page": feedback_data['page'],
            "userAgent": feedback_data['userAgent'],
            "timestamp": feedback_data['timestamp'],
            "userId": feedback_data.get('userId'),
            "priority": feedback_data.get('priority', 'medium'),
            "assignedTo": feedback_data.get('assignedTo'),
            "screenshots": [
                {
                    "name": s['name'],
                    "size": s['size'],
                    "type": s['type'],
                    **({"url": s['url']} if s.get('url') else {})
                }
                for s in feedback_data['screenshots']
            ],
        }
        
        # Only add discordMessageId if it's not None/null
        discord_message_id = feedback_data.get('discordMessageId')
        if discord_message_id:
            convex_data["discordMessageId"] = discord_message_id

        # Call Convex mutation using the toolkit
        logger.info(f"Sending data to Convex: {convex_data}")
        result = await call_convex_api(
            path="api/feedback/createFeedback",
            method="POST",
            args=convex_data
        )
        
        logger.info(f"Convex response: {result}")
        
        if result.get("success"):
            logger.info(f"Feedback saved to Convex successfully")
            return feedback_data.get('discordMessageId', '')
        else:
            logger.error(f"Convex API failed: {result.get('error')}")
            return ''
                
    except Exception as e:
        logger.error(f"Error saving to Convex: {e}")
        return ''

async def send_to_discord(feedback_data: dict, webhook_url: str):
    """
    Send feedback to Discord webhook with rich embed formatting (legacy function).
    """
    color_map = {
        "bug": 0xFF0000,  # Red
        "feature_request": 0x0099FF,  # Blue
        "general": 0x808080,  # Gray
        "praise": 0x00FF00  # Green
    }
    
    # Create Discord embed
    embed = {
        "title": f"📝 New Feedback: {feedback_data['title']}",
        "description": feedback_data['description'][:2000],  # Discord limit
        "color": color_map.get(feedback_data['type'], 0x808080),
        "fields": [
            {
                "name": "Type",
                "value": feedback_data['type'].replace('_', ' ').title(),
                "inline": True
            },
            {
                "name": "User",
                "value": feedback_data['userName'],
                "inline": True
            },
            {
                "name": "Email",
                "value": feedback_data['userEmail'],
                "inline": True
            },
            {
                "name": "Page",
                "value": feedback_data['page'],
                "inline": True
            },
            {
                "name": "Screenshots",
                "value": f"{len(feedback_data['screenshots'])} attached" if feedback_data['screenshots'] else "None",
                "inline": True
            },
            {
                "name": "User ID",
                "value": feedback_data.get('userId', 'Anonymous'),
                "inline": True
            }
        ],
        "footer": {
            "text": "HeyContent Feedback System"
        },
        "timestamp": datetime.fromtimestamp(feedback_data['timestamp'] / 1000).isoformat()
    }
    
    # Add screenshots info if present
    if feedback_data['screenshots']:
        screenshot_info = "\n".join([
            f"• {s['name']} ({s['size']} bytes, {s['type']})"
            for s in feedback_data['screenshots']
        ])
        embed["fields"].append({
            "name": "Screenshot Details",
            "value": screenshot_info,
            "inline": False
        })
    
    payload = {
        "embeds": [embed],
        "username": "HeyContent Feedback Bot",
        "avatar_url": "https://heycontext.co/favicon.ico"  # Replace with your logo URL
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.post(webhook_url, json=payload) as response:
            if response.status != 204:
                logger.error(f"Discord webhook failed: {response.status} - {await response.text()}")
                raise Exception(f"Discord webhook failed with status {response.status}")

@router.post("/chat_message")
async def submit_chat_message_feedback(
    request: ChatMessageFeedbackRequest,
    http_request: Request
):
    """
    Submit chat message feedback with star rating.
    
    Updates both model selection MAB and context enrichment MAB systems.
    Follows Pattern 1: The Full-Stack API Call (Gold Standard).
    
    Flow:
    1. Authenticate user
    2. Store feedback in Convex (via createContentFeedback)
    3. Trigger model selection feedback job (with rating)
    4. Trigger context enrichment feedback job (with rating, if context_decision_id provided)
    5. Return success with job IDs
    """
    try:
        # Step 1: Auth (LAW II: API Integration)
        auth_result = await auth_service.authenticate_request(http_request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        # Step 2: Validation (Pydantic auto-validates request body)
        # request is already validated by Pydantic
        
        # Step 3: Store feedback in Convex via createContentFeedback mutation
        feedback_content_snapshot = {
            "messageContent": "",  # Not needed for feedback storage
            "conversationId": request.conversation_id,
            "messageRole": "assistant",
            "messageIndex": request.message_index,  # NEW - exact message index for chat
            "enrichment_metadata": {
                "model_selection_decision_id": request.decision_id,
                "decision_id": request.context_decision_id,  # Context enrichment decision ID
            }
        }
        
        try:
            # Build args dict, omitting None values to avoid validation errors
            feedback_args = {
                "entityType": "chat_message",
                "entityId": request.message_id,
                "rating": request.rating,
                "userId": user_id,
                "contentSnapshot": feedback_content_snapshot,
            }
            if request.feedback_text:
                feedback_args["feedbackText"] = request.feedback_text
            # Omit projectId and widgetId if None (optional fields)
            
            feedback_response = await call_convex_api(
                path="api/feedback/content",
                method="POST",
                args=feedback_args
            )
            
            # HTTP endpoint returns { success: true, feedbackId }
            # unwrap_convex_response now handles feedbackId extraction (returns string ID)
            feedback_result = unwrap_convex_response(feedback_response, context="createContentFeedback")
            if feedback_result.success and feedback_result.data:
                # unwrapper returns feedbackId as string when context="createContentFeedback"
                feedback_id = feedback_result.data if isinstance(feedback_result.data, str) else None
                # Fallback: if unwrapper returned dict, extract feedbackId
                if not feedback_id and isinstance(feedback_result.data, dict):
                    feedback_id = feedback_result.data.get("feedbackId")
            else:
                feedback_id = None
            feedback_text = request.feedback_text  # Extract text feedback
        except Exception as e:
            logger.error(f"[ChatFeedback] Failed to store feedback in Convex: {e}", exc_info=True)
            feedback_id = None
            feedback_text = request.feedback_text  # Still extract text feedback even if storage failed
            # Continue even if feedback storage fails - jobs still need to be triggered
        
        # Step 3.5: Directly link feedback to decisions (synchronous, immediate)
        # This happens before background jobs to ensure decisions are updated immediately
        if feedback_id and feedback_result.success:
            # Normalize rating to final_reward (1→0.0, 5→1.0)
            final_reward = normalize_rating(request.rating) if request.rating else None
            
            # Update model selection decision (if decision_id exists)
            if request.decision_id:
                try:
                    from app.convex_toolkit.api.chat_model_selection_convex import update_decision_with_feedback
                    await update_decision_with_feedback(
                        decision_id=request.decision_id,
                        feedback_id=feedback_id,
                        rating=request.rating,
                        final_reward=final_reward,
                        feedback_text=request.feedback_text,
                    )
                    logger.info(
                        f"[ChatFeedback] ✅ Linked feedback {feedback_id} to model selection decision {request.decision_id}"
                    )
                except Exception as e:
                    logger.error(
                        f"[ChatFeedback] Failed to update model selection decision: {e}",
                        exc_info=True
                    )
            
            # Update context enrichment decision (if context_decision_id exists)
            if request.context_decision_id:
                try:
                    from app.convex_toolkit.api.context_enrichment_convex import update_decision_with_feedback
                    await update_decision_with_feedback(
                        decision_id=request.context_decision_id,
                        feedback_id=feedback_id,
                        rating=request.rating,
                        final_reward=final_reward,
                        feedback_text=request.feedback_text,
                    )
                    logger.info(
                        f"[ChatFeedback] ✅ Linked feedback {feedback_id} to context enrichment decision {request.context_decision_id}"
                    )
                except Exception as e:
                    logger.error(
                        f"[ChatFeedback] Failed to update context enrichment decision: {e}",
                        exc_info=True
                    )
        
        # Step 4: Trigger model selection feedback job (with rating)
        # Background jobs can still run for MAB Bayesian updates, but linking happens synchronously above
        model_feedback_job_id = None
        try:
            model_feedback_job_id = await trigger_chat_model_feedback_with_rating(
                user_id=user_id,
                decision_id=request.decision_id,
                rating=request.rating,
                feedback_text=feedback_text,
                feedback_id=feedback_id,  # NEW: Pass feedback ID
            )
        except Exception as e:
            logger.error(f"[ChatFeedback] Failed to trigger model selection feedback job: {e}", exc_info=True)
        
        # Step 5: Trigger context enrichment feedback job (with rating, if context_decision_id provided)
        context_feedback_job_id = None
        if request.context_decision_id:
            try:
                # Use message_index from request, or fetch from decision if missing
                message_index = request.message_index
                if message_index is None:
                    # Fetch from decision as fallback
                    try:
                        from app.convex_toolkit.api.context_enrichment_convex import get_decision_by_id
                        decision_result = await get_decision_by_id(user_id, request.context_decision_id)
                        # Extract decision from nested response structure
                        decision = decision_result.get("decision") or decision_result.get("data") or decision_result
                        if decision and decision.get("messageIndex") is not None:
                            message_index = decision.get("messageIndex")
                            logger.info(
                                f"[ChatFeedback] Fetched message_index={message_index} from decision {request.context_decision_id}"
                            )
                        else:
                            logger.warning(
                                f"[ChatFeedback] Decision {request.context_decision_id} has no messageIndex, "
                                f"feedback may not link correctly. Decision keys: {list(decision.keys()) if decision else 'None'}"
                            )
                    except Exception as e:
                        logger.error(
                            f"[ChatFeedback] Failed to fetch message_index from decision: {e}",
                            exc_info=True
                        )
                        # Continue without message_index - executor may handle it
                
                context_feedback_job_id = await trigger_context_enrichment_feedback_with_rating(
                    user_id=user_id,
                    decision_id=request.context_decision_id,
                    conversation_id=request.conversation_id,
                    message_index=message_index,  # May be None, executor will handle
                    rating=request.rating,
                    feedback_text=feedback_text,  # NEW: Pass feedback text
                    feedback_id=feedback_id,  # NEW: Pass feedback ID
                    agent_type="chat"
                )
            except Exception as e:
                logger.error(f"[ChatFeedback] Failed to trigger context enrichment feedback job: {e}", exc_info=True)
        
        jobs_triggered = []
        if model_feedback_job_id:
            jobs_triggered.append({"type": "model_selection", "job_id": model_feedback_job_id})
        if context_feedback_job_id:
            jobs_triggered.append({"type": "context_enrichment", "job_id": context_feedback_job_id})
        
        return {
            "success": True,
            "feedback_id": feedback_id,
            "jobs_triggered": jobs_triggered
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ChatFeedback] Failed to submit feedback: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to submit feedback: {str(e)}")


@router.post("/learn_from_correction")
async def learn_from_correction(
    request: Request,
    result_id: str,
    correction: dict,
    agent_type: str = "chat",
    input_data: Optional[str] = None
):
    """
    Learn from user correction using Crystal OS (Phase 5).
    
    Records correction for learning - enables learning from corrections across requests.
    Feature-flagged: Only works if ENABLE_CRYSTAL_OS=true.
    
    Args:
        result_id: Result ID from previous execution
        correction: Correction data dict (e.g., {"tone": "empathetic", "accuracy": "high"})
        agent_type: Agent type identifier (default: "chat")
        input_data: Original input (optional, extracted from result if not provided)
    
    Returns:
        Success response with learning status
    """
    try:
        # Step 1: Auth (LAW II: API Integration)
        auth_result = await auth_service.authenticate_request(request)
        user_id = auth_result.get("user_id") if isinstance(auth_result, dict) else str(auth_result)
        
        if not user_id:
            raise HTTPException(status_code=401, detail="User not authenticated")
        
        # Step 2: Check feature flag
        from app.config import ENABLE_CRYSTAL_OS
        if not ENABLE_CRYSTAL_OS:
            raise HTTPException(
                status_code=503,
                detail="Crystal OS learning is disabled. Set ENABLE_CRYSTAL_OS=true to enable."
            )
        
        # Step 3: Import Crystal OS (may not be installed)
        try:
            from crystal import Crystal
        except ImportError:
            raise HTTPException(
                status_code=503,
                detail="Crystal OS package not available. Install with: pip install crystal-os"
            )
        
        # Step 4: Call Crystal.learn_from_correction()
        try:
            await Crystal.learn_from_correction(
                user_id=user_id,
                agent_type=agent_type,
                result_or_id=result_id,
                correction=correction,
                input_data=input_data
            )
            
            return {
                "success": True,
                "message": "Correction recorded for learning",
                "user_id": sanitize_user_id_for_log(user_id),
                "agent_type": agent_type
            }
        except Exception as e:
            logger.error(f"[CrystalOS] Failed to learn from correction: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to record correction: {str(e)}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CrystalOS] Error in learn_from_correction: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to learn from correction: {str(e)}")


@router.get("/health")
async def feedback_health_check():
    """
    Health check endpoint for feedback system.
    """
    return {
        "status": "healthy",
        "service": "feedback",
        "discord_webhook_configured": bool(os.getenv("DISCORD_FEEDBACK_WEBHOOK_URL"))
    } 