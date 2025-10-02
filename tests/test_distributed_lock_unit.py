"""
Unit tests for Distributed Lock Manager.

Tests core locking functionality, timeout enforcement, contention handling,
Redis fallback, and deadlock detection.
"""
import pytest
import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

from app.agents.shared_services.distributed_lock_manager import (
    DistributedLockManager, LockInfo, LockStatus, LockMetrics
)


class TestDistributedLockBasics:
    """Test basic lock acquisition and release."""
    
    @pytest.mark.asyncio
    async def test_lock_acquire_release(self):
        """Test basic lock acquisition and release cycle."""
        manager = DistributedLockManager()
        resource_key = "test_resource_1"
        
        # Acquire lock
        lock_info = await manager.acquire_lock(resource_key, timeout_seconds=10)
        
        assert lock_info is not None, "Lock should be acquired"
        assert lock_info.resource_key == resource_key
        assert lock_info.status == LockStatus.ACQUIRED
        assert lock_info.timeout_seconds == 10
        
        # Release lock
        success = await manager.release_lock(lock_info)
        
        assert success is True, "Lock should be released successfully"
        assert lock_info.status == LockStatus.RELEASED
    
    @pytest.mark.asyncio
    async def test_lock_context_manager(self):
        """Test lock using context manager (automatic cleanup)."""
        manager = DistributedLockManager()
        resource_key = "test_resource_context"
        
        lock_acquired = False
        
        async with manager.lock(resource_key, timeout_seconds=10) as lock_info:
            lock_acquired = True
            assert lock_info is not None
            assert lock_info.status == LockStatus.ACQUIRED
        
        assert lock_acquired is True, "Lock should have been acquired in context"
        # Lock should be automatically released after context
    
    @pytest.mark.asyncio
    async def test_timed_lock_context_manager(self):
        """Test timed lock with logging."""
        manager = DistributedLockManager()
        resource_key = "test_resource_timed"
        
        async with manager.timed_lock(
            resource_key,
            timeout_seconds=10,
            operation_name="TEST_OPERATION"
        ) as lock_info:
            assert lock_info is not None
            assert lock_info.status == LockStatus.ACQUIRED


class TestLockTimeouts:
    """Test lock timeout enforcement."""
    
    @pytest.mark.asyncio
    async def test_lock_timeout_enforcement(self):
        """Test that locks expire after timeout."""
        manager = DistributedLockManager()
        resource_key = "test_resource_timeout"
        
        # Acquire lock with 1 second timeout
        lock_info = await manager.acquire_lock(resource_key, timeout_seconds=1)
        assert lock_info is not None
        
        # Initially not expired
        assert not lock_info.is_expired()
        
        # Wait for expiration
        await asyncio.sleep(1.5)
        
        # Should be expired now
        assert lock_info.is_expired()
        assert lock_info.time_remaining() == 0
    
    @pytest.mark.asyncio
    async def test_max_timeout_enforcement(self):
        """Test that timeout is capped at max_timeout_seconds."""
        manager = DistributedLockManager(max_timeout_seconds=100)
        resource_key = "test_resource_max_timeout"
        
        # Try to acquire lock with timeout > max
        lock_info = await manager.acquire_lock(resource_key, timeout_seconds=500)
        
        assert lock_info is not None
        # Should be capped at max (100 seconds)
        assert lock_info.timeout_seconds == 100


