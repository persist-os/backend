import pytest
from app.subscription.utility.stripe_client import get_normalized_plan_id_from_price_id, get_normalized_plan_id_from_lookup_key
from app.subscription.utility.price_config import PRICE_CONFIG


def test_all_price_ids_resolve_to_normalized_plan_id():
    for plan, intervals in PRICE_CONFIG.items():
        for interval, info in intervals.items():
            for key in ["flat_price_id", "metered_price_id"]:
                price_id = info.get(key)
                if price_id:
                    normalized = get_normalized_plan_id_from_price_id(price_id)
                    assert normalized == f"{interval}_{plan}", f"{price_id} did not resolve to {interval}_{plan}, got {normalized}"

def test_all_lookup_keys_resolve_to_normalized_plan_id():
    for plan, intervals in PRICE_CONFIG.items():
        for interval, info in intervals.items():
            lookup_key = info.get("lookup_key")
            if lookup_key:
                normalized = get_normalized_plan_id_from_lookup_key(lookup_key)
                assert normalized == f"{interval}_{plan}", f"{lookup_key} did not resolve to {interval}_{plan}, got {normalized}"

def test_invalid_price_id_raises():
    with pytest.raises(ValueError):
        get_normalized_plan_id_from_price_id("price_DOES_NOT_EXIST")

def test_invalid_lookup_key_raises():
    with pytest.raises(ValueError):
        get_normalized_plan_id_from_lookup_key("lookup_DOES_NOT_EXIST") 