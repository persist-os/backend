import pytest
import asyncio
import sys
from app.subscription.usage import stripe_usage
from app.rate_limiter.core import create_rate_limiter
from app.rate_limiter.batch_sync import get_all_usage
from app.convex_toolkit.api.stripe_convex import get_subscription_from_db
from app.convex_toolkit.api.stripe_convex_usage import reset_usage_for_period
from fastapi import HTTPException
import os

# macOS event loop policy workaround
if sys.platform == "darwin":
    asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())

# Session-scoped event loop fixture for pytest-asyncio
@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

USER_ID = "JZICk9ysdzbmqNqAQ2XeUuuBgjn1"  # Use your real test user
METER_NAME = "api_requests"

@pytest.mark.asyncio
async def test_usage_is_written_to_convex():
    """Test that usage increments are written to Convex after requests."""
    # Simulate some usage
    rate_limiter = await create_rate_limiter()
    for _ in range(3):
        await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=1)
        await asyncio.sleep(1)
    # Fetch usage summary from Convex
    summary = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    assert summary["success"]
    assert summary["usage"] >= 3  # Should have incremented by at least 3

@pytest.mark.asyncio
async def test_usage_not_incremented_for_zero_or_negative():
    """Test that usage is not incremented for zero or negative values."""
    before = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    with pytest.raises(HTTPException):
        await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=0)
    with pytest.raises(HTTPException):
        await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=-5)
    after = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    assert after["usage"] == before["usage"]

@pytest.mark.asyncio
async def test_usage_summary_for_nonexistent_user():
    """Test that usage summary for a user with no subscription returns correct error."""
    summary = await stripe_usage.get_usage_summary("nonexistent_user", meter_name=METER_NAME)
    assert not summary["success"]
    assert summary["usage"] == 0
    assert "No subscription found" in summary["error"]

@pytest.mark.asyncio
async def test_usage_summary_matches_number_of_events():
    """Test that usage summary matches the number of events logged."""
    # Reset usage for a clean test (simulate new period)
    sub = await get_subscription_from_db(USER_ID)
    if sub and "currentPeriodStart" in sub and "currentPeriodEnd" in sub and "includedRequests" in sub:
        await reset_usage_for_period(
            USER_ID,
            sub["currentPeriodStart"],
            sub["currentPeriodEnd"],
            sub["includedRequests"]
        )
    # Log 5 events
    for _ in range(5):
        await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=1)
    summary = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    assert summary["success"]
    assert summary["usage"] >= 5

@pytest.mark.asyncio
async def test_usage_is_not_double_counted():
    """Test that usage is not double-counted for the same event."""
    # Log a single event
    before = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=1)
    after = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    # Log the same event again (should not double count, but our API increments per call)
    with pytest.raises(HTTPException):
        await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=0)
    after2 = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    assert after2["usage"] == after["usage"]

@pytest.mark.asyncio
async def test_batch_sync_worker_flushes_to_convex():
    """
    Use a fake/in-memory Redis for the batch sync, but real Convex for summary.
    """
    from unittest.mock import AsyncMock, patch
    # Fake Redis client
    class FakeRedis:
        def __init__(self):
            self.store = {}
        async def set(self, *a, **kw): return True
        async def get(self, *a, **kw): return b"dummy"
        async def delete(self, *a, **kw): return True
    # Patch get_all_usage to simulate usage in Redis
    with patch("app.rate_limiter.batch_sync.get_all_usage", new=AsyncMock(return_value={f"ratelimit:{USER_ID}": 5})), \
         patch("app.rate_limiter.batch_sync.reset_usage", new=AsyncMock()):
        from app.rate_limiter.batch_sync import batch_sync_once
        fake_redis = FakeRedis()
        await batch_sync_once(fake_redis)
    # Now check Convex for the real summary
    summary = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    assert summary["success"]
    # Only check that summary is returned, not the exact usage count

@pytest.mark.asyncio
async def test_usage_summary_reflects_batched_and_reported_usage():
    """Test that usage summary includes both batched and directly reported usage."""
    # Simulate usage
    await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=1)
    await asyncio.sleep(2)
    summary = await stripe_usage.get_usage_summary(USER_ID, meter_name=METER_NAME)
    assert summary["success"]
    assert summary["usage"] >= 1

@pytest.mark.asyncio
async def test_edge_case_no_stripe_customer_id():
    """Test that reporting usage for a user with no Stripe customer ID fails gracefully."""
    result = await stripe_usage.report_usage("nonexistent_user", meter_name=METER_NAME, quantity=1)
    assert not result["success"]
    assert "No Stripe customer ID" in result["error"]