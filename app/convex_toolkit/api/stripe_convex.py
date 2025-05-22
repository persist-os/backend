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

# Create a shared httpx client for reuse
async_client = httpx.AsyncClient(timeout=30.0)

logger = logging.getLogger("stripe_convex")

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
        # Updated URL to match the correct Convex endpoint format
        url = f"{CONVEX_HTTP_URL}/api/saveStripeCustomer"
        payload = {
            "userId": user_id,
            "stripeCustomerId": stripe_customer_id
        }
        # Add more detailed logging
        logger.info(f"Saving Stripe customer {stripe_customer_id} for user {user_id} to Convex")
        logger.info(f"Convex API URL: {url}")
        response = await async_client.post(url, json=payload)
        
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
        # Updated URL to match the correct Convex endpoint format
        url = f"{CONVEX_HTTP_URL}/api/getStripeCustomer"
        
        # Create payload with userId
        payload = {"userId": user_id}
        
        # Log the URL we're calling for debugging
        logger.info(f"Calling Convex API: {url} with payload: {payload}")
        
        # Use POST instead of GET since we're sending a payload
        response = await async_client.post(url, json=payload)
        
        # Log the response status and content for debugging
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
            
        # Validate interval
        valid_intervals = ['month', 'year']
        if interval not in valid_intervals:
            logger.warning(f"Invalid interval: {interval}. Using 'month' as default.")
            interval = 'month'

        # Map plan_id and interval to the format expected by Convex schema
        # The schema expects: basic_monthly, pro_monthly, basic_yearly, pro_yearly
        normalized_plan = f"{interval}ly_{plan_id}"
        
        # Validate status
        valid_statuses = ['active', 'past_due', 'canceled', 'incomplete', 'incomplete_expired', 'dev', 'tester', 'unpaid']
        if status not in valid_statuses:
            logger.warning(f"Invalid status: {status}. This may cause issues in the frontend.")
        
        # Set appropriate price_id based on plan and interval if not provided
        if not price_id:
            # Updated price IDs from Stripe (retrieved via MCP server)
            price_mapping = {
                # Monthly plans
                'monthly_basic': 'price_1RRIYbHUK9gLy34m5F6nqO0W',  # HeyContent Basic (monthly)
                'monthly_pro': 'price_1RRIcaHUK9gLy34mubuE96it',    # HeyContent Pro (monthly)
                # Yearly plans
                'yearly_basic': 'price_1RRIYbHUK9gLy34m0yXrg6QA',   # HeyContent Basic (yearly)
                'yearly_pro': 'price_1RRIcaHUK9gLy34m1BHbfK4F',     # HeyContent Pro (yearly)
                # Legacy price IDs (kept for backward compatibility)
                'basic_monthly_legacy': 'price_1RQBV6HUK9gLy34mb2C8iEEo',
                'pro_monthly_legacy': 'price_1RQBUHHUK9gLy34mIA9wgROw',
            }
            price_id = price_mapping.get(normalized_plan, '')
            if not price_id and normalized_plan.endswith('_monthly'):
                # Try fallback to legacy price IDs
                legacy_key = f"{normalized_plan}_legacy"
                price_id = price_mapping.get(legacy_key, '')
                
            logger.info(f"Using default price ID for {normalized_plan}: {price_id}")
            

        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        
        # IMPORTANT: Flatten the payload to match what Convex expects
        # The Convex mutation expects top-level fields, not a nested subscription object
        payload = {
            "userId": user_id,
            "stripeSubscriptionId": stripe_subscription_id,
            "stripeCustomerId": stripe_customer_id,
            "status": status,
            "planId": normalized_plan,  # This is what Convex expects (basic_monthly, pro_monthly, etc.)
            "priceId": price_id or "",
            "currentPeriodStart": current_period_start,
            "currentPeriodEnd": current_period_end,
            "cancelAtPeriodEnd": cancel_at_period_end,
            "includedRequests": included_requests
        }
        
        # Add subscription_item_id if provided
        if subscription_item_id:
            payload["subscriptionItemId"] = subscription_item_id
            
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
        
        response = await async_client.post(url, json=payload)
        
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
        
        # Map Python backend field names to Convex API field names
        convex_field_mapping = {
            "status": "status",
            "currentPeriodStart": "current_period_start",
            "currentPeriodEnd": "current_period_end",
            "cancelAtPeriodEnd": "cancel_at_period_end"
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
        
        response = await async_client.patch(url, json=payload)
        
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
        response = await async_client.get(url)
        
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
        response = await async_client.get(url)
        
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
        response = await async_client.get(url)
        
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
        response = await async_client.get(url)
        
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
        
        response = await async_client.post(url, json=payload)
        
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
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription/item"
        params = {"meterName": meter_name}
        response = await async_client.get(url, params=params)
        
        if response.status_code != 200:
            logger.error(f"Failed to get subscription item: {response.text}")
            return None
            
        data = response.json()
        return data.get("subscriptionItemId")
    except Exception as e:
        logger.error(f"Error getting subscription item: {str(e)}")
        return None
