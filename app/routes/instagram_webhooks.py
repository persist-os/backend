from fastapi import APIRouter, Request, HTTPException, status, Query, Body
from fastapi.responses import PlainTextResponse, JSONResponse
import logging
import hmac
import hashlib
import json
import os
from typing import Dict, Any, Optional
from app.convex_toolkit.api.insta_convex import (
    append_comment_to_instagram_post,
    store_instagram_story_insights
)
import time

router = APIRouter(tags=["Instagram Webhooks"])
logger = logging.getLogger(__name__)

# Get Instagram App Secret from environment
INSTAGRAM_APP_SECRET = os.getenv("INSTAGRAM_APP_SECRET")
WEBHOOK_VERIFY_TOKEN = os.getenv("INSTAGRAM_WEBHOOK_VERIFY_TOKEN", "your_verify_token_here")

def verify_webhook_signature(payload: bytes, signature: str) -> bool:
    """
    Verify the webhook signature using Instagram App Secret.
    """
    if not INSTAGRAM_APP_SECRET:
        logger.error("INSTAGRAM_APP_SECRET not configured")
        return False
    
    # Remove 'sha256=' prefix if present
    if signature.startswith('sha256='):
        signature = signature[7:]
    
    # Calculate expected signature
    expected_signature = hmac.new(
        INSTAGRAM_APP_SECRET.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    
    # Compare signatures
    return hmac.compare_digest(signature, expected_signature)

@router.get("/instagram/webhook")
async def verify_webhook(
    request: Request,
    hub_mode: str = Query(..., alias="hub.mode"),
    hub_verify_token: str = Query(..., alias="hub.verify_token"), 
    hub_challenge: str = Query(..., alias="hub.challenge")
):
    """
    Webhook verification endpoint for Instagram.
    This endpoint is called by Meta to verify the webhook URL.
    """
    logger.info("=" * 60)
    logger.info("🔍 INSTAGRAM WEBHOOK VERIFICATION REQUEST")
    logger.info("=" * 60)
    logger.info(f"📋 VERIFICATION PARAMETERS:")
    logger.info(f"  - hub.mode: {hub_mode}")
    logger.info(f"  - hub.verify_token: {hub_verify_token}")
    logger.info(f"  - hub.challenge: {hub_challenge}")
    logger.info(f"🌐 REQUEST URL: {request.url}")
    logger.info(f"👤 CLIENT HOST: {request.client.host if request.client else 'unknown'}")
    logger.info(f"📱 USER AGENT: {request.headers.get('user-agent', 'unknown')}")
    logger.info("=" * 60)
    
    logger.info(f"Webhook verification request: mode={hub_mode}, token={hub_verify_token}")
    
    # Verify the mode and token
    if hub_mode == "subscribe" and hub_verify_token == WEBHOOK_VERIFY_TOKEN:
        logger.info("✅ WEBHOOK VERIFICATION SUCCESSFUL")
        logger.info(f"📤 RETURNING CHALLENGE: {hub_challenge}")
        logger.info("=" * 60)
        return PlainTextResponse(hub_challenge)
    else:
        logger.warning("❌ WEBHOOK VERIFICATION FAILED")
        logger.warning(f"  - Expected mode: 'subscribe', got: '{hub_mode}'")
        logger.warning(f"  - Expected token: '{WEBHOOK_VERIFY_TOKEN}', got: '{hub_verify_token}'")
        logger.warning("=" * 60)
        raise HTTPException(status_code=403, detail="Forbidden")

@router.post("/instagram/webhook")
async def handle_webhook(request: Request):
    """
    Handle Instagram webhook events.
    This endpoint receives real-time notifications from Instagram.
    """
    try:
        # Get the raw body and signature
        body = await request.body()
        signature = request.headers.get("X-Hub-Signature-256", "")
        
        logger.info("=" * 80)
        logger.info("🔔 INSTAGRAM WEBHOOK - COMPLETE RAW REQUEST")
        logger.info("=" * 80)
        
        # Log all headers exactly as received
        logger.info("📋 ALL REQUEST HEADERS:")
        for header_name, header_value in request.headers.items():
            logger.info(f"{header_name}: {header_value}")
        
        # Log the complete raw body without any truncation
        raw_body_str = body.decode('utf-8', errors='ignore')
        logger.info("📄 COMPLETE RAW BODY:")
        logger.info(raw_body_str)
        logger.info("=" * 80)
        
        logger.info(f"Received webhook: signature={signature}, body_size={len(body)}")
        
        # Verify the signature
        if not verify_webhook_signature(body, signature):
            logger.error("Webhook signature verification failed")
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid signature"}
            )
        
        # Parse the JSON payload
        try:
            payload = json.loads(body.decode('utf-8'))
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse webhook JSON: {e}")
            return JSONResponse(
                status_code=400,
                content={"error": "Invalid JSON"}
            )
        
        logger.info(f"Webhook payload: {json.dumps(payload, indent=2)}")
        
        # Process the webhook payload
        await process_webhook_payload(payload)
        
        # Return success response
        return JSONResponse(content={"status": "success"})
        
    except Exception as e:
        logger.exception(f"Error processing webhook: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error"}
        )

