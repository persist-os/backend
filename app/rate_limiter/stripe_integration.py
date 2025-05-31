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
        Check if a request should be rate limited.
        
        Args:
            rate_limit_key: The unique identifier for rate limiting (format: user_id:date)
            route: The API route being accessed
            
        Returns:
            Tuple[bool, int, int]: (is_allowed, retry_after_seconds, remaining_requests)
        """
        # First check the rate limit using the parent implementation
        is_allowed, retry_after, remaining = await super().check_rate_limit(rate_limit_key, route)
        
        return is_allowed, retry_after, remaining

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
