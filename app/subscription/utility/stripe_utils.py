"""
Utility functions for Stripe integration: error handling, plan/price validation, logging, etc.
Production-ready: all imports, no missing references, robust error handling.
ALWAYS uses price_config.py as the source of truth - NO HARDCODED VALUES.
"""
import logging
import stripe
from datetime import datetime
from app.subscription.utility.price_config import PRICE_CONFIG, get_price_info
from fastapi import HTTPException
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger("stripe_utils")


def validate_plan_and_interval(plan_id: str, interval: str):
    """
    Validates plan and interval against PRICE_CONFIG. Raises HTTPException if invalid.
    """
    plan_config = PRICE_CONFIG.get(plan_id)
    if not plan_config:
        raise HTTPException(status_code=400, detail=f"Invalid plan: {plan_id}")
    interval_config = plan_config.get(interval)
    if not interval_config:
        raise HTTPException(status_code=400, detail=f"Invalid interval: {interval} for plan {plan_id}")
    return interval_config

def get_plan_interval_from_price_id(price_id: str):
    """
    Given a Stripe price ID, return (plan, interval) tuple. Raises HTTPException if not found.
    Always uses PRICE_CONFIG for lookup; never hardcodes mappings.
    """
    for plan, intervals in PRICE_CONFIG.items():
        for interval, info in intervals.items():
            if info.get("flat_price_id") == price_id or info.get("metered_price_id") == price_id:
                return plan, interval
    logger.error(f"Unknown price_id: {price_id} (not found in PRICE_CONFIG)")
    raise HTTPException(status_code=400, detail=f"Unknown price_id: {price_id}")

def log_and_raise(msg: str, exc: Exception = None, status_code: int = 400):
    logger.error(msg)
    if exc:
        logger.error(str(exc))
    raise HTTPException(status_code=status_code, detail=msg)



def build_product_to_plan_mapping() -> Dict[str, str]:
    """
    Build a mapping of Stripe product IDs to plan IDs using price_config.
    
    Returns:
        Dict mapping product IDs to plan IDs
    """
    product_to_plan = {}
    for plan_id, intervals in PRICE_CONFIG.items():
        for interval_type, details in intervals.items():
            product_to_plan[details['product_id']] = plan_id
    return product_to_plan

def get_included_requests(plan_id: str, interval: str) -> int:
    """
    Get the included requests for a plan and interval from PRICE_CONFIG.
    NEVER uses hardcoded fallbacks - raises ValueError if plan/interval not found.
    
    Args:
        plan_id: The plan ID
        interval: The billing interval (month or year)
        
    Returns:
        The number of included requests from price_config.py
        
    Raises:
        ValueError: If plan/interval combination not found in PRICE_CONFIG
    """
    if not plan_id:
        raise ValueError("plan_id is required")
    if not interval:
        raise ValueError("interval is required")
    
    try:
        plan_info = get_price_info(plan_id, interval)
        included_requests = plan_info.get('included_requests')
        if included_requests is None:
            raise ValueError(f"No included_requests defined for {plan_id}/{interval} in price_config")
        logger.info(f"Using included_requests={included_requests} from price_config for {plan_id}/{interval}")
        return included_requests
    except ValueError as e:
        logger.error(f"Plan {plan_id}/{interval} not found in price_config: {e}")
        raise

def get_default_plan_config() -> Tuple[str, str, int]:
    """
    Get the default plan configuration from PRICE_CONFIG.
    Returns the first plan found in the config.
    
    Returns:
        Tuple of (plan_id, interval, included_requests)
    """
    for plan_id, intervals in PRICE_CONFIG.items():
        for interval, config in intervals.items():
            included_requests = config.get('included_requests')
            if included_requests is not None:
                logger.info(f"Using default plan: {plan_id}/{interval} with {included_requests} included_requests")
                return plan_id, interval, included_requests
    
    raise ValueError("No valid plan configuration found in PRICE_CONFIG")

