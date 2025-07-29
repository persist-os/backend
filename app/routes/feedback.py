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
        
        # Log the feedback submission
        logger.info(f"Feedback submitted by {userName} ({userEmail}): {type} - {title}")
        
        # Process uploaded screenshots
        screenshot_files = []
        for i in range(3):
            screenshot = locals().get(f'screenshot_{i}')
            if screenshot and screenshot.filename and screenshot.size > 0:
                content = await screenshot.read()
                screenshot_files.append({
                    "name": screenshot.filename,
                    "size": len(content),
                    "type": screenshot.content_type or "image/png",
                    "content": content
                })
                logger.info(f"Processed screenshot {i}: {screenshot.filename} ({len(content)} bytes)")
            else:
                logger.info(f"No screenshot {i} or empty file")
        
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
            "createdAt": datetime.now().isoformat()
        }
        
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
        "avatar_url": "https://heycontent.com/favicon.ico"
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
        "avatar_url": "https://heycontent.com/favicon.ico"  # Replace with your logo URL
    }
    
    async with aiohttp.ClientSession() as session:
        async with session.post(webhook_url, json=payload) as response:
            if response.status != 204:
                logger.error(f"Discord webhook failed: {response.status} - {await response.text()}")
                raise Exception(f"Discord webhook failed with status {response.status}")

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