"""
Convex API functions for Stripe subscription management
"""
"""
Production-ready Convex API functions for Stripe subscription management.
All async/await, robust error handling, logging, and structured error propagation.
"""
import json
import logging
import httpx
from typing import Dict, Any, Optional, List, Union
from fastapi import HTTPException
from datetime import datetime

from app.config import CONVEX_HTTP_URL
from app.subscription.utility.price_config import PRICE_CONFIG, get_price_info

logger = logging.getLogger("stripe_convex")

# Lazy-initialized singleton HTTP client
_async_client: httpx.AsyncClient | None = None

import os

def get_async_client() -> httpx.AsyncClient:
    """
    Return a singleton async client, creating it if necessary.
    - In production, uses a process-wide singleton for connection pooling.
    - In test mode (pytest), always creates a new client to avoid event loop issues.
    Note: The client should be properly closed when the application shuts down.
    Use the close_async_client() function to ensure proper cleanup.
    """
    global _async_client
    if os.environ.get("PYTEST_CURRENT_TEST"):
        logger.debug("[stripe_convex] Creating new AsyncClient (test mode)")
        return httpx.AsyncClient(timeout=30.0)
    if _async_client is None or _async_client.is_closed:
        logger.debug("[stripe_convex] Creating new singleton AsyncClient")
        _async_client = httpx.AsyncClient(timeout=30.0)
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
        client = get_async_client()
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
        client = get_async_client()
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
    interval: str = "month",
    price_id: str = None,
    included_requests: int = 100,
    used_requests: int = 0,
    subscription_item_id: str = None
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
        Dict with operation result
    """
    try:
        # Validate required fields
        required_fields = {
            'user_id': user_id,
            'stripe_subscription_id': stripe_subscription_id,
            'stripe_customer_id': stripe_customer_id,
            'status': status,
            'current_period_end': current_period_end
        }

        missing_fields = [field for field, value in required_fields.items() if not value]
        if missing_fields:
            error_msg = f"Missing required fields: {', '.join(missing_fields)}"
            logger.error(error_msg)
            return {"success": False, "error": error_msg}
            
        # Validate plan_id against known plans
        valid_plans = ['basic', 'pro']
        if plan_id.lower() not in valid_plans:
            logger.warning(f"Invalid plan ID: {plan_id}. Using 'basic' as default.")
            plan_id = 'basic'
            
        # Normalize interval before validation
        if interval == "monthly":
            interval = "month"
        elif interval == "yearly":
            interval = "year"

        # Validate interval
        valid_intervals = ['month', 'year']
        if interval not in valid_intervals:
            logger.warning(f"Invalid interval: {interval}. Using 'month' as default.")
            interval = 'month'

        # Map plan_id and interval to the format expected by Convex schema
        # The schema expects: monthly_basic, monthly_pro, yearly_basic, yearly_pro
        normalized_plan = f"{interval}ly_{plan_id}"
        
        # Validate status
        valid_statuses = ['active', 'past_due', 'canceled', 'incomplete', 'incomplete_expired', 'dev', 'tester', 'unpaid']
        if status not in valid_statuses:
            logger.warning(f"Invalid status: {status}. This may cause issues in the frontend.")
        
        # Set appropriate price_id based on plan and interval if not provided
        if not price_id:
            try:
                # Get price info from centralized configuration
                plan_parts = plan_id.lower(), interval
                price_info = get_price_info(plan_parts[0], plan_parts[1])
                
                # Use the flat fee price ID as primary
                price_id = price_info["flat_price_id"]
                logger.info(f"Using flat fee price ID for {normalized_plan}: {price_id}")
                
                # Get the metered price ID for overage billing
                metered_price_id = price_info["metered_price_id"]
                logger.info(f"Using metered price ID for {normalized_plan}: {metered_price_id}")
                
            except ValueError as e:
                logger.error(f"Invalid plan configuration: {e}")
                # Fallback to hardcoded mapping for backward compatibility
                price_mapping = {
                    # Monthly plans - Flat fees (licensed usage)
                    'monthly_basic': 'price_1RRehNQVZgE1OBX4CuwnDe5b',  # $10/month
                    'monthly_pro': 'price_1RRerFQVZgE1OBX4wTnxSuhJ',    # $25/month
                    # Yearly plans - Flat fees (licensed usage)
                    'yearly_basic': 'price_1RReptQVZgE1OBX4YaL4kTBE',   # $100/year
                    'yearly_pro': 'price_1RResKQVZgE1OBX4qM996Cpx',     # $249/year
                    
                    # Metered pricing IDs (for overage)
                    'monthly_basic_metered': 'price_1RRehNQVZgE1OBX4AtIimVwD',  # $0.025/request
                    'monthly_pro_metered': 'price_1RRerFQVZgE1OBX4z8AdUByq',    # $0.020/request
                    'yearly_basic_metered': 'price_1RReqSQVZgE1OBX44UDlYf8a',   # $0.025/request
                    'yearly_pro_metered': 'price_1RResKQVZgE1OBX4LmiS8Ras',     # $0.020/request
                }
                # Use the flat fee price ID as primary
                price_id = price_mapping.get(normalized_plan, '')
                logger.info(f"Using fallback flat fee price ID for {normalized_plan}: {price_id}")
                
                # Get the metered price ID for overage billing
                metered_price_id = price_mapping.get(f"{normalized_plan}_metered", '')
                logger.info(f"Using fallback metered price ID for {normalized_plan}: {metered_price_id}")
        else:
            # If price_id is provided, try to determine metered price ID from config
            metered_price_id = None
            try:
                plan_parts = plan_id.lower(), interval
                price_info = get_price_info(plan_parts[0], plan_parts[1])
                metered_price_id = price_info["metered_price_id"]
                logger.info(f"Found metered price ID from config: {metered_price_id}")
            except ValueError:
                # Fallback logic for metered price ID
                if 'basic' in normalized_plan and 'monthly' in normalized_plan:
                    metered_price_id = 'price_1RRehNQVZgE1OBX4AtIimVwD'
                elif 'pro' in normalized_plan and 'monthly' in normalized_plan:
                    metered_price_id = 'price_1RRerFQVZgE1OBX4z8AdUByq'
                elif 'basic' in normalized_plan and 'yearly' in normalized_plan:
                    metered_price_id = 'price_1RReqSQVZgE1OBX44UDlYf8a'
                elif 'pro' in normalized_plan and 'yearly' in normalized_plan:
                    metered_price_id = 'price_1RResKQVZgE1OBX4LmiS8Ras'

        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        
        # Map Stripe status to Convex-allowed status
        # Only map statuses if absolutely necessary; otherwise, preserve Stripe's status
        terminal_statuses = ["canceled", "incomplete_expired", "incomplete", "unpaid", "active", "trialing", "past_due", "dev", "tester"]
        if status not in terminal_statuses:
            logger.warning(f"Received unknown Stripe status '{status}', storing as-is but this may cause issues in the frontend.")
        # Do NOT map 'incomplete' or 'incomplete_expired' to 'past_due' -- preserve Stripe status for DB integrity
        # (Old logic removed)

        # Validate and sanitize required fields for Convex
        if not user_id or not isinstance(user_id, str):
            logger.error(f"user_id is missing or not a string: {user_id}")
            return {"success": False, "error": "userId must be a non-empty string"}
        if included_requests is None or not isinstance(included_requests, int):
            logger.warning(f"includedRequests was invalid ({included_requests}), defaulting to 100")
            included_requests = 100
        if not price_id:
            logger.error("priceId is missing or empty!")
            return {"success": False, "error": "priceId is required and must be non-empty"}

        # IMPORTANT: Flatten the payload to match what Convex expects
        # The Convex mutation expects top-level fields, not a nested subscription object
        payload = {
            "userId": user_id,
            "stripeSubscriptionId": stripe_subscription_id,
            "stripeCustomerId": stripe_customer_id,
            "status": status,
            "planId": normalized_plan,  # This is what Convex expects (basic_monthly, etc.)
            "priceId": price_id,
            "currentPeriodStart": current_period_start,
            "currentPeriodEnd": current_period_end,
            "cancelAtPeriodEnd": cancel_at_period_end,
            "includedRequests": included_requests
        }
        logger.info(f"Payload to Convex: {json.dumps(payload)}")
        
        # Add subscription_item_id if provided (for backward compatibility)
        if subscription_item_id:
            payload["subscriptionItemId"] = subscription_item_id
            
        # Add subscription items array for dual pricing structure
        subscription_items = []
        
        # Add flat fee item (main subscription)
        flat_item = {
            "stripeItemId": subscription_item_id or f"si_flat_{stripe_subscription_id}",  # Use provided or generate
            "priceId": price_id,
            "type": "flat_fee",
            "meterName": None,
            "quantity": 1
        }
        subscription_items.append(flat_item)
        
        # Add metered item for overage billing if metered_price_id exists
        if 'metered_price_id' in locals() and metered_price_id:
            metered_item = {
                "stripeItemId": f"si_metered_{stripe_subscription_id}",  # Generate for metered item
                "priceId": metered_price_id,
                "type": "metered",
                "meterName": "api_requests",
                "quantity": None  # Metered items don't have fixed quantity
            }
            subscription_items.append(metered_item)
            
        payload["items"] = subscription_items
        
        logger.info(f"Flattened payload structure to match Convex expectations")
        logger.debug(f"planId: {normalized_plan}, status: {status}, stripeSubscriptionId: {stripe_subscription_id}")
        logger.debug(f"currentPeriodStart: {current_period_start}, currentPeriodEnd: {current_period_end}")
        logger.debug(f"cancelAtPeriodEnd: {cancel_at_period_end}")
        logger.debug(f"includedRequests: {included_requests}")
        logger.debug(f"stripeCustomerId: {stripe_customer_id}")
        logger.debug(f"priceId: {price_id}")
        
        # Validate all required fields are present and not None
        for field in ["userId", "stripeSubscriptionId", "stripeCustomerId", "status", "planId", "currentPeriodStart", "currentPeriodEnd"]:
            if field not in payload or payload[field] is None:
                error_msg = f"Missing required field: {field}"
                logger.error(error_msg)
                return {"success": False, "error": error_msg}
            
        # Log the payload being sent
        logger.info(f"Saving subscription to Convex with payload: {json.dumps(payload)}")
        
        client = get_async_client()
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
    Update subscription details in Convex database
    
    Args:
        subscription_id: Stripe subscription ID
        data: Data to update
        
    Returns:
        Dict with operation result
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/stripe/subscriptions/{subscription_id}"
        
        # Log the data being sent to Convex
        logger.info(f"Updating subscription {subscription_id} with data: {data}")
        
        # IMPORTANT: The Convex API expects a flattened data structure in the format expected by updateSubscriptionFromStripe
        # Format data according to what the Convex API expects
        
        # Map incoming snake_case fields to Convex API camelCase fields
        convex_field_mapping = {
            "status": "status",
            "current_period_start": "currentPeriodStart",
            "current_period_end": "currentPeriodEnd",
            "cancel_at_period_end": "cancelAtPeriodEnd"
        }
        
        # Create the data payload that matches what the Convex mutation expects
        payload = {"data": {}}
        
        # Map fields from our data to the expected Convex format
        for backend_field, convex_field in convex_field_mapping.items():
            if backend_field in data and data[backend_field] is not None:
                payload["data"][convex_field] = data[backend_field]
        
        # Handle special case for status
        if "status" in data:
            payload["data"]["status"] = data["status"]
            
        # Always include timestamp for when this update was performed
        payload["data"]["last_synced_at"] = int(datetime.now().timestamp())
        
        logger.info(f"Mapped fields to Convex format: {json.dumps(payload)}")
        logger.debug(f"Original data: {data}")
        logger.debug(f"Mapped to Convex format: {payload}")
        
        # Ensure we have at least one field to update
        if not payload["data"]:
            logger.warning(f"No valid fields to update for subscription {subscription_id}")
            return {"success": False, "error": "No valid fields to update"}
        
        logger.info(f"Formatted payload for Convex: {json.dumps(payload)}")
        
        client = get_async_client()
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
        client = get_async_client()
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
        client = get_async_client()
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
        client = get_async_client()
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
        client = get_async_client()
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
        
        client = get_async_client()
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
