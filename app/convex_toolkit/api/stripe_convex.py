"""
Stripe Subscription Management - Convex Integration

This module provides the backend interface between Stripe webhooks and the Convex database.
It handles subscription lifecycle events, customer management, and data synchronization.

Key Responsibilities:
- Process Stripe webhook data and convert to Convex-compatible format
- Manage customer and subscription records in Convex
- Handle subscription updates, cancellations, and plan changes
- Provide subscription lookup and user resolution functions

Flow: Stripe Webhook → Backend Handler → This Module → Convex Database

Production-ready with async/await, error handling, and structured logging.
"""
import json
import logging
import httpx
import asyncio
from typing import Dict, Any, Optional, List, Union
from fastapi import HTTPException

# Import stripe_init first to ensure API key is set
from app.subscription.utility import stripe_init
import stripe

from app.config import CONVEX_HTTP_URL
from app.subscription.utility.price_config import PRICE_CONFIG, get_price_info
from app.utility.async_resource_manager import managed_http_client, get_shutdown_manager

logger = logging.getLogger("stripe_convex")

# Lazy-initialized singleton HTTP client
_async_client: httpx.AsyncClient | None = None

import os

def get_async_client() -> httpx.AsyncClient:
    """
    DEPRECATED: Use managed_http_client context manager instead.
    This function is kept for backward compatibility but will be removed.
    """
    logger.warning("get_async_client() is deprecated. Use managed_http_client() context manager instead.")
    global _async_client
    if os.environ.get("PYTEST_CURRENT_TEST"):
        logger.debug("[stripe_convex] Creating new AsyncClient (test mode)")
        return httpx.AsyncClient(timeout=30.0)
    if _async_client is None or _async_client.is_closed:
        logger.debug("[stripe_convex] Creating new singleton AsyncClient")
        _async_client = httpx.AsyncClient(timeout=30.0)
        # Register for cleanup
        get_shutdown_manager().register_shutdown_callback(close_async_client)
    return _async_client


async def close_async_client() -> None:
    """Close the singleton async client if it exists.
    Should be called during application shutdown.
    """
    global _async_client
    if _async_client is not None:
        try:
            await _async_client.aclose()
            logger.debug("[stripe_convex] Closed singleton AsyncClient")
        except Exception as e:
            logger.warning(f"[stripe_convex] Exception closing AsyncClient: {e}")
        _async_client = None


