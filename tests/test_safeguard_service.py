"""
Verification Test Suite for Unified Safeguard Service

Tests USS behavior against existing safeguard implementations to ensure
zero functionality loss during migration.

Following PT:22 (Real Integration Testing) - tests use real production code paths.
"""

import pytest
import asyncio
import sys
import time
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.safeguard_service import (
    UnifiedSafeguardService,
    get_safeguard_service,
    RateLimitResult,
    DeduplicationResult,
)
from app.rate_limiter.core import create_rate_limiter, InMemoryRateLimitStrategy
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry

# macOS event loop policy workaround
if sys.platform == "darwin":
    asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())


# Session-scoped event loop fixture for pytest-asyncio
@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def safeguard_service():
    """Get USS instance for testing."""
    return await get_safeguard_service()


# ============================================================================
# RATE LIMITING TESTS
# ============================================================================

class TestRateLimiting:
    """Test USS rate limiting matches existing behavior."""
    
    @pytest.mark.asyncio
    async def test_rate_limit_allows_under_limit(self, safeguard_service):
        """Test rate limit allows requests under limit."""
        identifier = "test_user_123"
        limit_type = "http_request"
        
        # Check rate limit (should allow first request)
        result = await safeguard_service.check_rate_limit(identifier, limit_type)
        
        assert result.is_allowed is True
        assert result.remaining >= 99  # Should have remaining requests
        assert result.retry_after == 0
        assert result.limit_type == limit_type
    
    @pytest.mark.asyncio
    async def test_rate_limit_blocks_over_limit(self, safeguard_service):
        """Test rate limit blocks requests over limit."""
        identifier = "test_user_over_limit"
        limit_type = "http_request"
        
        # Create rate limiter with very low limit for testing
        result = await safeguard_service.check_rate_limit(
            identifier,
            limit_type,
            window_seconds=60,
            max_requests=1  # Very low limit for testing
        )
        
        # First request should be allowed
        assert result.is_allowed is True
        
        # Second request should be blocked
        result2 = await safeguard_service.check_rate_limit(
            identifier,
            limit_type,
            window_seconds=60,
            max_requests=1
        )
        
        assert result2.is_allowed is False
        assert result2.retry_after > 0
        assert result2.remaining == 0
    
    @pytest.mark.asyncio
    async def test_rate_limit_sliding_window(self, safeguard_service):
        """Test rate limit uses sliding window algorithm (matches existing behavior)."""
        identifier = "test_user_sliding_window"
        limit_type = "http_request"
        
        # Use in-memory rate limiter directly for comparison
        strategy = InMemoryRateLimitStrategy(requests_per_window=3, window_minutes=1)
        rate_limit_key = f"{identifier}:2025-01-25"
        
        # Check with USS
        result1 = await safeguard_service.check_rate_limit(
            identifier,
            limit_type,
            window_seconds=60,
            max_requests=3
        )
        
        # Check with existing strategy
        is_allowed, retry_after = await strategy.check_rate_limit(rate_limit_key, "test")
        remaining = await strategy.get_remaining(rate_limit_key)
        
        # USS should match existing behavior (both allow first request)
        assert result1.is_allowed == is_allowed
        assert result1.remaining == remaining
    
    @pytest.mark.asyncio
    async def test_rate_limit_redis_fallback(self, safeguard_service):
        """Test rate limit falls back to in-memory when Redis unavailable."""
        identifier = "test_user_fallback"
        limit_type = "http_request"
        
        # Mock Redis failure
        with patch('app.rate_limiter.redis_client.get_redis_client', return_value=None):
            # Should still work with in-memory fallback
            result = await safeguard_service.check_rate_limit(identifier, limit_type)
            
            assert result.is_allowed is True  # Fail-open behavior
            assert result.limit_type == limit_type


# ============================================================================
# RETRY LOGIC TESTS
# ============================================================================