async def process_webhook_payload(payload: Dict[str, Any]):
    """
    Process the Instagram webhook payload and handle different event types.
    """
    try:
        if payload.get("object") != "instagram":
            logger.warning(f"Unexpected webhook object type: {payload.get('object')}")
            return
        
        entries = payload.get("entry", [])
        logger.info(f"Processing {len(entries)} webhook entries")
        
        for entry in entries:
            timestamp = entry.get("time")
            changes = entry.get("changes", [])
            
            logger.info(f"Processing entry with {len(changes)} changes")
            
            # Process each change
            for change in changes:
                await process_webhook_change(
                    change=change,
                    timestamp=timestamp
                )
                
    except Exception as e:
        logger.exception(f"Error processing webhook payload: {e}")
        raise

async def process_webhook_change(
    change: Dict[str, Any],
    timestamp: int
):
    """
    Process individual webhook change events.
    """
    try:
        field = change.get("field")
        value = change.get("value", {})
        
        logger.info(f"Processing webhook change: field={field}")
        
        # Handle specific event types
        if field == "comments":
            await handle_comment_event(value, timestamp)
        elif field == "story_insights":
            await handle_story_insights_event(value, timestamp)
        elif field == "mentions":
            logger.info(f"Mention event: {value}")
        elif field == "messages":
            logger.info(f"Message event: {value}")
        elif field == "live_comments":
            logger.info(f"Live comment event: {value}")
        else:
            logger.info(f"Unhandled webhook field: {field}")
            
    except Exception as e:
        logger.exception(f"Error processing webhook change: {e}")

async def handle_comment_event(value: Dict[str, Any], timestamp: int):
    """
    Handle new comment events by directly updating the post using media.id.
    """
    try:
        logger.info(f"Processing comment event")
        logger.info(f"Comment event value: {value}")
        
        media_id = value.get("media", {}).get("id")  # This is the post ID to find
        comment_id = value.get("id")
        text = value.get("text", "")
        from_user = value.get("from", {})
        
        logger.info(f"Extracted data - media_id: {media_id}, comment_id: {comment_id}, text: {text[:50]}...")
        logger.info(f"From user data: {from_user}")
        
        if not media_id or not comment_id:
            logger.error(f"Missing required fields in comment event: media_id={media_id}, comment_id={comment_id}")
            return
        
        # Create comment data from webhook
        comment_data = {
            "id": comment_id,
            "text": text,
            "timestamp": timestamp * 1000,  # Convert to milliseconds
            "username": from_user.get("username", ""),
            "from_user_id": from_user.get("self_ig_scoped_id", "")
        }
        
        # Call the Convex function to update post with new comment using only media_id
        result = await append_comment_to_instagram_post(
            media_id=media_id,
            new_comment=comment_data
        )
        
        if result.get("success"):
            logger.info(f"Successfully appended comment to post {media_id}")
        else:
            logger.error(f"Failed to append comment to post {media_id}: {result.get('error')}")
        
        logger.info(f"Comment from @{from_user.get('username')}: {text}")
        
    except Exception as e:
        logger.exception(f"Error handling comment event: {e}")

async def handle_story_insights_event(value: Dict[str, Any], timestamp: int):
    """
    Handle story insights events (when story metrics become available).
    """
    try:
        media_id = value.get("media_id")
        impressions = value.get("impressions", 0)
        reach = value.get("reach", 0)
        replies = value.get("replies", 0)
        
        logger.info(f"Story insights for media {media_id}: impressions={impressions}, reach={reach}, replies={replies}")
        
        if not media_id:
            logger.error("Missing media_id in story insights event")
            return
        
        # For story insights, we still need to store them but we don't need user lookup
        # We can create a separate endpoint or handle differently since stories are not in instagramPosts
        logger.info(f"Story insights received for media {media_id}")
        logger.info(f"Insights data: {value}")
        
        # Note: Story insights might need different handling since stories 
        # are typically not stored in the same way as feed posts
        
    except Exception as e:
        logger.exception(f"Error handling story insights event: {e}") 