async def check_user_exists_in_convex(user_id: str) -> bool:
    """
    Check if a user exists in the Convex database
    
    Args:
        user_id: User ID to check
        
    Returns:
        True if user exists, False otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}"
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.get(url)
        
        if response.status_code == 200:
            logger.info(f"User {user_id} exists in Convex")
            return True
        elif response.status_code == 404:
            logger.warning(f"User {user_id} not found in Convex")
            return False
        else:
            logger.error(f"Unexpected response checking user existence: {response.status_code}")
            return False
            
    except Exception as e:
        logger.error(f"Error checking if user {user_id} exists in Convex: {str(e)}")
        return False

# Subscription-related Convex API functions

async def save_customer(user_id: str, stripe_customer_id: str) -> Dict[str, Any]:
    """
    Save Stripe customer ID to Convex database
    
    Args:
        user_id: User ID in the system
        stripe_customer_id: Stripe customer ID
        
    Returns:
        Dict with operation result
    """
    try:
        # Use the canonical Convex HTTP endpoint for saving customer
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/customer"
        payload = {"stripeCustomerId": stripe_customer_id}
        logger.info(f"Saving Stripe customer {stripe_customer_id} for user {user_id} to Convex (URL: {url})")
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.post(url, json=payload)
        if response.status_code != 200:
            logger.error(f"Failed to save customer: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
        return response.json()
    except Exception as e:
        logger.error(f"Error saving customer: {str(e)}")
        return {"success": False, "error": str(e)}

async def get_customer_id_from_db(user_id: str) -> Optional[str]:
    """
    Get Stripe customer ID from Convex database
    
    Args:
        user_id: User ID in the system
        
    Returns:
        Stripe customer ID if found, None otherwise
    """
    if not user_id:
        logger.error("Cannot get customer ID: user_id is empty")
        return None
        
    try:
        logger.info(f"Getting Stripe customer ID for user {user_id} from Convex")
        # Use the canonical Convex HTTP endpoint for getting customer
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/customer"
        logger.info(f"Getting Stripe customer for user {user_id} from Convex (URL: {url})")
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.get(url)
        logger.info(f"Convex API response status: {response.status_code}")
        if response.status_code == 404:
            logger.info(f"No Stripe customer found for user {user_id}")
            return None
        elif response.status_code != 200:
            logger.error(f"Failed to get customer: Status {response.status_code}, Response: {response.text}")
            return None
        data = response.json()
        customer_id = data.get("stripeCustomerId")
        if customer_id:
            logger.info(f"Found Stripe customer ID for user {user_id}: {customer_id}")
        else:
            logger.info(f"User {user_id} exists but has no Stripe customer ID")
        return customer_id
    except Exception as e:
        logger.error(f"Error getting customer: {str(e)}")
        return None

async def save_subscription_to_db(
    user_id: str, 
    stripe_subscription_id: str, 
    stripe_customer_id: str, 
    status: str, 
    current_period_start: int, 
    current_period_end: int, 
    cancel_at_period_end: bool, 
    plan_id: str,
    included_requests: int,
    interval: str = "month",
    price_id: str = None,
    used_requests: int = 0,
    subscription_item_id: str = None,
    canceled_at: Optional[int] = None
) -> Dict[str, Any]:
    """
    Save subscription details to Convex database
    
    Args:
        user_id: User ID in the system
        stripe_subscription_id: Stripe subscription ID
        stripe_customer_id: Stripe customer ID
        status: Subscription status
        current_period_start: Start of current billing period (timestamp)
        current_period_end: End of current billing period (timestamp)
        cancel_at_period_end: Whether subscription will cancel at period end
        plan_id: Plan ID (e.g., 'basic', 'pro')
        interval: Billing interval ('month' or 'year')
        price_id: Stripe price ID
        included_requests: Number of included requests in the plan
        used_requests: Number of used requests
        subscription_item_id: Stripe subscription item ID for metered billing
        
    Returns:
        Dict containing operation result
    """
    try:
        # Debug logging to see what we received
        logger.info(f"Debug save_subscription_to_db called with:")
        logger.info(f"  user_id: {user_id}")
        logger.info(f"  stripe_subscription_id: {stripe_subscription_id}")
        logger.info(f"  stripe_customer_id: {stripe_customer_id}")
        logger.info(f"  status: {status}")
        logger.info(f"  current_period_start: {current_period_start} (type: {type(current_period_start)})")
        logger.info(f"  current_period_end: {current_period_end} (type: {type(current_period_end)})")
        logger.info(f"  cancel_at_period_end: {cancel_at_period_end}")
        logger.info(f"  plan_id: {plan_id}")
        logger.info(f"  interval: {interval}")
        logger.info(f"  price_id: {price_id}")
        logger.info(f"  included_requests: {included_requests}")
        logger.info(f"  used_requests: {used_requests}")
        
        # Validate plan_id against normalized planIds
        known_normalized = [f"{interval}_{plan}" for plan, intervals in PRICE_CONFIG.items() for interval in intervals]
        logger.info(f"Debug: known_normalized plans: {known_normalized}")
        logger.info(f"Debug: checking if '{plan_id}' is in known_normalized: {plan_id in known_normalized}")
        
        if plan_id not in known_normalized:
            error_msg = f"Invalid plan_id: {plan_id}. Known normalized planIds: {known_normalized}"
            logger.error(error_msg)
            return {"success": False, "error": error_msg}
        normalized_plan = plan_id

        # Validate status
        valid_statuses = ['active', 'past_due', 'canceled', 'incomplete', 'incomplete_expired', 'dev', 'tester', 'unpaid']
        if status not in valid_statuses:
            logger.warning(f"Invalid status: {status}. This may cause issues in the frontend.")
        
        # Parse plan_id to get plan and interval
        try:
            plan_parts = plan_id.split('_', 1)
            if len(plan_parts) != 2:
                raise ValueError(f"Invalid normalized plan_id: {plan_id}")
            interval, plan = plan_parts
            
            # Get price info from config
            price_info = get_price_info(plan, interval)
            
            # Set price_id if not provided
            if not price_id:
                price_id = price_info["flat_price_id"]
                logger.info(f"Using flat fee price ID for {normalized_plan}: {price_id}")
            
            # Always get metered_price_id from config
            metered_price_id = price_info.get("metered_price_id")
            logger.info(f"Using metered price ID for {normalized_plan}: {metered_price_id}")
            
            # included_requests should already be determined by the caller from price_config.py
            logger.info(f"Using included_requests from caller: {included_requests}")
                
        except ValueError as e:
            logger.error(f"Invalid plan configuration: {e}")
            return {"success": False, "error": f"Invalid plan configuration: {e}"}

        # Check if user exists in Convex before trying to save subscription
        logger.info(f"Checking if user {user_id} exists in Convex before saving subscription...")
        user_exists = await check_user_exists_in_convex(user_id)
        
        if not user_exists:
            error_msg = f"User {user_id} not found in Convex database. Cannot save subscription data."
            logger.error(error_msg)
            return {"success": False, "error": error_msg}
        
        logger.info(f"User {user_id} exists in Convex, proceeding to save subscription data")

        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        
        # Validate and sanitize required fields for Convex
        if not user_id or not isinstance(user_id, str):
            logger.error(f"user_id is missing or not a string: {user_id}")
            return {"success": False, "error": "userId must be a non-empty string"}
        if included_requests is None or not isinstance(included_requests, int) or included_requests < 0:
            logger.error(f"includedRequests was invalid ({included_requests}), caller must provide valid value from price_config")
            return {"success": False, "error": f"Invalid included_requests value: {included_requests}"}
        if not price_id:
            logger.error("priceId is missing or empty!")
            return {"success": False, "error": "priceId is required and must be non-empty"}

        # Flatten the payload to match what Convex expects
        payload = {
            "userId": user_id,
            "stripeSubscriptionId": stripe_subscription_id,
            "stripeCustomerId": stripe_customer_id,
            "status": status,
            "plan": normalized_plan,    # Convex expects "plan", not "planId"
            "priceId": price_id,
            "currentPeriodStart": current_period_start,
            "currentPeriodEnd": current_period_end,
            "cancelAtPeriodEnd": cancel_at_period_end,
            "includedRequests": included_requests,
            "meteredPriceId": metered_price_id  # Add missing field that Convex expects
        }
        
        # Only add canceledAt if it has a value (not None)
        if canceled_at is not None:
            payload["canceledAt"] = canceled_at
            
        # Add subscription_item_id if provided (for backward compatibility)
        if subscription_item_id:
            payload["subscriptionItemId"] = subscription_item_id
            
        # Note: We don't send metered pricing data to Convex since the HTTP endpoint
        # doesn't expect it. The backend handles metered billing separately through
        # Stripe webhooks and usage tracking.
        # 
        # For plans with metered billing (basic/pro), the backend will:
        # 1. Create the subscription with both flat and metered prices in Stripe
        # 2. Track usage through the metered price ID
        # 3. Handle overage billing through Stripe's metered billing system
        # 4. Update Convex only with the basic subscription fields
        
        logger.info(f"Flattened payload structure to match Convex expectations")
        logger.debug(f"plan: {normalized_plan}, status: {status}, stripeSubscriptionId: {stripe_subscription_id}")
        logger.debug(f"currentPeriodStart: {current_period_start}, currentPeriodEnd: {current_period_end}")
        logger.debug(f"cancelAtPeriodEnd: {cancel_at_period_end}")
        logger.debug(f"includedRequests: {included_requests}")
        logger.debug(f"stripeCustomerId: {stripe_customer_id}")
        logger.debug(f"priceId: {price_id}")
        logger.debug(f"meteredPriceId: {metered_price_id} (handled by backend, not sent to Convex)")
        
        # Validate all required fields are present and not None
        for field in ["userId", "stripeSubscriptionId", "stripeCustomerId", "status", "plan", "currentPeriodStart", "currentPeriodEnd"]:
            if field not in payload or payload[field] is None:
                error_msg = f"Missing required field: {field}"
                logger.error(error_msg)
                return {"success": False, "error": error_msg}
            
        # Log the payload being sent
        logger.info(f"Saving subscription to Convex with payload: {json.dumps(payload)}")
        
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.post(url, json=payload)
        
        if response.status_code != 200:
            logger.error(f"Failed to save subscription: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}: {response.text}"}
            
        logger.info(f"Successfully saved subscription {stripe_subscription_id} to Convex")
        return response.json()
    except Exception as e:
        logger.error(f"Error saving subscription: {str(e)}")
        return {"success": False, "error": str(e)}

async def update_subscription_in_db(subscription_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update an existing subscription in the Convex database
    
    This function processes subscription updates from Stripe webhooks and applies
    them to the user's subscription record. It handles field format conversion
    and ensures data consistency between Stripe and Convex.
    
    Args:
        subscription_id: Stripe subscription ID to identify the subscription
        data: Subscription data to update (from Stripe webhook)
        
    Returns:
        Dict containing success status and any error messages
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/stripe/subscriptions/{subscription_id}"
        
        # Log the data being sent to Convex
        logger.info(f"Updating subscription {subscription_id} with data: {data}")
        
        # Map Stripe fields to Convex schema fields
        convex_field_mapping = {
            # Subscription status and timing
            "status": "status",
            "current_period_start": "currentPeriodStart",
            "current_period_end": "currentPeriodEnd",
            "cancel_at_period_end": "cancelAtPeriodEnd",
            "canceled_at": "canceledAt",
            
            # Plan configuration
            "plan_id": "planId",
            "plan": "plan",
            "interval": "interval",
            "price_id": "priceId",
            "metered_price_id": "meteredPriceId",
            
            # Usage and tracking
            "included_requests": "includedRequests",
            "used_requests": "usedRequests",
            "subscription_item_id": "subscriptionItemId",
        }
        
        # Create payload for Convex mutation
        payload = {"data": {}}
        
        # Convert fields from snake_case to camelCase
        for backend_field, convex_field in convex_field_mapping.items():
            if backend_field in data and data[backend_field] is not None:
                payload["data"][convex_field] = data[backend_field]
        
        # Handle status field (already in correct format)
        if "status" in data:
            payload["data"]["status"] = data["status"]

        # Note: Convex sets lastSyncedAt internally
        
        logger.info(f"Mapped fields to Convex format: {json.dumps(payload)}")
        logger.debug(f"Original data: {data}")
        logger.debug(f"Mapped to Convex format: {payload}")
        
        # Ensure we have at least one field to update
        if not payload["data"]:
            logger.warning(f"No valid fields to update for subscription {subscription_id}")
            return {"success": False, "error": "No valid fields to update"}
        
        logger.info(f"Formatted payload for Convex: {json.dumps(payload)}")
        
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.patch(url, json=payload)
        
        if response.status_code != 200:
            logger.error(f"Failed to update subscription: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
            
        logger.info(f"Successfully updated subscription {subscription_id} in Convex")
        return response.json()
    except Exception as e:
        logger.error(f"Error updating subscription: {str(e)}")
        return {"success": False, "error": str(e)}

async def get_user_id_from_subscription(subscription_id: str) -> Optional[str]:
    """
    Get user ID associated with a subscription from Convex database
    
    Args:
        subscription_id: Stripe subscription ID
        
    Returns:
        User ID if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/lookup/subscription/{subscription_id}"
        logger.info(f"Attempting to get user ID from subscription {subscription_id} via URL: {url}")
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.get(url)
        
        if response.status_code != 200:
            logger.error(f"Failed to get user from subscription {subscription_id}. Status: {response.status_code}, Response: {response.text}")
            return None
            
        data = response.json()
        user_id = data.get("userId")
        
        if user_id:
            logger.info(f"Found user {user_id} for subscription {subscription_id}")
            return user_id
        else:
            logger.warning(f"No user ID found in response for subscription {subscription_id}. Response data: {data}")
            return None
    except Exception as e:
        logger.error(f"Error getting user from subscription {subscription_id}: {str(e)}")
        return None

