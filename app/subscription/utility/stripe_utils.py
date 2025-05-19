"""
Utility functions for Stripe integration: error handling, plan/price validation, logging, etc.
"""
import logging
from app.subscription.utility.price_config import PRICE_CONFIG
from fastapi import HTTPException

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
    """
    for plan, intervals in PRICE_CONFIG.items():
        for interval, info in intervals.items():
            if info["price_id"] == price_id:
                return plan, interval
    raise HTTPException(status_code=400, detail=f"Unknown price_id: {price_id}")

def log_and_raise(msg: str, exc: Exception = None, status_code: int = 400):
    logger.error(msg)
    if exc:
        logger.error(str(exc))
    raise HTTPException(status_code=status_code, detail=msg)
