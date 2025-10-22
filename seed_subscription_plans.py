#!/usr/bin/env python3
"""
Seed Subscription Plans to Convex

Syncs subscription plan data from Stripe configuration to Convex cache.
Run this on backend startup to ensure plans are available for frontend.

Usage:
    python seed_subscription_plans.py
"""

import asyncio
import logging
from app.subscription.utility.price_config import PRICE_CONFIG
from app.convex_toolkit.api.subscription_plans_convex import sync_plans, check_plans_initialized

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def format_plans_for_convex():
    """
    Format PRICE_CONFIG data for Convex schema.
    
    Converts backend PRICE_CONFIG to Convex subscription_plans schema format.
    """
    plans = []
    sort_order = {"free": 0, "basic": 1, "pro": 2}
    
    for plan_key, intervals in PRICE_CONFIG.items():
        plan_name = plan_key.capitalize()
        
        for interval_key, config in intervals.items():
            # Convert interval key to schema format
            interval = "month" if interval_key == "monthly" else "year"
            
            # Get config values
            flat_fee = config.get("flat_fee", 0)
            amount = int(flat_fee * 100)  # Convert dollars to cents
            included_requests = config.get("included_requests", 0)
            overage_rate = config.get("overage_rate", 0)
            
            # Generate features
            features = [
                f"{included_requests} requests/{interval_key}",
                f"${overage_rate:.3f} per additional request",
                "Priority support" if plan_key == "pro" else "Basic support",
                "All content tools",
            ]
            
            if plan_key == "pro":
                features.append("Advanced AI Insights")
                features.append("Crystal Intelligence System")
            
            # Add yearly discount feature
            if interval == "year":
                features.append("17% annual discount")
            
            # Build plan object
            plan = {
                "planKey": plan_key,
                "planName": plan_name,
                "interval": interval,
                "priceId": config["flat_price_id"],
                "productId": config["product_id"],
                "meteredPriceId": config.get("metered_price_id"),
                "amount": amount,
                "currency": config["currency"],
                "includedRequests": included_requests,
                "overage": overage_rate,
                "features": features,
                "isMetered": config.get("metered_price_id") is not None,
                "active": True,
                "sortOrder": sort_order.get(plan_key, 99)
            }
            
            plans.append(plan)
    
    return plans


async def seed_plans():
    """Seed subscription plans to Convex."""
    logger.info("Starting subscription plans seeding...")
    
    # Check if plans already exist
    status = await check_plans_initialized()
    if status.get("initialized"):
        logger.info(f"Plans already initialized ({status.get('planCount')} plans found)")
        logger.info("Syncing to ensure plans are up-to-date...")
    else:
        logger.info("No plans found in Convex, initializing...")
    
    # Format plans
    plans = format_plans_for_convex()
    logger.info(f"Formatted {len(plans)} plans for Convex")
    
    # Sync to Convex
    result = await sync_plans(plans)
    
    if result.get("success"):
        synced_count = result.get("syncedCount", 0)
        logger.info(f"✓ Successfully synced {synced_count} plans to Convex")
        
        # Log synced plans for verification
        for plan in result.get("syncedPlans", []):
            action = plan.get("action", "unknown")
            plan_key = plan.get("planKey", "unknown")
            interval = plan.get("interval", "unknown")
            logger.info(f"  - {action.capitalize()}: {plan_key}/{interval}")
        
        return True
    else:
        error = result.get("error", "Unknown error")
        logger.error(f"✗ Failed to sync plans: {error}")
        return False


def main():
    """Main entry point."""
    try:
        success = asyncio.run(seed_plans())
        if success:
            logger.info("Subscription plans seeding completed successfully")
            return 0
        else:
            logger.error("Subscription plans seeding failed")
            return 1
    except Exception as e:
        logger.error(f"Unexpected error during seeding: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit(main())

