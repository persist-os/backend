"""
Usage tracking for subscription plans.
Handles tracking request usage and reporting overages to Stripe.
"""
import logging
from app.subscription.utility.price_config import PRICE_CONFIG
from app.subscription.payments.stripe_payments import report_usage_to_stripe

logger = logging.getLogger("usage_tracker")

async def check_and_report_usage(user_id: str, subscription_data: dict, current_usage: int, new_requests: int = 1):
    """
    Check if a user has exceeded their included request quota and report overages to Stripe if needed.
    
    Args:
        user_id: The user's ID
        subscription_data: The user's subscription data from Convex
        current_usage: The user's current usage count for the billing period
        new_requests: Number of new requests to add (default: 1)
        
    Returns:
        dict: Result containing updated usage information and whether overages were reported
    """
    try:
        # Extract subscription details
        subscription_id = subscription_data.get("stripe_subscription_id")
        plan_id = subscription_data.get("plan_id")
        tier = subscription_data.get("tier")  # e.g., "basic", "pro"
        interval = subscription_data.get("interval")  # e.g., "monthly", "yearly"
        
        if not subscription_id or not tier or not interval:
            logger.warning(f"Missing subscription data for user {user_id}: subscription_id={subscription_id}, tier={tier}, interval={interval}")
            return {
                "success": False, 
                "error": "Missing subscription data",
                "can_proceed": True  # Allow requests even with errors to avoid blocking users
            }
        
        # Get plan details
        try:
            plan_info = PRICE_CONFIG[tier][interval]
            included_requests = plan_info["included_requests"]
        except (KeyError, ValueError) as e:
            logger.error(f"Error getting plan info for {tier}/{interval}: {str(e)}")
            return {
                "success": False, 
                "error": f"Invalid plan: {tier}/{interval}",
                "can_proceed": True  # Allow requests even with errors to avoid blocking users
            }
        
        # Calculate new total usage
        new_total_usage = current_usage + new_requests
        
        # Check if user has exceeded their included requests
        if current_usage <= included_requests and new_total_usage > included_requests:
            # User just crossed the threshold - report the excess
            excess_requests = new_total_usage - included_requests
            logger.info(f"User {user_id} exceeded included requests ({included_requests}). Reporting {excess_requests} excess requests.")
            
            # Report usage to Stripe
            result = await report_usage_to_stripe(subscription_id, excess_requests)
            
            return {
                "success": True,
                "usage_updated": True,
                "current_usage": new_total_usage,
                "included_requests": included_requests,
                "excess_requests": excess_requests,
                "usage_reported": result.get("success", False),
                "can_proceed": True
            }
        
        # If already over the limit, report the new requests directly
        elif current_usage > included_requests:
            logger.info(f"User {user_id} already over limit. Reporting {new_requests} additional requests.")
            
            # Report new requests to Stripe
            result = await report_usage_to_stripe(subscription_id, new_requests)
            
            return {
                "success": True,
                "usage_updated": True,
                "current_usage": new_total_usage,
                "included_requests": included_requests,
                "excess_requests": new_requests,
                "usage_reported": result.get("success", False),
                "can_proceed": True
            }
        
        # User still within their included requests
        else:
            return {
                "success": True,
                "usage_updated": True,
                "current_usage": new_total_usage,
                "included_requests": included_requests,
                "excess_requests": 0,
                "usage_reported": False,
                "can_proceed": True
            }
    
    except Exception as e:
        logger.error(f"Error in check_and_report_usage for user {user_id}: {str(e)}")
        return {
            "success": False,
            "error": f"Error tracking usage: {str(e)}",
            "can_proceed": True  # Allow requests even with errors to avoid blocking users
        }
