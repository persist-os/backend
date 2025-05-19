"""
Central source of truth for all Stripe price/product IDs and plan metadata.
Update this file when adding new plans or changing Stripe price IDs.
"""

PRICE_CONFIG = {
    "basic": {
        "monthly": {
            "price_id": "price_1RQBV6HUK9gLy34mb2C8iEEo",
            "product_id": "prod_SK69e1FboMpPN6",
            "amount": 1000,  # $10.00
            "currency": "usd",
            "interval": "month",
        },
        "yearly": {
            "price_id": "price_1RQC9DHUK9gLy34mhxT9KX5v",
            "product_id": "prod_SK69e1FboMpPN6",
            "amount": 10000,  # $100.00
            "currency": "usd",
            "interval": "year",
        },
    },
    "pro": {
        "monthly": {
            "price_id": "price_1RQBUHHUK9gLy34mIA9wgROw",
            "product_id": "prod_SK69CRqOckPpNm",
            "amount": 2490,  # $24.90
            "currency": "usd",
            "interval": "month",
        },
        "yearly": {
            "price_id": "price_1RQC8dHUK9gLy34meYG89caI",
            "product_id": "prod_SK69CRqOckPpNm",
            "amount": 24900,  # $249.00
            "currency": "usd",
            "interval": "year",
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
