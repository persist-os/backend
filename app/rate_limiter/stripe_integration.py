"""
Stripe integration for rate limiter.
Reports usage to Stripe Billing Meters when rate limits are checked.
"""
import os
import time
import logging
import stripe
from typing import Dict, Optional, Tuple, Any
from datetime import datetime

from .core import RateLimiter, RateLimitStrategy
from app.subscription.utility.stripe_usage import report_usage
from app.convex_toolkit.api.stripe_convex import get_subscription_from_db

logger = logging.getLogger("stripe_rate_limiter")

class StripeRateLimiter(RateLimiter):
    """
    Enhanced rate limiter that reports usage to Stripe.
    Extends the base RateLimiter to track usage in Stripe Billing Meters.
    """
    
    def __init__(
        self,
        strategy: RateLimitStrategy,
        requests_per_window: int = 100,
        window_minutes: int = 15,
        stripe_event_name: str = "api_requests",
        report_to_stripe: bool = True
    ):
        """
        Initialize the Stripe-integrated rate limiter.
        
        Args:
            strategy: The underlying rate limit strategy to use
            requests_per_window: Maximum requests allowed in the time window
            window_minutes: Time window in minutes
            stripe_event_name: The Stripe meter event name to report usage to
            report_to_stripe: Whether to report usage to Stripe (can be disabled for testing)
        """
        super().__init__(strategy, requests_per_window, window_minutes)
        self.stripe_event_name = stripe_event_name
        self.report_to_stripe = report_to_stripe
        logger.info(f"StripeRateLimiter initialized with event name: {stripe_event_name}")
        
    async def check_rate_limit(self, rate_limit_key: str, route: str) -> Tuple[bool, int, int]:
        """
        Check if a request should be rate limited and report usage to Stripe.
        
        Args:
            rate_limit_key: The unique identifier for rate limiting (format: user_id:date)
            route: The API route being accessed
            
        Returns:
            Tuple[bool, int, int]: (is_allowed, retry_after_seconds, remaining_requests)
        """
        # First check the rate limit using the parent implementation
        is_allowed, retry_after, remaining = await super().check_rate_limit(rate_limit_key, route)
        
        # Extract user_id from rate_limit_key (format is typically user_id:date)
        user_id = rate_limit_key.split(':')[0] if ':' in rate_limit_key else rate_limit_key
        
        # Only report to Stripe if the request is allowed and reporting is enabled
        if is_allowed and self.report_to_stripe:
            try:
                # Report usage asynchronously to avoid blocking
                await self._report_to_stripe(user_id, 1)  # Report 1 unit of usage
            except Exception as e:
                # Log the error but don't fail the request
                logger.error(f"Failed to report usage to Stripe for user {user_id}: {str(e)}")
        
        return is_allowed, retry_after, remaining
    
    async def _report_to_stripe(self, user_id: str, quantity: int = 1):
        """
        Report usage to Stripe Billing Meters.
        
        Args:
            user_id: The user's ID
            quantity: The number of units to report
        """
        try:
            # Check if user has an active subscription
            subscription_data = await get_subscription_from_db(user_id)
            if not subscription_data:
                logger.debug(f"No subscription found for user {user_id}, skipping Stripe usage reporting")
                return
                
            # Report usage to Stripe via the subscription service
            await report_usage(user_id, self.stripe_event_name, quantity)
            logger.debug(f"Reported {quantity} units of {self.stripe_event_name} to Stripe for user {user_id}")
            
        except Exception as e:
            logger.error(f"Error reporting usage to Stripe: {str(e)}")
            # Don't re-raise the exception to avoid affecting the request flow

async def create_stripe_rate_limiter(
    strategy: Optional[RateLimitStrategy] = None,
    requests_per_window: int = 100,
    window_minutes: int = 15,
    stripe_event_name: str = "api_requests",
    report_to_stripe: bool = True
) -> StripeRateLimiter:
    """
    Create a Stripe-integrated rate limiter with the given strategy.
    
    Args:
        strategy: Optional rate limit strategy. If None, will use the default strategy
        requests_per_window: Maximum requests allowed in the time window
        window_minutes: Time window in minutes
        stripe_event_name: The Stripe meter event name to report usage to
        report_to_stripe: Whether to report usage to Stripe
        
    Returns:
        StripeRateLimiter: A rate limiter that reports usage to Stripe
    """
    from .core import create_rate_limiter
    
    # If no strategy provided, create a default one
    if not strategy:
        # Use the base rate limiter's factory to get a strategy with proper fallbacks
        base_limiter = await create_rate_limiter()
        strategy = base_limiter.strategy
    
    return StripeRateLimiter(
        strategy=strategy,
        requests_per_window=requests_per_window,
        window_minutes=window_minutes,
        stripe_event_name=stripe_event_name,
        report_to_stripe=report_to_stripe
    )
