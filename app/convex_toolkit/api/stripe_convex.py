"""
Convex API functions for Stripe subscription management
"""
import json
import logging
import requests
from typing import Dict, Any, Optional, List, Union
from fastapi import HTTPException
from datetime import datetime

from app.config import CONVEX_HTTP_URL

logger = logging.getLogger(__name__)

# Subscription-related Convex API functions

def save_customer(user_id: str, stripe_customer_id: str) -> Dict[str, Any]:
    """
    Save Stripe customer ID to Convex database
    
    Args:
        user_id: User ID in the system
        stripe_customer_id: Stripe customer ID
        
    Returns:
        Dict with operation result
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/customer"
        payload = {
            "stripeCustomerId": stripe_customer_id
        }
        response = requests.post(url, json=payload)
        
        if response.status_code != 200:
            logger.error(f"Failed to save customer: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
            
        return response.json()
    except Exception as e:
        logger.error(f"Error saving customer: {str(e)}")
        return {"success": False, "error": str(e)}

def get_customer_id_from_db(user_id: str) -> Optional[str]:
    """
    Get Stripe customer ID from Convex database
    
    Args:
        user_id: User ID in the system
        
    Returns:
        Stripe customer ID if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/customer"
        response = requests.get(url)
        
        if response.status_code != 200:
            logger.error(f"Failed to get customer: {response.text}")
            return None
            
        data = response.json()
        return data.get("stripeCustomerId")
    except Exception as e:
        logger.error(f"Error getting customer: {str(e)}")
        return None

def save_subscription_to_db(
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
        # Map plan_id and interval to the format expected by Convex schema
        # The schema expects: basic_monthly, pro_monthly, basic_yearly, pro_yearly
        normalized_plan = f"{plan_id}_{interval}ly" if plan_id and interval else "basic_monthly"
        
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        payload = {
            "userId": user_id,
            "stripeSubscriptionId": stripe_subscription_id,
            "stripeCustomerId": stripe_customer_id,
            "subscription": {
                "status": status,
                "plan": normalized_plan,
                "priceId": price_id or "",
                "currentPeriodEnd": current_period_end,
                "cancelAtPeriodEnd": cancel_at_period_end,
                "includedRequests": included_requests,
                "usedRequests": used_requests,
                "lastSyncedAt": int(datetime.now().timestamp())
            }
        }
        
        # Add subscription_item_id if provided
        if subscription_item_id:
            payload["subscription"]["subscriptionItemId"] = subscription_item_id
            
        # Log the payload being sent
        logger.info(f"Saving subscription to Convex with payload: {json.dumps(payload)}")
        
        response = requests.post(url, json=payload)
        
        if response.status_code != 200:
            logger.error(f"Failed to save subscription: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
            
        logger.info(f"Successfully saved subscription {stripe_subscription_id} to Convex")
        return response.json()
    except Exception as e:
        logger.error(f"Error saving subscription: {str(e)}")
        return {"success": False, "error": str(e)}

def update_subscription_in_db(subscription_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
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
        
        # Format data according to Convex schema expectations
        payload = {}
        subscription_data = {}
        
        # Map fields to the subscription object structure expected by Convex
        field_mapping = {
            "status": "status",
            "plan": "plan",
            "priceId": "priceId",
            "currentPeriodEnd": "currentPeriodEnd",
            "cancelAtPeriodEnd": "cancelAtPeriodEnd",
            "includedRequests": "includedRequests",
            "usedRequests": "usedRequests",
            "subscriptionItemId": "subscriptionItemId"
        }
        
        # Handle plan and interval mapping if present
        if "plan_id" in data and "interval" in data:
            normalized_plan = f"{data['plan_id']}_{data['interval']}ly"
            subscription_data["plan"] = normalized_plan
        elif "plan_id" in data:
            # Default to monthly if interval not specified
            normalized_plan = f"{data['plan_id']}_monthly"
            subscription_data["plan"] = normalized_plan
        
        # Map other fields
        for key, value in data.items():
            if key in field_mapping and value is not None:
                subscription_data[field_mapping[key]] = value
        
        # Always update lastSyncedAt
        subscription_data["lastSyncedAt"] = int(datetime.now().timestamp())
        
        # Set the subscription data in the payload
        payload["subscription"] = subscription_data
        
        logger.info(f"Formatted payload for Convex: {json.dumps(payload)}")
        
        response = requests.patch(url, json=payload)
        
        if response.status_code != 200:
            logger.error(f"Failed to update subscription: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
            
        logger.info(f"Successfully updated subscription {subscription_id} in Convex")
        return response.json()
    except Exception as e:
        logger.error(f"Error updating subscription: {str(e)}")
        return {"success": False, "error": str(e)}

def get_user_id_from_subscription(subscription_id: str) -> Optional[str]:
    """
    Get user ID associated with a subscription from Convex database
    
    Args:
        subscription_id: Stripe subscription ID
        
    Returns:
        User ID if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/stripe/subscriptions/{subscription_id}/user"
        response = requests.get(url)
        
        if response.status_code != 200:
            logger.error(f"Failed to get user from subscription: {response.text}")
            return None
            
        data = response.json()
        return data.get("userId")
    except Exception as e:
        logger.error(f"Error getting user from subscription: {str(e)}")
        return None

def get_subscription_id_from_db(user_id: str) -> Optional[str]:
    """
    Get Stripe subscription ID from Convex database
    
    Args:
        user_id: User ID in the system
        
    Returns:
        Stripe subscription ID if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        response = requests.get(url)
        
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

def get_subscription_from_db(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Get subscription data from Convex database
    
    Args:
        user_id: User ID in the system
        
    Returns:
        Subscription data if found, None otherwise
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        response = requests.get(url)
        
        if response.status_code != 200:
            logger.error(f"Failed to get subscription data: {response.text}")
            return None
            
        return response.json()
    except Exception as e:
        logger.error(f"Error getting subscription data: {str(e)}")
        return None

def get_subscription_item_id(user_id: str, meter_name: str) -> Optional[str]:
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
        response = requests.get(url, params=params)
        
        if response.status_code != 200:
            logger.error(f"Failed to get subscription item: {response.text}")
            return None
            
        data = response.json()
        return data.get("subscriptionItemId")
    except Exception as e:
        logger.error(f"Error getting subscription item: {str(e)}")
        return None
