"""
Convex API functions for Stripe subscription management
"""
import json
import logging
import requests
from typing import Dict, Any, Optional, List, Union
from fastapi import HTTPException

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
    plan_id: str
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
        plan_id: Plan ID
        
    Returns:
        Dict with operation result
    """
    try:
        url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/subscription"
        payload = {
            "userId": user_id,
            "planId": plan_id,
            "status": status,
            "stripeSubscriptionId": stripe_subscription_id,
            "stripeCustomerId": stripe_customer_id,
            "currentPeriodStart": current_period_start,
            "currentPeriodEnd": current_period_end,
            "cancelAtPeriodEnd": cancel_at_period_end
        }
        response = requests.post(url, json=payload)
        
        if response.status_code != 200:
            logger.error(f"Failed to save subscription: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
            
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
        response = requests.patch(url, json=data)
        
        if response.status_code != 200:
            logger.error(f"Failed to update subscription: {response.text}")
            return {"success": False, "error": f"HTTP error {response.status_code}"}
            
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