async def get_user_id_from_customer(customer_id: str) -> Optional[str]:
    """
    Get user ID associated with a Stripe customer ID from Convex database
    
    Args:
        customer_id: Stripe customer ID
        
    Returns:
        User ID if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/lookup/customer/{customer_id}"
        logger.info(f"Looking up user by customer ID: {customer_id} via URL: {url}")
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.get(url)
        
        if response.status_code != 200:
            logger.error(f"Failed to get user from customer ID: {response.text}")
            return None
            
        data = response.json()
        user_id = data.get("userId")
        
        if user_id:
            logger.info(f"Found user {user_id} for customer {customer_id}")
            return user_id
        else:
            logger.warning(f"No user found for customer {customer_id}")
            return None
    except Exception as e:
        logger.error(f"Error getting user from customer ID: {str(e)}")
        return None

async def get_subscription_id_from_db(user_id: str) -> Optional[str]:
    """
    Get Stripe subscription ID from Convex database
    
    Args:
        user_id: User ID in the system
        
    Returns:
        Stripe subscription ID if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.get(url)
        
        if response.status_code != 200:
            logger.error(f"Failed to get subscription: {response.text}")
            return None
            
        data = response.json()
        if not data:
            return None
            
        return data.get("stripeSubscriptionId")
    except Exception as e:
        logger.error(f"Error getting subscription: {str(e)}")
        return None

