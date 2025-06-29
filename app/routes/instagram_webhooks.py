from fastapi import APIRouter, Request, HTTPException, status, Query, Body
from fastapi.responses import PlainTextResponse, JSONResponse
import logging
import hmac
import hashlib
import json
import os
from typing import Dict, Any, Optional
from app.convex_toolkit.api.insta_convex import (
    store_instagram_webhook_event,
    get_instagram_account_by_instagram_id,
    store_instagram_post,
    store_unified_instagram_posts,
    get_instagram_post_by_media_id,
    update_instagram_post_comments,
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
    # ADDED: Log webhook verification request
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
        
        # ADDED: Log complete raw webhook request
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
        # Instagram webhooks have this structure:
        # {
        #   "object": "instagram",
        #   "entry": [
        #     {
        #       "id": "instagram_account_id",
        #       "time": timestamp,
        #       "changes": [
        #         {
        #           "field": "comments",
        #           "value": {...}
        #         }
        #       ]
        #     }
        #   ]
        # }
        
        if payload.get("object") != "instagram":
            logger.warning(f"Unexpected webhook object type: {payload.get('object')}")
            return
        
        entries = payload.get("entry", [])
        logger.info(f"Processing {len(entries)} webhook entries")
        
        for entry in entries:
            instagram_account_id = entry.get("id")
            timestamp = entry.get("time")
            changes = entry.get("changes", [])
            
            logger.info(f"Processing entry for account {instagram_account_id} with {len(changes)} changes")
            logger.info(f"Looking up user for Instagram account ID: {instagram_account_id}")
            
            # Find the user associated with this Instagram account
            user_data = await get_instagram_account_by_instagram_id(instagram_account_id)
            logger.info(f"Account lookup result: {user_data}")
            
            if not user_data or not user_data.get("success"):
                logger.warning(f"No user found for Instagram account {instagram_account_id}")
                logger.warning(f"User data response: {user_data}")
                continue
            
            user_id = user_data.get("data", {}).get("userId")
            if not user_id:
                logger.warning(f"No userId found for Instagram account {instagram_account_id}")
                logger.warning(f"User data structure: {user_data}")
                continue
            
            logger.info(f"Found user {user_id} for Instagram account {instagram_account_id}")
            
            # Process each change
            for change in changes:
                await process_webhook_change(
                    user_id=user_id,
                    instagram_account_id=instagram_account_id,
                    change=change,
                    timestamp=timestamp
                )
                
    except Exception as e:
        logger.exception(f"Error processing webhook payload: {e}")
        raise

async def process_webhook_change(
    user_id: str,
    instagram_account_id: str,
    change: Dict[str, Any],
    timestamp: int
):
    """
    Process individual webhook change events.
    """
    try:
        field = change.get("field")
        value = change.get("value", {})
        
        logger.info(f"Processing webhook change: field={field}, user={user_id}")
        
        # Store the raw webhook event
        await store_instagram_webhook_event(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            event_type=field,
            event_data=value,
            timestamp=timestamp
        )
        
        # Handle specific event types
        if field == "comments":
            await handle_comment_event(user_id, instagram_account_id, value)
        elif field == "mentions":
            await handle_mention_event(user_id, instagram_account_id, value)
        elif field == "messages":
            await handle_message_event(user_id, instagram_account_id, value)
        elif field == "live_comments":
            await handle_live_comment_event(user_id, instagram_account_id, value)
        elif field == "story_insights":
            await handle_story_insights_event(user_id, instagram_account_id, value)
        else:
            logger.info(f"Unhandled webhook field: {field}")
            
    except Exception as e:
        logger.exception(f"Error processing webhook change: {e}")

async def handle_comment_event(user_id: str, instagram_account_id: str, value: Dict[str, Any]):
    """
    Handle new comment events.
    """
    try:
        # Comment event structure from actual webhook:
        # {
        #   "from": {
        #     "username": "username",
        #     "self_ig_scoped_id": "user_id"
        #   },
        #   "media": {
        #     "id": "media_id",
        #     "media_product_type": "FEED"
        #   },
        #   "id": "comment_id",
        #   "text": "comment text"
        # }
        
        logger.info(f"Processing comment event for user {user_id}, account {instagram_account_id}")
        logger.info(f"Comment event value: {value}")
        
        media_id = value.get("media", {}).get("id")
        comment_id = value.get("id")
        text = value.get("text", "")
        from_user = value.get("from", {})
        
        logger.info(f"Extracted data - media_id: {media_id}, comment_id: {comment_id}, text: {text[:50]}...")
        logger.info(f"From user data: {from_user}")
        
        if not media_id or not comment_id:
            logger.error(f"Missing required fields in comment event: media_id={media_id}, comment_id={comment_id}")
            return
        
        # Example: Update post with new comment
        await update_post_with_new_comment(
            user_id=user_id,
            media_id=media_id,
            comment_data={
                "id": comment_id,
                "text": text,
                "timestamp": int(time.time() * 1000),
                "username": from_user.get("username", ""),
                "from_user_id": from_user.get("self_ig_scoped_id", "")
            }
        )
        
        logger.info(f"Comment from @{from_user.get('username')}: {text}")
        
    except Exception as e:
        logger.exception(f"Error handling comment event: {e}")

async def handle_mention_event(user_id: str, instagram_account_id: str, value: Dict[str, Any]):
    """
    Handle mention events (when someone mentions your account).
    """
    try:
        # Mention events are included in comment notifications
        logger.info(f"Mention event for user {user_id}: {value}")
        
        # You can implement logic here to:
        # 1. Track mentions across posts
        # 2. Send notifications for new mentions
        # 3. Analyze mention sentiment
        # 4. Create mention reports
        
    except Exception as e:
        logger.exception(f"Error handling mention event: {e}")

async def handle_message_event(user_id: str, instagram_account_id: str, value: Dict[str, Any]):
    """
    Handle direct message events.
    """
    try:
        logger.info(f"Message event for user {user_id}: {value}")
        
        # You can implement logic here to:
        # 1. Store the message
        # 2. Trigger auto-responses
        # 3. Notify the user
        # 4. Route to customer service
        
    except Exception as e:
        logger.exception(f"Error handling message event: {e}")

async def handle_live_comment_event(user_id: str, instagram_account_id: str, value: Dict[str, Any]):
    """
    Handle live comment events (comments during live broadcasts).
    """
    try:
        logger.info(f"Live comment event for user {user_id}: {value}")
        
    except Exception as e:
        logger.exception(f"Error handling live comment event: {e}")

async def handle_story_insights_event(user_id: str, instagram_account_id: str, value: Dict[str, Any]):
    """
    Handle story insights events (when story metrics become available).
    """
    try:
        # Story insights event structure:
        # {
        #   "media_id": "story_media_id",
        #   "impressions": 1234,
        #   "reach": 1000,
        #   "replies": 5,
        #   "taps_forward": 50,
        #   "taps_back": 10,
        #   "exits": 25
        # }
        
        media_id = value.get("media_id")
        impressions = value.get("impressions", 0)
        reach = value.get("reach", 0)
        replies = value.get("replies", 0)
        
        logger.info(f"Story insights for media {media_id}: impressions={impressions}, reach={reach}, replies={replies}")
        
        # Store story insights
        await store_instagram_story_insights(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            media_id=media_id,
            insights=value
        )
        
        # You can implement logic here to:
        # 1. Update story data with insights
        # 2. Trigger analytics updates
        # 3. Send performance notifications
        # 4. Update dashboard metrics
        # 5. Compare with previous story performance
        
        logger.info(f"Processed story insights for media {media_id}")
        
    except Exception as e:
        logger.exception(f"Error handling story insights event: {e}")

async def update_post_with_new_comment(
    user_id: str,
    media_id: str,
    comment_data: Dict[str, Any]
) -> None:
    """
    Update a post with a new comment from webhook.
    """
    try:
        logger.info(f"Updating post with new comment - user_id: {user_id}, media_id: {media_id}")
        logger.info(f"Comment data: {comment_data}")
        
        # Find the post by media_id
        from app.convex_toolkit.api.insta_convex import get_instagram_post_by_media_id, update_instagram_post_comments
        
        # Get the post
        logger.info(f"Looking up post by media_id: {media_id} for user: {user_id}")
        post_result = await get_instagram_post_by_media_id(user_id, media_id)
        logger.info(f"Post lookup result: {post_result}")
        
        if not post_result.get("success"):
            logger.warning(f"Post not found for media_id {media_id}, user {user_id}")
            logger.warning(f"Post lookup response: {post_result}")
            return
        
        # Update the post with new comment
        logger.info(f"Updating post with new comment: {comment_data}")
        update_result = await update_instagram_post_comments(
            user_id=user_id,
            media_id=media_id,
            new_comment=comment_data
        )
        logger.info(f"Update result: {update_result}")
        
        logger.info(f"Updated post {media_id} with new comment")
        
    except Exception as e:
        logger.exception(f"Error updating post with new comment: {e}") 