"""Central source of truth for all Stripe price/product IDs and plan metadata.
Update this file when adding new plans or changing Stripe price IDs.
"""

# Stripe subscription structure with both flat fee and metered billing components
PRICE_CONFIG = {
    "basic": {
        "monthly": {
            "product_id": "prod_SMN9BhRgaV9GXe",
            "lookup_key": "monthly_basic",
            "currency": "usd",
            "interval": "month",
            "flat_fee": 10,  # $10/month
            "included_requests": 100,
            "overage_rate": 0.025,  # $0.025 per extra request
            "flat_price_id": "price_1RRehNQVZgE1OBX4CuwnDe5b",  # Flat fee price ID
            "metered_price_id": "price_1RRehNQVZgE1OBX4AtIimVwD"  # Metered price ID
        },
    },
    "pro": {
        "monthly": {
            "product_id": "prod_SMNcaNYJc5aUGh",
            "lookup_key": "monthly_pro",
            "currency": "usd",
            "interval": "month",
            "flat_fee": 25,  # $25/month
            "included_requests": 1000,
            "overage_rate": 0.020,  # $0.020 per extra request
            "flat_price_id": "price_1RRerFQVZgE1OBX4wTnxSuhJ",  # Flat fee price ID
            "metered_price_id": "price_1RRerFQVZgE1OBX4z8AdUByq"  # Metered price ID
        },
        "yearly": {
            "product_id": "prod_SMNdzTeeicefbA",
            "lookup_key": "yearly_pro",
            "currency": "usd",
            "interval": "year",
            "flat_fee": 300,  # $300/year, 17% discount. Real price is 249
            "included_requests": 12000,
            "overage_rate": 0.020,  # $0.020 per extra request
            "flat_price_id": "price_1RResKQVZgE1OBX4qM996Cpx",  # Flat fee price ID
            "metered_price_id": "price_1RResKQVZgE1OBX4LmiS8Ras"  # Metered price ID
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