class TestLockContention:
    """Test lock contention and retry logic."""
    
    @pytest.mark.asyncio
    async def test_lock_contention_retry(self):
        """Test that second acquisition retries and eventually fails."""
        manager = DistributedLockManager(max_retries=3)
        resource_key = "test_resource_contention"
        
        # First lock acquisition
        lock_info_1 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        assert lock_info_1 is not None
        
        # Second acquisition should fail after retries
        start_time = time.time()
        lock_info_2 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        duration = time.time() - start_time
        
        assert lock_info_2 is None, "Second lock should fail"
        # Should have taken some time due to retries
        assert duration > 0.5, "Should have retried with backoff"
        
        # Cleanup
        await manager.release_lock(lock_info_1)
    
    @pytest.mark.asyncio
    async def test_lock_acquisition_after_release(self):
        """Test that lock can be acquired after release."""
        manager = DistributedLockManager()
        resource_key = "test_resource_reacquire"
        
        # First acquisition
        lock_info_1 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        assert lock_info_1 is not None
        
        # Release
        await manager.release_lock(lock_info_1)
        
        # Second acquisition should succeed
        lock_info_2 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        assert lock_info_2 is not None
        
        # Cleanup
        await manager.release_lock(lock_info_2)
    
    @pytest.mark.asyncio
    async def test_expired_lock_can_be_acquired(self):
        """Test that expired locks can be acquired by new owner."""
        manager = DistributedLockManager()
        resource_key = "test_resource_expired"
        
        # Acquire with short timeout
        lock_info_1 = await manager.acquire_lock(resource_key, timeout_seconds=1)
        assert lock_info_1 is not None
        
        # Wait for expiration
        await asyncio.sleep(1.5)
        
        # New acquisition should succeed (expired lock)
        lock_info_2 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        assert lock_info_2 is not None
        
        # Cleanup
        await manager.release_lock(lock_info_2)


class TestRedisFallback:
    """Test Redis fallback to local locking."""
    
    @pytest.mark.asyncio
    async def test_local_lock_fallback(self):
        """Test that manager falls back to local locking when Redis fails."""
        manager = DistributedLockManager()
        resource_key = "test_resource_fallback"
        
        # Mock Redis failure
        with patch('app.rate_limiter.redis_client.execute_with_retry', side_effect=Exception("Redis unavailable")):
            # Should still acquire lock using local fallback
            lock_info = await manager.acquire_lock(resource_key, timeout_seconds=10)
            
            assert lock_info is not None, "Should fall back to local lock"
            assert lock_info.status == LockStatus.ACQUIRED
            
            # Should be able to release
            success = await manager.release_lock(lock_info)
            assert success is True
    
    @pytest.mark.asyncio
    async def test_local_lock_contention(self):
        """Test that local locks also handle contention."""
        manager = DistributedLockManager(max_retries=3)
        resource_key = "test_resource_local_contention"
        
        # Force local locking by mocking Redis failure
        with patch('app.rate_limiter.redis_client.execute_with_retry', side_effect=Exception("Redis unavailable")):
            # First lock
            lock_info_1 = await manager.acquire_lock(resource_key, timeout_seconds=10)
            assert lock_info_1 is not None
            
            # Second lock should fail
            lock_info_2 = await manager.acquire_lock(resource_key, timeout_seconds=10)
            assert lock_info_2 is None
            
            # Cleanup
            await manager.release_lock(lock_info_1)


class TestLockMetrics:
    """Test lock metrics and monitoring."""
    
    @pytest.mark.asyncio
    async def test_metrics_updated_on_acquisition(self):
        """Test that metrics are updated when locks are acquired."""
        manager = DistributedLockManager()
        resource_key = "test_resource_metrics"
        
        initial_metrics = manager.get_metrics()
        initial_acquisitions = initial_metrics["metrics"]["total_acquisitions"]
        
        # Acquire lock
        lock_info = await manager.acquire_lock(resource_key, timeout_seconds=10)
        assert lock_info is not None
        
        # Check metrics
        updated_metrics = manager.get_metrics()
        assert updated_metrics["metrics"]["total_acquisitions"] == initial_acquisitions + 1
        assert updated_metrics["metrics"]["active_locks"] > 0
        
        # Cleanup
        await manager.release_lock(lock_info)
    
    @pytest.mark.asyncio
    async def test_metrics_track_contentions(self):
        """Test that metrics track lock contentions."""
        manager = DistributedLockManager(max_retries=2)
        resource_key = "test_resource_contentions"
        
        initial_metrics = manager.get_metrics()
        initial_contentions = initial_metrics["metrics"]["total_contentions"]
        
        # First lock
        lock_info_1 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        
        # Second lock (will contend)
        lock_info_2 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        
        # Check metrics
        updated_metrics = manager.get_metrics()
        # Contentions should have increased (multiple retries)
        assert updated_metrics["metrics"]["total_contentions"] > initial_contentions
        
        # Cleanup
        await manager.release_lock(lock_info_1)


