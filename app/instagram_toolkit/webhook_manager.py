import httpx
import logging
import json
from typing import Dict, Any, List, Optional
from app.config import INSTAGRAM_CLIENT_ID, INSTAGRAM_CLIENT_SECRET
from app.convex_toolkit.api.insta_convex import store_webhook_subscription

logger = logging.getLogger(__name__)

# Instagram Graph API base URL
INSTAGRAM_GRAPH_URL = "https://graph.instagram.com/v23.0"

# Available webhook fields for Business Login for Instagram
AVAILABLE_WEBHOOK_FIELDS = [
    "comments",
    "live_comments", 
    "mentions",
    "message_echoes",
    "message_reactions",
    "messages",
    "messaging_handover",
    "messaging_optins",
    "messaging_postbacks",
    "messaging_referral",
    "messaging_seen",
    "standby",
    "story_insights"  # Story insights webhook
]

async def subscribe_to_webhooks(
    user_id: str,
    instagram_account_id: str,
    access_token: str,
    fields: Optional[List[str]] = None,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """
    Subscribe to Instagram webhooks for a user's account.
    
    Args:
        user_id: Internal user ID
        instagram_account_id: Instagram account ID
        access_token: Instagram access token
        fields: List of webhook fields to subscribe to (defaults to comments, messages, and story_insights)
        client: Optional HTTP client
        
    Returns:
        Dict with success status and subscription details
    """
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        # ADDED: Log webhook subscription request
        logger.info("=" * 70)
        logger.info("🔔 INSTAGRAM WEBHOOK SUBSCRIPTION REQUEST")
        logger.info("=" * 70)
        logger.info(f"👤 USER ID: {user_id}")
        logger.info(f"📱 INSTAGRAM ACCOUNT ID: {instagram_account_id}")
        logger.info(f"🔑 ACCESS TOKEN: {access_token[:10]}..." if len(access_token) > 10 else "***")
        logger.info(f"📋 REQUESTED FIELDS: {fields}")
        
        # Default fields if none provided - include story insights
        if fields is None:
            fields = ["comments", "messages", "story_insights"]
            logger.info(f"📋 USING DEFAULT FIELDS: {fields}")
        
        # Validate fields
        invalid_fields = [f for f in fields if f not in AVAILABLE_WEBHOOK_FIELDS]
        if invalid_fields:
            logger.error(f"❌ INVALID WEBHOOK FIELDS: {invalid_fields}")
            logger.error(f"📋 AVAILABLE FIELDS: {AVAILABLE_WEBHOOK_FIELDS}")
            return {
                "success": False,
                "error": f"Invalid webhook fields: {invalid_fields}. Available fields: {AVAILABLE_WEBHOOK_FIELDS}"
            }
        
        # Subscribe to webhook fields
        subscription_url = f"{INSTAGRAM_GRAPH_URL}/{instagram_account_id}/subscribed_apps"
        
        params = {
            "subscribed_fields": ",".join(fields),
            "access_token": access_token
        }
        
        logger.info(f"🌐 SUBSCRIPTION URL: {subscription_url}")
        logger.info(f"📤 REQUEST PARAMS: {params}")
        logger.info(f"Subscribing to Instagram webhooks for account {instagram_account_id} with fields: {fields}")
        
        response = await client.post(subscription_url, params=params)
        
        # ADDED: Log response details
        logger.info(f"📥 RESPONSE STATUS: {response.status_code}")
        logger.info(f"📥 RESPONSE HEADERS: {dict(response.headers)}")
        
        response.raise_for_status()
        
        result = response.json()
        logger.info(f"📋 RESPONSE BODY: {json.dumps(result, indent=2)}")
        logger.info(f"Webhook subscription response: {result}")
        
        if result.get("success"):
            logger.info("✅ INSTAGRAM API SUBSCRIPTION SUCCESSFUL")
            
            # Store subscription status in Convex
            logger.info("💾 STORING SUBSCRIPTION IN CONVEX...")
            convex_result = await store_webhook_subscription(
                user_id=user_id,
                instagram_account_id=instagram_account_id,
                subscribed_fields=fields,
                subscription_status="active",
                client=client
            )
            logger.info(f"💾 CONVEX STORAGE RESULT: {convex_result}")
            
            logger.info("✅ WEBHOOK SUBSCRIPTION COMPLETED SUCCESSFULLY")
            logger.info("=" * 70)
            
            return {
                "success": True,
                "subscribed_fields": fields,
                "message": f"Successfully subscribed to webhooks: {', '.join(fields)}"
            }
        else:
            logger.error(f"❌ INSTAGRAM API RETURNED ERROR: {result}")
            logger.info("=" * 70)
            return {
                "success": False,
                "error": f"Instagram API returned error: {result}"
            }
            
    except httpx.HTTPStatusError as e:
        error_msg = f"HTTP error subscribing to webhooks: {e.response.status_code} - {e.response.text}"
        logger.error(f"❌ HTTP ERROR: {error_msg}")
        logger.error(f"📥 RESPONSE STATUS: {e.response.status_code}")
        logger.error(f"📥 RESPONSE TEXT: {e.response.text}")
        logger.info("=" * 70)
        return {"success": False, "error": error_msg}
    except Exception as e:
        error_msg = f"Error subscribing to webhooks: {str(e)}"
        logger.error(f"❌ EXCEPTION: {error_msg}")
        logger.info("=" * 70)
        return {"success": False, "error": error_msg}
    finally:
        if should_close:
            await client.aclose()

async def unsubscribe_from_webhooks(
    user_id: str,
    instagram_account_id: str,
    access_token: str,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """
    Unsubscribe from Instagram webhooks for a user's account.
    
    Args:
        user_id: Internal user ID
        instagram_account_id: Instagram account ID
        access_token: Instagram access token
        client: Optional HTTP client
        
    Returns:
        Dict with success status
    """
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        # Unsubscribe from all webhook fields
        subscription_url = f"{INSTAGRAM_GRAPH_URL}/{instagram_account_id}/subscribed_apps"
        
        params = {
            "subscribed_fields": "",  # Empty string unsubscribes from all
            "access_token": access_token
        }
        
        logger.info(f"Unsubscribing from Instagram webhooks for account {instagram_account_id}")
        
        response = await client.post(subscription_url, params=params)
        response.raise_for_status()
        
        result = response.json()
        logger.info(f"Webhook unsubscription response: {result}")
        
        if result.get("success"):
            # Update subscription status in Convex
            await store_webhook_subscription(
                user_id=user_id,
                instagram_account_id=instagram_account_id,
                subscribed_fields=[],
                subscription_status="inactive",
                client=client
            )
            
            return {
                "success": True,
                "message": "Successfully unsubscribed from all webhooks"
            }
        else:
            return {
                "success": False,
                "error": f"Instagram API returned error: {result}"
            }
            
    except httpx.HTTPStatusError as e:
        error_msg = f"HTTP error unsubscribing from webhooks: {e.response.status_code} - {e.response.text}"
        logger.error(error_msg)
        return {"success": False, "error": error_msg}
    except Exception as e:
        error_msg = f"Error unsubscribing from webhooks: {str(e)}"
        logger.error(error_msg)
        return {"success": False, "error": error_msg}
    finally:
        if should_close:
            await client.aclose()

async def get_webhook_subscription_status(
    instagram_account_id: str,
    access_token: str,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """
    Get current webhook subscription status from Instagram API.
    
    Args:
        instagram_account_id: Instagram account ID
        access_token: Instagram access token
        client: Optional HTTP client
        
    Returns:
        Dict with subscription status and fields
    """
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient()
    
    try:
        # Get subscription status
        subscription_url = f"{INSTAGRAM_GRAPH_URL}/{instagram_account_id}/subscribed_apps"
        
        params = {
            "access_token": access_token
        }
        
        logger.info(f"Getting webhook subscription status for account {instagram_account_id}")
        
        response = await client.get(subscription_url, params=params)
        response.raise_for_status()
        
        result = response.json()
        logger.info(f"Webhook subscription status: {result}")
        
        return {
            "success": True,
            "data": result
        }
            
    except httpx.HTTPStatusError as e:
        error_msg = f"HTTP error getting webhook status: {e.response.status_code} - {e.response.text}"
        logger.error(error_msg)
        return {"success": False, "error": error_msg}
    except Exception as e:
        error_msg = f"Error getting webhook status: {str(e)}"
        logger.error(error_msg)
        return {"success": False, "error": error_msg}
    finally:
        if should_close:
            await client.aclose() 