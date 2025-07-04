"""Central source of truth for all Stripe price/product IDs and plan metadata.
Update this file when adding new plans or changing Stripe price IDs.
"""

# Stripe subscription structure with both flat fee and metered billing components
PRICE_CONFIG = {
    "test_plan": {
        "monthly": {
            "product_id": "prod_ScWiLrWwWmNaha",  # You'll create this in Stripe
            "lookup_key": "monthly_test_plan",
            "currency": "usd",
            "interval": "month",
            "flat_fee": 0.01,  # $0.01/month (minimum Stripe allows)
            "included_requests": 1,  # Very low limit for testing
            "overage_rate": 0.001,  # $0.001 per extra request
            "flat_price_id": "price_1RhHfTHUK9gLy34mX1oFqAza",  # You'll create this in Stripe
            "metered_price_id": "price_1RhHgTHUK9gLy34mS7QCMpiO"  # You'll create this in Stripe
        },
    },
    "basic": {
        "monthly": {
            "product_id": "prod_SPMlrQ9DHksCPU",
            "lookup_key": "monthly_basic",
            "currency": "usd",
            "interval": "month",
            "flat_fee": 10,  # $10/month
            "included_requests": 100,
            "overage_rate": 0.025,  # $0.025 per extra request
            "flat_price_id": "price_1RUY1mHUK9gLy34mgKtc3k8m",  # Flat fee price ID
            "metered_price_id": "price_1RUY1mHUK9gLy34m1mL3N3lM"  # Metered price ID
        },
    },
    "pro": {
        "monthly": {
            "product_id": "prod_SPMlNKc9x8qbZ0",
            "lookup_key": "monthly_pro",
            "currency": "usd",
            "interval": "month",
            "flat_fee": 25,  # $25/month
            "included_requests": 1000,
            "overage_rate": 0.020,  # $0.020 per extra request
            "flat_price_id": "price_1RUY1yHUK9gLy34mTNL6rTTQ",  # Flat fee price ID
            "metered_price_id": "price_1RUY2WHUK9gLy34m9tLKzIZ7"  # Metered price ID
        },
        "yearly": {
            "product_id": "prod_SPMmOI2Vt0AWVc",
            "lookup_key": "yearly_pro",
            "currency": "usd",
            "interval": "year",
            "flat_fee": 300,  # $300/year, 17% discount. Real price is 249
            "included_requests": 12000,
            "overage_rate": 0.020,  # $0.020 per extra request
            "flat_price_id": "price_1RUY2rHUK9gLy34mDlPalfCJ",  # Flat fee price ID
            "metered_price_id": "price_1RUY3JHUK9gLy34mdanosuW6"  # Metered price ID
        },
    },
}

def get_price_info(plan: str, interval: str):
    """
    Returns price/product info for a given plan and interval.
    Raises ValueError if not found.
    """
    try:
        return PRICE_CONFIG[plan][interval]
    except KeyError:
        raise ValueError(f"Invalid plan/interval: {plan}/{interval}")
