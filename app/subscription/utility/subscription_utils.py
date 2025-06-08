"""
Common subscription utilities for Stripe integration.
"""
from typing import Dict, Any, Optional, Tuple
import logging
import stripe
import time
from fastapi import HTTPException
from datetime import datetime

from app.subscription.utility.stripe_utils import (
    extract_subscription_details,
    resolve_plan_details,
    get_included_requests,
    prepare_convex_update_data,
    validate_update_data,
    log_and_raise
)
from app.convex_toolkit.api.stripe_convex import (
    get_customer_id_from_db,
    get_subscription_id_from_db,
    save_subscription_to_db,
    update_subscription_in_db,
    get_subscription_from_db,
    get_user_id_from_subscription,
    get_user_id_from_customer
)

logger = logging.getLogger("subscription_utils")

async def resolve_user_id(subscription_data: Dict[str, Any]) -> Tuple[Optional[str], Dict[str, Any]]:
    """
    Resolve user ID from subscription data.
    
    Args:
        subscription_data: The subscription data from Stripe
        
    Returns:
        Tuple of (user_id, subscription_details)
    """
    sub_details = extract_subscription_details(subscription_data)
    customer_id = sub_details['customer_id']
    subscription_id = sub_details['subscription_id']
    
    if not customer_id:
        logger.error(f"No customer ID found in subscription {subscription_id}")
        return None, sub_details
    
    # Try to get user ID from subscription first
    user_id = await get_user_id_from_subscription(subscription_id)
    
    # If not found, try to get from metadata
    if not user_id and sub_details['metadata']:
        user_id = sub_details['metadata'].get('userId') or sub_details['metadata'].get('user_id')
        if user_id:
            logger.info(f"Found user ID {user_id} in subscription metadata")
    
    # If still not found, try to get from customer
    if not user_id:
        user_id = await get_user_id_from_customer(customer_id)
        if user_id:
            logger.info(f"Found user ID {user_id} from customer ID {customer_id}")
    
    if not user_id:
        logger.error(f"Could not find user ID for subscription {subscription_id} (customer: {customer_id})")
    
    return user_id, sub_details

async def prepare_subscription_data(
    subscription_data: Dict[str, Any],
    flat_price_id: Optional[str] = None,
    metered_price_id: Optional[str] = None,
    plan_id: Optional[str] = None,
    interval: Optional[str] = None
) -> Dict[str, Any]:
    """
    Prepare subscription data for database operations.
    
    Args:
        subscription_data: The subscription data from Stripe
        flat_price_id: Optional flat price ID
        metered_price_id: Optional metered price ID
        plan_id: Optional plan ID (will be resolved if not provided)
        interval: Optional interval (will be resolved if not provided)
        
    Returns:
        Dict with prepared subscription data
    """
    sub_details = extract_subscription_details(subscription_data)
    
    # Resolve plan details if not provided
    if not flat_price_id:
        flat_price_id = sub_details['price_id']
    
    # metered_price_id may not be in sub_details, so only use if provided
    if not plan_id or not interval:
        try:
            plan_id, interval = await resolve_plan_details(flat_price_id)
        except Exception as e:
            logger.warning(f"[prepare_subscription_data] Failed to resolve plan details for price_id={flat_price_id}: {e}. Falling back to plan_id='basic', interval='monthly'.")
            plan_id, interval = 'basic', 'monthly'
    
    included_requests = get_included_requests(plan_id, interval)
    
    # Prepare data for Convex
    update_data = prepare_convex_update_data(
        subscription_details=sub_details,
        plan_id=plan_id,
        interval=interval,
        included_requests=included_requests
    )
    
    # Validate the update data
    is_valid, error_message = validate_update_data(update_data)
    if not is_valid:
        logger.error(f"Invalid subscription data: {error_message}")
        raise HTTPException(status_code=400, detail=error_message)
    
    # After resolving plan_id and interval
    normalized_plan_id = f"{interval}_{plan_id}" if plan_id and interval else None
    
    logger.debug(f"[prepare_subscription_data] flat_price_id={flat_price_id}, plan_id={plan_id}, interval={interval}, normalized_plan_id={normalized_plan_id}, sub_details={sub_details}")
    return {
        **update_data,
        'planId': normalized_plan_id,
        'interval': interval,
        'flat_price_id': flat_price_id,
        'metered_price_id': metered_price_id,
        'included_requests': included_requests,
        'subscription_item_id': sub_details.get('subscription_item_id')
    }

async def save_or_update_subscription(
    user_id: str,
    subscription_data: Dict[str, Any],
    flat_price_id: Optional[str] = None,
    metered_price_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Save or update a subscription in the database.
    
    Args:
        user_id: The user ID
        subscription_data: The subscription data from Stripe
        flat_price_id: Optional flat price ID
        metered_price_id: Optional metered price ID
        
    Returns:
        Dict with operation result
    """
    try:
        # Prepare subscription data
        subscription_data = await prepare_subscription_data(
            subscription_data=subscription_data,
            flat_price_id=flat_price_id,
            metered_price_id=metered_price_id
        )
        
        # Get plan and interval to determine included requests
        plan_id = subscription_data.get('plan_id')
        interval = subscription_data.get('interval')
        
        if plan_id and interval:
            # Get the correct included requests for this plan and interval
            included_requests = get_included_requests(plan_id, interval)
            # Update the subscription data with the correct included_requests
            subscription_data['included_requests'] = included_requests
            logger.info(f"Set included_requests={included_requests} for plan={plan_id}, interval={interval}")
        
        # Get the existing subscription to check if we need to update or create
        existing_sub = await get_subscription_from_db(user_id=user_id)
        
        if existing_sub:
            # Update existing subscription
            logger.info(f"Updating existing subscription for user {user_id}")
            result = await update_subscription_in_db(
                subscription_id=existing_sub['stripeSubscriptionId'],
                data=subscription_data
            )
        else:
            # Create new subscription
            logger.info(f"Creating new subscription for user {user_id}")
            result = await save_subscription_to_db(
                user_id=user_id,
                **subscription_data
            )
            
        if not result.get("success"):
            error_msg = result.get("error", "Unknown error")
            logger.error(f"Failed to save/update subscription: {error_msg}")
            return {"success": False, "error": error_msg}
        return result
        
    except Exception as e:
        logger.error(f"Error saving/updating subscription: {str(e)}")
        return {"success": False, "error": str(e)}