async def get_subscription_from_db(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Get subscription data from Convex database
    
    Args:
        user_id: User ID in the system
        
    Returns:
        Subscription data if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.get(url)
        
        if response.status_code != 200:
            logger.error(f"Failed to get subscription data: {response.text}")
            return None
            
        return response.json()
    except Exception as e:
        logger.error(f"Error getting subscription data: {str(e)}")
        return None

async def update_customer_in_db(user_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update customer details in Convex database
    
    Args:
        user_id: User ID in the system
        data: Data to update (email, name, default_payment_method, etc.)
        
    Returns:
        Dict with operation result
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/customer/update"
        
        # Prepare payload with only non-None values
        payload = {k: v for k, v in data.items() if v is not None}
        
        async with managed_http_client("stripe_convex", timeout=10.0) as client:
            response = await client.post(url, json=payload)
        
        if response.status_code != 200:
            logger.error(f"Failed to update customer: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
            
        return response.json()
    except Exception as e:
        logger.error(f"Error updating customer: {str(e)}")
        return {"success": False, "error": str(e)}

async def get_subscription_item_id(user_id: str, meter_name: str) -> Optional[str]:
    """
    Get subscription item ID for a metered subscription from Convex database
    
    Args:
        user_id: User ID in the system
        meter_name: Meter name
        
    Returns:
        Subscription item ID if found, None otherwise
    """
    try:
        # Get the full subscription first
        subscription = await get_subscription_from_db(user_id)
        
        if not subscription:
            logger.warning(f"No subscription found for user {user_id}")
            return None
            
        # Check if subscription has items array (new structure)
        items = subscription.get("items", [])
        if items:
            # Find the metered item
            for item in items:
                if item.get("meterName") == meter_name and item.get("type") == "metered":
                    subscription_item_id = item.get("stripeItemId")
                    logger.info(f"Found metered item ID from subscription items: {subscription_item_id}")
                    return subscription_item_id
            
            logger.warning(f"No metered item found for meter {meter_name} in subscription items")
            return None
        
        # For existing subscriptions without items array:
        # Generate the subscription item ID based on the subscription structure
        subscription_id = subscription.get("stripeSubscriptionId")
        plan = subscription.get("plan", "")
        
        if not subscription_id:
            logger.error(f"No Stripe subscription ID found for user {user_id}")
            return None
            
        # For the dual pricing model, we expect two subscription items:
        # 1. Flat fee item (si_flat_xxx)
        # 2. Metered item (si_metered_xxx) for api_requests meter
        
        if meter_name == "api_requests":
            # For API requests meter, we need the metered item ID
            # In the new Stripe structure, this would be the metered component
            metered_item_id = f"si_metered_{subscription_id}"
            logger.info(f"Generated metered item ID for API requests: {metered_item_id}")
            return metered_item_id
        
        # For other meters, we might need different handling
        logger.warning(f"Unsupported meter name: {meter_name}")
        return None
        
    except Exception as e:
        logger.error(f"Error getting subscription item: {str(e)}")
        return None


async def sync_subscription_to_convex(subscription_id: str) -> Dict[str, Any]:
    """
    Sync a subscription from Stripe to Convex
    
    This function retrieves the latest subscription data from Stripe and
    saves it to Convex, ensuring data consistency.
    
    Args:
        subscription_id: Stripe subscription ID to sync
        
    Returns:
        Dict with operation result
    """
    try:
        logger.info(f"Syncing subscription {subscription_id} from Stripe to Convex")
        
        # Get subscription from Stripe
        loop = asyncio.get_running_loop()
        subscription = await loop.run_in_executor(None, stripe.Subscription.retrieve, subscription_id)
        
        if not subscription:
            logger.error(f"Subscription {subscription_id} not found in Stripe")
            return {"success": False, "error": "Subscription not found in Stripe"}
        
        # Get user ID from subscription
        user_id = await get_user_id_from_subscription(subscription_id)
        if not user_id:
            logger.error(f"No user found for subscription {subscription_id}")
            return {"success": False, "error": "No user found for subscription"}
        
        # Save subscription to Convex
        from app.subscription.utility.subscription_utils import save_or_update_subscription
        result = await save_or_update_subscription(user_id, subscription.to_dict())
        
        if result.get("success"):
            logger.info(f"Successfully synced subscription {subscription_id} to Convex for user {user_id}")
        else:
            logger.error(f"Failed to sync subscription {subscription_id}: {result.get('error')}")
        
        return result
        
    except stripe.error.StripeError as e:
        logger.error(f"Stripe error syncing subscription {subscription_id}: {str(e)}")
        return {"success": False, "error": f"Stripe error: {str(e)}"}
    except Exception as e:
        logger.error(f"Error syncing subscription {subscription_id}: {str(e)}")
        return {"success": False, "error": str(e)}