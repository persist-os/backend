import pytest
import asyncio
from app.subscription.usage import stripe_usage
from app.rate_limiter.core import create_rate_limiter
from app.rate_limiter.batch_sync import get_all_usage
import os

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
    assert summary["usage"] >= 5

@pytest.mark.asyncio
async def test_usage_is_reported_to_stripe():
    """Test that usage is reported to Stripe and no errors are returned."""
    result = await stripe_usage.report_usage(USER_ID, meter_name=METER_NAME, quantity=2)
    assert result["success"]
    assert "error" not in result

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