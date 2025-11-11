"""Central source of truth for all Stripe price/product IDs and plan metadata.
Update this file when adding new plans or changing Stripe price IDs.
"""

# Stripe subscription structure with both flat fee and metered billing components
PRICE_CONFIG = {
    "basic": {
        "monthly": {
            "product_id": "prod_SPMlrQ9DHksCPU",
            "lookup_key": "monthly_basic",
            "currency": "usd",
            "interval": "month",
            "flat_fee": 10,  # $10/month
            "included_requests": 100,
            "overage_rate": 0.025,  # $0.025 per extra request
            "flat_price_id": "price_1SRzlNGxVzexLw74BQvxpqxY",  # PersistOS flat fee price ID
            "metered_price_id": "price_1SRzoBGxVzexLw74726F2X78"  # PersistOS metered price ID
        },
        "yearly": {
            "product_id": "prod_TOo9JikvJfxTrU",
            "lookup_key": "yearly_basic",
            "currency": "usd",
            "interval": "year",
            "flat_fee": 100,  # $100/year
            "included_requests": 1200,  # 12x monthly Basic
            "overage_rate": 0.025,  # $0.025 per extra request (same as monthly)
            "flat_price_id": "price_1SS0XIGxVzexLw74w4GAvdMW",  # PersistOS flat fee price ID
            "metered_price_id": "price_1SS0YGGxVzexLw74I9aUADgV"  # PersistOS metered price ID
        },
    },
    "pro": {
        "monthly": {
            "product_id": "prod_SPMlNKc9x8qbZ0",
            "lookup_key": "monthly_pro",
            "currency": "usd",
            "interval": "month",
            "flat_fee": 19.99,  # $19.99/month (updated from $25)
            "included_requests": 1000,
            "overage_rate": 0.020,  # $0.020 per extra request
            "flat_price_id": "price_1SRzpdGxVzexLw74sOes7Ce8",  # PersistOS flat fee price ID
            "metered_price_id": "price_1SRzq4GxVzexLw74hVBGsrHi"  # PersistOS metered price ID
        },
        "yearly": {
            "product_id": "prod_TOoALziFqT8ZQt",
            "lookup_key": "yearly_pro",
            "currency": "usd",
            "interval": "year",
            "flat_fee": 199.90,  # $199.90/year
            "included_requests": 12000,
            "overage_rate": 0.020,  # $0.020 per extra request
            "flat_price_id": "price_1SS0XmGxVzexLw74lSU6sjRx",  # PersistOS flat fee price ID
            "metered_price_id": "price_1SS0YaGxVzexLw740PQJB0kP"  # PersistOS metered price ID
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
