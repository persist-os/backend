"""
Initialize Stripe with the API key from config.
This module should be imported before any other Stripe operations.
"""
import stripe
import logging
from app.config import STRIPE_API_KEY

logger = logging.getLogger("stripe_init")

# Initialize Stripe with the API key
if STRIPE_API_KEY:
    stripe.api_key = STRIPE_API_KEY
    logger.info("Stripe API key initialized")
else:
    logger.warning("No Stripe API key found in environment variables")