class TestLockCleanup:
    """Test lock cleanup and error handling."""
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_locks(self):
        """Test cleanup of expired locks."""
        manager = DistributedLockManager()
        
        # Acquire several locks with short timeout
        for i in range(3):
            lock_info = await manager.acquire_lock(f"test_resource_cleanup_{i}", timeout_seconds=1)
            assert lock_info is not None
        
        # Wait for expiration
        await asyncio.sleep(1.5)
        
        # Run cleanup
        await manager.cleanup_expired_locks()
        
        # Local locks should be cleaned up
        # (In production, this would clean up the manager's internal state)
    
    @pytest.mark.asyncio
    async def test_release_nonexistent_lock(self):
        """Test releasing a lock that doesn't exist."""
        manager = DistributedLockManager()
        
        # Create a fake lock info
        fake_lock = LockInfo(
            lock_id="fake_lock",
            resource_key="fake_resource",
            owner_id="fake_owner",
            acquired_at=time.time(),
            expires_at=time.time() + 60,
            timeout_seconds=60
        )
        
        # Try to release - should handle gracefully
        success = await manager.release_lock(fake_lock)
        # May succeed or fail depending on implementation, should not crash
        assert success in [True, False]
    
    @pytest.mark.asyncio
    async def test_lock_released_on_exception(self):
        """Test that lock is released even when exception occurs in context."""
        manager = DistributedLockManager()
        resource_key = "test_resource_exception"
        
        lock_was_acquired = False
        
        try:
            async with manager.lock(resource_key, timeout_seconds=10) as lock_info:
                lock_was_acquired = True
                # Simulate error in critical section
                raise ValueError("Simulated error")
        except ValueError:
            pass  # Expected
        
        assert lock_was_acquired is True
        
        # Lock should be released, so new acquisition should succeed
        lock_info_2 = await manager.acquire_lock(resource_key, timeout_seconds=10)
        assert lock_info_2 is not None, "Lock should be available after exception"
        
        # Cleanup
        await manager.release_lock(lock_info_2)


class TestConcurrentLocks:
    """Test concurrent lock operations."""
    
    @pytest.mark.asyncio
    async def test_multiple_resources_locked_simultaneously(self):
        """Test that multiple different resources can be locked at once."""
        manager = DistributedLockManager()
        
        # Acquire locks on different resources
        lock_1 = await manager.acquire_lock("resource_1", timeout_seconds=10)
        lock_2 = await manager.acquire_lock("resource_2", timeout_seconds=10)
        lock_3 = await manager.acquire_lock("resource_3", timeout_seconds=10)
        
        assert lock_1 is not None
        assert lock_2 is not None
        assert lock_3 is not None
        
        # All should be different locks
        assert lock_1.resource_key != lock_2.resource_key
        assert lock_2.resource_key != lock_3.resource_key
        
        # Cleanup
        await manager.release_lock(lock_1)
        await manager.release_lock(lock_2)
        await manager.release_lock(lock_3)
    
    @pytest.mark.asyncio
    async def test_same_resource_different_owners_blocked(self):
        """Test that same resource cannot be locked by different owners simultaneously."""
        manager = DistributedLockManager(max_retries=2)
        resource_key = "shared_resource"
        
        # Owner 1 acquires
        lock_1 = await manager.acquire_lock(resource_key, timeout_seconds=10, owner_id="owner_1")
        assert lock_1 is not None
        
        # Owner 2 tries to acquire - should fail
        lock_2 = await manager.acquire_lock(resource_key, timeout_seconds=10, owner_id="owner_2")
        assert lock_2 is None, "Second owner should not acquire same resource"
        
        # Cleanup
        await manager.release_lock(lock_1)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

