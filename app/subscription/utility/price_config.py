"""
Central source of truth for all Stripe price/product IDs and plan metadata.
Update this file when adding new plans or changing Stripe price IDs.
"""

# NOTE: All plans below use Stripe tiered/metered pricing. The 'amount' field is not set because unit_amount is not available for tiered prices.
# All plans below use Stripe tiered/metered billing. No per-unit amount is set—see Stripe dashboard for actual tier rates.
PRICE_CONFIG = {
    "basic": {
        "monthly": {
            "price_id": "price_1RRIYbHUK9gLy34m5F6nqO0W",
            "product_id": "prod_SM0ZjyZAW1Bwst",
            "lookup_key": "monthly_basic",
            "currency": "usd",
            "interval": "month",
            "included_requests": 400,
            "overage": 0.025,
        },
        "yearly": {
            "price_id": "price_1RRIYbHUK9gLy34m0yXrg6QA",
            "product_id": "prod_SM0ZjyZAW1Bwst",
            "lookup_key": "yearly_basic",
            "currency": "usd",
            "interval": "year",
            "included_requests": 4800,
            "overage": 0.025,
        },
    },
    "pro": {
        "monthly": {
            "price_id": "price_1RRIcaHUK9gLy34mubuE96it",
            "product_id": "prod_SM0dzaZiBqLOUo",
            "lookup_key": "monthly_pro",
            "currency": "usd",
            "interval": "month",
            "included_requests": 1000,
            "overage": 0.02,
        },
        "yearly": {
            "price_id": "price_1RRIcaHUK9gLy34m1BHbfK4F",
            "product_id": "prod_SM0dzaZiBqLOUo",
            "lookup_key": "yearly_pro",
            "currency": "usd",
            "interval": "year",
            "included_requests": 12000,
            "overage": 0.02,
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