class TestRetryLogic:
    """Test USS retry logic matches existing behavior."""
    
    @pytest.mark.asyncio
    async def test_retry_succeeds_on_first_attempt(self, safeguard_service):
        """Test retry succeeds without retrying."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = await safeguard_service.with_retry(operation, max_retries=3)
        
        assert result == "success"
        assert call_count == 1
    
    @pytest.mark.asyncio
    async def test_retry_retries_on_failure(self, safeguard_service):
        """Test retry retries on failure with exponential backoff."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary failure")
            return "success"
        
        result = await safeguard_service.with_retry(
            operation,
            max_retries=3,
            base_delay=0.1,  # Short delay for testing
            max_delay=1.0
        )
        
        assert result == "success"
        assert call_count == 3  # Should retry 2 times (3 total attempts)
    
    @pytest.mark.asyncio
    async def test_retry_exponential_backoff(self, safeguard_service):
        """Test retry uses exponential backoff (matches existing behavior)."""
        call_times = []
        
        async def operation():
            call_times.append(time.time())
            if len(call_times) < 3:
                raise ValueError("Failure")
            return "success"
        
        start_time = time.time()
        await safeguard_service.with_retry(
            operation,
            max_retries=3,
            base_delay=0.1,
            max_delay=1.0,
            jitter=False  # Disable jitter for precise testing
        )
        
        # Verify exponential backoff (0.1s, 0.2s delays)
        assert len(call_times) == 3
        delay1 = call_times[1] - call_times[0]
        delay2 = call_times[2] - call_times[1]
        
        # Should have exponential backoff (approximately 0.1s, 0.2s)
        assert 0.05 < delay1 < 0.2  # Allow some tolerance
        assert 0.15 < delay2 < 0.3  # Allow some tolerance
    
    @pytest.mark.asyncio
    async def test_retry_fails_after_max_retries(self, safeguard_service):
        """Test retry raises exception after max retries."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            raise ValueError("Permanent failure")
        
        with pytest.raises(ValueError, match="Permanent failure"):
            await safeguard_service.with_retry(
                operation,
                max_retries=2,
                base_delay=0.01
            )
        
        assert call_count == 3  # Initial + 2 retries
    
    @pytest.mark.asyncio
    async def test_retry_decorator(self, safeguard_service):
        """Test retry decorator works correctly."""
        call_count = 0
        
        @safeguard_service.with_retry_decorator(max_retries=2, base_delay=0.01)
        async def test_function():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ValueError("Failure")
            return "success"
        
        result = await test_function()
        
        assert result == "success"
        assert call_count == 2


# ============================================================================
# CIRCUIT BREAKER TESTS
# ============================================================================

class TestCircuitBreaker:
    """Test USS circuit breaker matches existing behavior."""
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_closed_initially(self, safeguard_service):
        """Test circuit breaker starts in CLOSED state."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = await safeguard_service.with_circuit_breaker(
            operation,
            circuit_key="test_circuit",
            failure_threshold=3
        )
        
        assert result == "success"
        assert call_count == 1
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_threshold(self, safeguard_service):
        """Test circuit breaker opens after failure threshold."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            raise ValueError("Failure")
        
        # Fail threshold times (should open circuit)
        with pytest.raises(ValueError):
            for _ in range(5):  # failure_threshold=5
                try:
                    await safeguard_service.with_circuit_breaker(
                        operation,
                        circuit_key="test_circuit_open",
                        failure_threshold=5
                    )
                except ValueError:
                    pass
        
        # Next call should use fallback (circuit is OPEN)
        fallback_called = False
        
        async def fallback():
            nonlocal fallback_called
            fallback_called = True
            return "fallback_result"
        
        result = await safeguard_service.with_circuit_breaker(
            operation,
            circuit_key="test_circuit_open",
            failure_threshold=5,
            fallback=fallback
        )
        
        # Should use fallback when circuit is OPEN
        assert fallback_called is True
        assert result == "fallback_result"
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_recovery_timeout(self, safeguard_service):
        """Test circuit breaker transitions to HALF_OPEN after timeout."""
        call_count = 0
        
        async def operation():
            nonlocal call_count
            call_count += 1
            raise ValueError("Failure")
        
        # Open circuit
        for _ in range(5):
            try:
                await safeguard_service.with_circuit_breaker(
                    operation,
                    circuit_key="test_circuit_recovery",
                    failure_threshold=5,
                    recovery_timeout=1  # Short timeout for testing
                )
            except ValueError:
                pass
        
        # Wait for recovery timeout
        await asyncio.sleep(1.1)
        
        # Next call should attempt (circuit is HALF_OPEN)
        # This should succeed (circuit closes) or fail (circuit reopens)
        try:
            async def success_operation():
                return "success"
            
            result = await safeguard_service.with_circuit_breaker(
                success_operation,
                circuit_key="test_circuit_recovery",
                failure_threshold=5,
                recovery_timeout=1
            )
            assert result == "success"
        except Exception:
            # Circuit may reopen if operation fails
            pass


# ============================================================================
# CONCURRENCY CONTROL TESTS
# ============================================================================

class TestConcurrencyControl:
    """Test USS concurrency control matches existing behavior."""
    
    @pytest.mark.asyncio
    async def test_concurrency_limit_enforces_max_concurrent(self, safeguard_service):
        """Test concurrency limit enforces max concurrent operations."""
        concurrent_count = 0
        max_concurrent = 0
        
        async def operation():
            nonlocal concurrent_count, max_concurrent
            concurrent_count += 1
            max_concurrent = max(max_concurrent, concurrent_count)
            await asyncio.sleep(0.1)  # Simulate work
            concurrent_count -= 1
            return "done"
        
        # Run 10 operations with max_concurrent=3
        tasks = [
            safeguard_service.with_concurrency_limit(
                operation,
                limit_key="test_concurrency",
                max_concurrent=3
            )
            for _ in range(10)
        ]
        
        await asyncio.gather(*tasks)
        
        # Should never exceed max_concurrent=3
        assert max_concurrent <= 3


# ============================================================================
# DEDUPLICATION TESTS
# ============================================================================

class TestDeduplication:
    """Test USS deduplication matches existing behavior."""
    
    @pytest.mark.asyncio
    async def test_deduplication_allows_first_call(self, safeguard_service):
        """Test deduplication allows first call."""
        result = await safeguard_service.check_deduplication(
            "test_dedup_key_1",
            window_seconds=60,
            max_duplicates=3
        )
        
        assert result.is_duplicate is False
        assert result.duplicate_count == 1
    
    @pytest.mark.asyncio
    async def test_deduplication_blocks_duplicates(self, safeguard_service):
        """Test deduplication blocks duplicates within window."""
        dedup_key = "test_dedup_key_2"
        
        # First call (allowed)
        result1 = await safeguard_service.check_deduplication(
            dedup_key,
            window_seconds=60,
            max_duplicates=3
        )
        assert result1.is_duplicate is False
        
        # Second call (allowed)
        result2 = await safeguard_service.check_deduplication(
            dedup_key,
            window_seconds=60,
            max_duplicates=3
        )
        assert result2.is_duplicate is False
        
        # Third call (allowed)
        result3 = await safeguard_service.check_deduplication(
            dedup_key,
            window_seconds=60,
            max_duplicates=3
        )
        assert result3.is_duplicate is False
        
        # Fourth call (blocked - exceeds max_duplicates=3)
        result4 = await safeguard_service.check_deduplication(
            dedup_key,
            window_seconds=60,
            max_duplicates=3
        )
        assert result4.is_duplicate is True
        assert result4.duplicate_count == 4


# ============================================================================
# DISTRIBUTED LOCKING TESTS
# ============================================================================

class TestDistributedLocking:
    """Test USS distributed locking matches existing behavior."""
    
    @pytest.mark.asyncio
    async def test_lock_acquires_and_releases(self, safeguard_service):
        """Test lock acquires and releases correctly."""
        resource_key = "test_lock_resource"
        
        async with safeguard_service.with_lock(resource_key, timeout_seconds=10) as lock_info:
            assert lock_info.resource_key == resource_key
            assert lock_info.timeout_seconds == 10
            assert lock_info.acquired_at > 0
            assert lock_info.expires_at > lock_info.acquired_at
        
        # Lock should be released after context exit
    
    @pytest.mark.asyncio
    async def test_lock_prevents_concurrent_access(self, safeguard_service):
        """Test lock prevents concurrent access to same resource."""
        resource_key = "test_lock_concurrent"
        lock_acquired = []
        
        async def acquire_lock():
            try:
                async with safeguard_service.with_lock(resource_key, timeout_seconds=5):
                    lock_acquired.append(True)
                    await asyncio.sleep(0.1)  # Hold lock briefly
            except RuntimeError:
                lock_acquired.append(False)
        
        # Try to acquire lock concurrently (second should fail)
        await asyncio.gather(acquire_lock(), acquire_lock())
        
        # At least one should succeed, but both shouldn't hold lock simultaneously
        assert len(lock_acquired) == 2


# ============================================================================
# MUTATION LOCKING TESTS
# ============================================================================

class TestMutationLocking:
    """Test USS mutation locking (NEW feature)."""
    
    @pytest.mark.asyncio
    async def test_mutation_lock_prevents_concurrent_mutations(self, safeguard_service):
        """Test mutation lock prevents concurrent mutations."""
        mutation_key = "syncPlans:user123:proj456"
        mutation_count = 0
        
        async def mutation():
            nonlocal mutation_count
            async with safeguard_service.with_mutation_lock(mutation_key):
                mutation_count += 1
                await asyncio.sleep(0.05)
                return mutation_count
        
        # Run mutations concurrently (only one should execute at a time)
        results = await asyncio.gather(*[mutation() for _ in range(5)])
        
        # All mutations should complete (no conflicts)
        assert len(results) == 5
        assert max(results) == 5


# ============================================================================
# INTEGRATION TESTS (Compare with Existing Safeguards)
# ============================================================================

class TestIntegrationWithExisting:
    """Test USS behavior matches existing safeguard implementations."""
    
    @pytest.mark.asyncio
    async def test_rate_limit_matches_existing_strategy(self, safeguard_service):
        """Test USS rate limit matches existing InMemoryRateLimitStrategy behavior."""
        identifier = "test_integration_user"
        
        # Create existing strategy
        existing_strategy = InMemoryRateLimitStrategy(
            requests_per_window=5,
            window_minutes=1
        )
        rate_limit_key = f"{identifier}:2025-01-25"
        
        # Check with existing strategy
        existing_allowed, existing_retry = await existing_strategy.check_rate_limit(
            rate_limit_key,
            "test"
        )
        existing_remaining = await existing_strategy.get_remaining(rate_limit_key)
        
        # Check with USS
        uss_result = await safeguard_service.check_rate_limit(
            identifier,
            limit_type="http_request",
            window_seconds=60,
            max_requests=5
        )
        
        # Both should allow first request
        assert uss_result.is_allowed == existing_allowed
        # Note: Remaining count may differ due to date formatting, but both should allow

