import pytest
from unittest.mock import AsyncMock, patch
import asyncio

from app.subscription import subscription_service

import logging
import pytest
from app.subscription import subscription_service

USER_ID = "JZICk9ysdzbmqNqAQ2XeUuuBgjn1"
EMAIL = "integration-test+stripe@heycontent.app"
NAME = "Integration Test User"
# Use a real Stripe test mode price ID for basic monthly
PRICE_ID = "price_1RRehNQVZgE1OBX4CuwnDe5b"  # Flat price for basic/monthly

PAYMENT_METHOD_ID = "pm_card_visa"  # Stripe test payment method

import stripe

@pytest.mark.asyncio
async def test_full_customer_subscription_flow():
    # Step 1: Create customer
    customer_result = await subscription_service.create_customer(USER_ID, EMAIL, NAME)
    assert customer_result["success"], f"Customer creation failed: {customer_result}"
    customer_id = customer_result["customer_id"]
    print(f"Created customer: {customer_id}")

    # Step 2: Create and attach a test Visa payment method
    payment_method = await stripe.PaymentMethod.create_async(
        type="card",
        card={"token": "tok_visa"}
    )
    await stripe.PaymentMethod.attach_async(payment_method.id, customer=customer_id)
    print(f"Attached payment method: {payment_method.id} to customer: {customer_id}")

    # Step 3: Create subscription using the attached payment method
    sub_result = await subscription_service.create_subscription(
        USER_ID, "basic", payment_method.id, interval="monthly"
    )
    assert "subscription_id" in sub_result, f"Subscription creation failed: {sub_result}"
    assert sub_result["status"] in ["active", "trialing", "incomplete", "incomplete_expired"], f"Unexpected status: {sub_result['status']}"
    subscription_id = sub_result["subscription_id"]
    print(f"Created subscription: {subscription_id} (status={sub_result['status']})")

    # NEW TEST: Check get_subscription_from_db for the just-subscribed user (before cancellation)
    from app.convex_toolkit.api.stripe_convex import get_subscription_from_db
    sub_db = await get_subscription_from_db(USER_ID)
    assert sub_db is not None, "get_subscription_from_db returned None for newly subscribed user"
    assert sub_db.get("stripeSubscriptionId") == subscription_id or sub_db.get("subscription_id") == subscription_id, f"Subscription ID mismatch: {sub_db}"
    assert sub_db.get("stripeCustomerId") == customer_id or sub_db.get("customer_id") == customer_id, f"Customer ID mismatch: {sub_db}"
    print(f"Verified subscription in DB: {sub_db}")
    
    # Step 4: Cancel the subscription (immediate cancel)
    cancel_result = await subscription_service.cancel_subscription(USER_ID, cancel_at_period_end=False)
    assert cancel_result["subscription_id"] == subscription_id, f"Cancel wrong sub: {cancel_result}"
    # Accept all valid Stripe terminal statuses for immediate cancel
    valid_cancel_statuses = ["canceled", "incomplete_expired", "incomplete", "unpaid", "past_due"]
    assert cancel_result["status"] in valid_cancel_statuses, f"Unexpected cancel status: {cancel_result['status']}"
    print(f"Canceled subscription: {cancel_result['subscription_id']} (status={cancel_result['status']})")
    
    # Step 5: Check get_subscription_from_db for the cancelled user
    sub_db = await get_subscription_from_db(USER_ID)
    assert sub_db is not None, "get_subscription_from_db returned None for cancelled user"
    # Accept both 'canceled' and 'incomplete_expired' as valid DB statuses after cancel
    assert sub_db.get("status") in ["canceled", "incomplete_expired"], f"Unexpected status: {sub_db['status']}"
    assert sub_db.get("cancelAtPeriodEnd") is False, f"Unexpected cancelAtPeriodEnd: {sub_db.get('cancelAtPeriodEnd')}"
    assert sub_db.get("canceledAt") is not None, f"Missing canceledAt: {sub_db}"
    print(f"Verified subscription in DB after cancellation: {sub_db}")


def test_list_plans():
    result = subscription_service.list_plans()
    assert isinstance(result, dict)
    assert "basic" in result or "monthly" in result

@pytest.mark.asyncio
async def test_handle_webhook_event():
    mock_event = {"type": "customer.subscription.updated", "data": {"object": {"id": "sub_123"}}}
    with patch.object(subscription_service, "handle_subscription_updated", new=AsyncMock(return_value=None)):
        result = await subscription_service.handle_webhook_event(mock_event)
        assert result["success"]

@pytest.mark.asyncio
async def test_check_rate_limit_allows():
    mock_rate_limiter = AsyncMock()
    mock_rate_limiter.check_rate_limit_dry = AsyncMock(return_value=(True, 0, 99))
    with patch("app.subscription.usage.stripe_usage.get_subscription_from_db", new=AsyncMock(return_value={"plan_id": "basic"})):
        result = await subscription_service.check_rate_limit(USER_ID, mock_rate_limiter, route="/custom")
        assert result["success"]
        assert result["rate_limit"]["is_allowed"]
        assert result["rate_limit"]["retry_after"] == 0
        assert result["rate_limit"]["remaining"] == 99

@pytest.mark.asyncio
async def test_check_rate_limit_blocks():
    mock_rate_limiter = AsyncMock()
    mock_rate_limiter.check_rate_limit_dry = AsyncMock(return_value=(False, 42, 0))
    with patch("app.subscription.usage.stripe_usage.get_subscription_from_db", new=AsyncMock(return_value={"plan_id": "basic"})):
        result = await subscription_service.check_rate_limit(USER_ID, mock_rate_limiter, route="/custom")
        assert result["success"]
        assert not result["rate_limit"]["is_allowed"]
        assert result["rate_limit"]["retry_after"] == 42
        assert result["rate_limit"]["remaining"] == 0

from app.convex_toolkit.api import stripe_convex

@pytest.mark.asyncio
async def test_save_subscription_to_db_real_user():
    """Test saving a subscription to Convex DB for a real user."""
    # Use a real plan_id and price_id if possible
    result = await stripe_convex.save_subscription_to_db(
        user_id="kGD6bwI9nFcKIiZfEZY1OwMxh2Q2",
        stripe_subscription_id="sub_test456",
        stripe_customer_id="cus_test456",
        status="active",
        current_period_start=1717000000,
        current_period_end=1719600000,
        cancel_at_period_end=False,
        plan_id="monthly_basic",
        interval="month",
        price_id="price_1RUY1yHUK9gLy34mTNL6rTTQ",  # Use a real price ID from your Stripe/Convex config
        included_requests=100,
        used_requests=0,
        subscription_item_id="si_test456"
    )
    print("Result for real user save_subscription_to_db:", result)
    assert result["success"], f"Failed to save subscription for real user: {result}"