def extract_subscription_details(subscription: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract key details from a Stripe subscription object.
    
    Args:
        subscription: The Stripe subscription object
        
    Returns:
        Dict containing extracted details
    """
    # Initialize with default values
    result = {
        'subscription_id': subscription.get('id'),
        'customer_id': subscription.get('customer'),
        'status': subscription.get('status'),
        'current_period_start': subscription.get('current_period_start'),
        'current_period_end': subscription.get('current_period_end'),
        'cancel_at_period_end': subscription.get('cancel_at_period_end', False),
        'price_id': None,
        'plan_id': None,
        'interval': None,
        'subscription_item_id': None,
        'metadata': subscription.get('metadata', {})
    }
    
    # Extract items data if available
    if subscription.get('items') and subscription['items'].get('data'):
        item = subscription['items']['data'][0]
        result['subscription_item_id'] = item.get('id')
        result['price_id'] = item.get('price', {}).get('id')
        
        # If current_period_end is not at the top level, try to get it from the subscription item
        if not result['current_period_end'] and item.get('current_period_end'):
            result['current_period_start'] = item.get('current_period_start')
            result['current_period_end'] = item.get('current_period_end')
            logger.info(f"Using current_period_end from subscription item: {result['current_period_end']}")
    
    # If still no current_period_end, raise an error - don't use hardcoded fallbacks
    if not result['current_period_end']:
        raise ValueError("No current_period_end found in subscription and no fallback available")
        
    return result

async def resolve_plan_details(price_id: str) -> Tuple[str, str]:
    """
    Resolve plan ID and interval from a Stripe price ID using its lookup_key.
    Falls back to local PRICE_CONFIG mapping if lookup_key is missing or not found.
    Args:
        price_id: The Stripe price ID
    Returns:
        Tuple of (plan_id, interval)
    """
    if not price_id:
        raise HTTPException(status_code=400, detail="price_id is required")

    try:
        price = stripe.Price.retrieve(price_id)
        stripe_lookup_key = price.get("lookup_key")

        if stripe_lookup_key:
            for p_id, intervals_config in PRICE_CONFIG.items():
                for i_val, config_details in intervals_config.items():
                    if config_details.get("lookup_key") == stripe_lookup_key:
                        logger.info(f"Resolved plan_id: {p_id}, interval: {i_val} using lookup_key: {stripe_lookup_key} from price: {price_id}")
                        return p_id, i_val
            # If lookup_key not found in config, log and fall back
            logger.warning(f"Stripe lookup_key '{stripe_lookup_key}' (from Price ID {price_id}) not found in PRICE_CONFIG. Falling back to local price_id mapping.")
        else:
            logger.warning(f"Stripe Price object {price_id} is missing a lookup_key. Falling back to local price_id mapping.")
        
        # Fallback: use local mapping
        for plan, intervals in PRICE_CONFIG.items():
            for interval, info in intervals.items():
                if info.get("flat_price_id") == price_id or info.get("metered_price_id") == price_id:
                    logger.info(f"Fallback: resolved plan_id: {plan}, interval: {interval} using price_id: {price_id}")
                    return plan, interval
        
        # If still not found, raise
        raise HTTPException(status_code=500, detail=f"Could not resolve plan/interval for price_id {price_id} - not found in PRICE_CONFIG")
        
    except stripe.error.StripeError as e:
        log_and_raise(f"Stripe API error while resolving plan details for price {price_id}: {str(e)}", exc=e, status_code=e.http_status or 500)
    except Exception as e:
        log_and_raise(f"Unexpected error resolving plan details for price {price_id}: {str(e)}", exc=e, status_code=500)

def prepare_convex_update_data(subscription_details: Dict[str, Any], 
                              plan_id: str, 
                              interval: str, 
                              included_requests: int) -> Dict[str, Any]:
    """
    Prepare data for updating a subscription in Convex.
    
    Args:
        subscription_details: Details extracted from the Stripe subscription
        plan_id: The plan ID
        interval: The billing interval
        included_requests: The number of included requests
        
    Returns:
        Dict with data formatted for Convex update
    """
    update_data = {
        "status": subscription_details['status'],
        "stripeSubscriptionId": subscription_details['subscription_id'],
        "stripeCustomerId": subscription_details['customer_id'],
        "currentPeriodStart": subscription_details['current_period_start'],
        "currentPeriodEnd": subscription_details['current_period_end'],
        "cancelAtPeriodEnd": subscription_details['cancel_at_period_end'],
        "priceId": subscription_details['price_id'],
        "includedRequests": included_requests,
        "lastSyncedAt": int(datetime.now().timestamp())
    }
    
    # Add plan_id and interval if available
    if plan_id:
        update_data["planId"] = plan_id
    if interval:
        update_data["interval"] = interval
    if subscription_details['subscription_item_id']:
        update_data["subscriptionItemId"] = subscription_details['subscription_item_id']
    
    return update_data

def validate_update_data(update_data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """
    Validate that all required fields are present in the update data.
    
    Args:
        update_data: The data to validate
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    required_fields = ['status', 'stripeSubscriptionId', 'stripeCustomerId', 'currentPeriodEnd']
    missing_fields = [field for field in required_fields if not update_data.get(field)]
    
    if missing_fields:
        error_msg = f"Missing required fields: {', '.join(missing_fields)}"
        return False, error_msg
    
    return True, None
