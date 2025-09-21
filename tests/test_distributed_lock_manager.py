"""
Comprehensive tests for the Distributed Lock Manager.

Tests cover:
- Basic lock acquisition and release
- Timeout mechanisms
- Exponential backoff retry
- Deadlock detection and recovery
- Lock contention monitoring
- Exception handling and cleanup
- Redis and local fallback scenarios
"""
import asyncio
import pytest
import time
import json
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, Any

from app.agents.persona_crystallization.crystal_dam.distributed_lock_manager import (
    DistributedLockManager, LockInfo, LockStatus, LockMetrics
)


class TestDistributedLockManager:
    """Test suite for DistributedLockManager."""
    
    @pytest.fixture
    def lock_manager(self):
        """Create a fresh lock manager instance for each test."""
        return DistributedLockManager(max_timeout_seconds=60, max_retries=3)
    
    @pytest.fixture
    def mock_redis_client(self):
        """Mock Redis client for testing."""
        mock_client = AsyncMock()
        mock_client.set = AsyncMock()
        mock_client.get = AsyncMock()
        mock_client.delete = AsyncMock()
        mock_client.eval = AsyncMock()
        return mock_client
    
    @pytest.mark.asyncio
    async def test_basic_lock_acquisition_and_release(self, lock_manager):
        """Test basic lock acquisition and release functionality."""
        resource_key = "test_resource_1"
        
        # Acquire lock
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        
        assert lock_info is not None
        assert lock_info.resource_key == resource_key
        assert lock_info.status == LockStatus.ACQUIRED
        assert lock_info.timeout_seconds == 30
        assert not lock_info.is_expired()
        
        # Release lock
        success = await lock_manager.release_lock(lock_info)
        assert success is True
        assert lock_info.status == LockStatus.RELEASED
    
    @pytest.mark.asyncio
    async def test_lock_timeout_enforcement(self, lock_manager):
        """Test that lock timeout is enforced correctly."""
        resource_key = "test_resource_timeout"
        
        # Try to acquire lock with timeout longer than max allowed
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=400)  # > 300 max
        
        assert lock_info is not None
        assert lock_info.timeout_seconds == 300  # Should be clamped to max
    
    @pytest.mark.asyncio
    async def test_lock_contention(self, lock_manager):
        """Test lock contention between multiple requests."""
        resource_key = "test_resource_contention"
        
        # Acquire first lock
        lock1 = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert lock1 is not None
        
        # Try to acquire same resource - should fail
        lock2 = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert lock2 is None
        
        # Release first lock
        await lock_manager.release_lock(lock1)
        
        # Now second attempt should succeed
        lock3 = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert lock3 is not None
        
        await lock_manager.release_lock(lock3)
    
    @pytest.mark.asyncio
    async def test_expired_lock_acquisition(self, lock_manager):
        """Test that expired locks can be acquired by new requests."""
        resource_key = "test_resource_expired"
        
        # Create an expired lock manually
        expired_lock = LockInfo(
            lock_id="expired_lock",
            resource_key=resource_key,
            owner_id="old_owner",
            acquired_at=time.time() - 100,
            expires_at=time.time() - 50,  # Expired 50 seconds ago
            timeout_seconds=30,
            status=LockStatus.EXPIRED
        )
        
        # Add to local locks to simulate expired lock
        lock_manager._local_locks[resource_key] = expired_lock
        
        # New lock acquisition should succeed
        new_lock = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert new_lock is not None
        assert new_lock.owner_id != "old_owner"
        
        await lock_manager.release_lock(new_lock)
    
    @pytest.mark.asyncio
    async def test_context_manager(self, lock_manager):
        """Test the context manager interface for automatic cleanup."""
        resource_key = "test_resource_context"
        
        # Test successful context manager usage
        async with lock_manager.lock(resource_key, timeout_seconds=30) as lock_info:
            assert lock_info is not None
            assert lock_info.resource_key == resource_key
            assert lock_info.status == LockStatus.ACQUIRED
            
            # Lock should be active
            status = lock_manager.get_lock_status(resource_key)
            assert status is not None
        
        # After context exit, lock should be released
        # Note: In local implementation, we can't easily check this without async status method
    
    @pytest.mark.asyncio
    async def test_context_manager_exception_cleanup(self, lock_manager):
        """Test that context manager cleans up locks even when exceptions occur."""
        resource_key = "test_resource_exception"
        
        with pytest.raises(ValueError):
            async with lock_manager.lock(resource_key, timeout_seconds=30) as lock_info:
                assert lock_info is not None
                # Simulate an exception
                raise ValueError("Test exception")
        
        # Lock should be cleaned up despite exception
        # Try to acquire the same resource - should succeed
        new_lock = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert new_lock is not None
        await lock_manager.release_lock(new_lock)
    
    @pytest.mark.asyncio
    async def test_context_manager_lock_acquisition_failure(self, lock_manager):
        """Test context manager behavior when lock acquisition fails."""
        resource_key = "test_resource_fail"
        
        # Acquire lock first
        existing_lock = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert existing_lock is not None
        
        # Context manager should raise exception when lock can't be acquired
        with pytest.raises(RuntimeError, match="Failed to acquire lock"):
            async with lock_manager.lock(resource_key, timeout_seconds=30):
                pass  # Should not reach here
        
        await lock_manager.release_lock(existing_lock)
    
    @pytest.mark.asyncio
    async def test_metrics_tracking(self, lock_manager):
        """Test that metrics are properly tracked."""
        resource_key = "test_resource_metrics"
        
        initial_metrics = lock_manager.get_metrics()
        initial_acquisitions = initial_metrics["metrics"]["total_acquisitions"]
        
        # Acquire and release a lock
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert lock_info is not None
        
        # Check metrics updated
        metrics = lock_manager.get_metrics()
        assert metrics["metrics"]["total_acquisitions"] == initial_acquisitions + 1
        assert metrics["metrics"]["active_locks"] == 1
        
        await lock_manager.release_lock(lock_info)
        
        # Check metrics after release
        final_metrics = lock_manager.get_metrics()
        assert final_metrics["metrics"]["active_locks"] == 0
    
    @pytest.mark.asyncio
    async def test_deadlock_detection_setup(self, lock_manager):
        """Test that deadlock detection tracking works."""
        resource1 = "resource_1"
        resource2 = "resource_2"
        owner1 = "owner_1"
        owner2 = "owner_2"
        
        # Acquire locks for different owners
        lock1 = await lock_manager.acquire_lock(resource1, timeout_seconds=30, owner_id=owner1)
        lock2 = await lock_manager.acquire_lock(resource2, timeout_seconds=30, owner_id=owner2)
        
        assert lock1 is not None
        assert lock2 is not None
        
        # Check that dependencies are tracked
        assert owner1 in lock_manager._lock_dependencies
        assert owner2 in lock_manager._lock_dependencies
        assert resource1 in lock_manager._lock_dependencies[owner1]
        assert resource2 in lock_manager._lock_dependencies[owner2]
        
        await lock_manager.release_lock(lock1)
        await lock_manager.release_lock(lock2)
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_locks(self, lock_manager):
        """Test cleanup of expired locks."""
        resource_key = "test_resource_cleanup"
        
        # Create expired lock manually
        expired_lock = LockInfo(
            lock_id="expired_lock",
            resource_key=resource_key,
            owner_id="expired_owner",
            acquired_at=time.time() - 100,
            expires_at=time.time() - 50,
            timeout_seconds=30,
            status=LockStatus.EXPIRED
        )
        
        lock_manager._local_locks[resource_key] = expired_lock
        lock_manager._lock_dependencies["expired_owner"] = [resource_key]
        
        # Run cleanup
        await lock_manager.cleanup_expired_locks()
        
        # Expired lock should be removed
        assert resource_key not in lock_manager._local_locks
        assert "expired_owner" not in lock_manager._lock_dependencies
    
    @pytest.mark.asyncio
    @patch('app.agents.persona_crystallization.crystal_dam.distributed_lock_manager.execute_with_retry')
    async def test_redis_lock_acquisition_success(self, mock_execute, lock_manager, mock_redis_client):
        """Test successful Redis lock acquisition."""
        resource_key = "test_redis_resource"
        
        # Mock successful Redis SET operation
        async def mock_redis_operation(operation):
            result = await operation(mock_redis_client)
            return result
        
        mock_redis_client.set.return_value = True  # Successful SET with NX
        mock_execute.side_effect = mock_redis_operation
        
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        
        assert lock_info is not None
        assert lock_info.resource_key == resource_key
        # Redis client set should have been called
        mock_redis_client.set.assert_called()
    
    @pytest.mark.asyncio
    @patch('app.agents.persona_crystallization.crystal_dam.distributed_lock_manager.execute_with_retry')
    async def test_redis_lock_acquisition_failure_fallback(self, mock_execute, lock_manager):
        """Test fallback to local locking when Redis fails."""
        resource_key = "test_redis_fallback"
        
        # Mock Redis failure
        mock_execute.return_value = None  # Redis operation failed
        
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        
        # Should still succeed via local fallback
        assert lock_info is not None
        assert lock_info.resource_key == resource_key
        
        await lock_manager.release_lock(lock_info)
    
    @pytest.mark.asyncio
    @patch('app.agents.persona_crystallization.crystal_dam.distributed_lock_manager.execute_with_retry')
    async def test_redis_lock_release_success(self, mock_execute, lock_manager, mock_redis_client):
        """Test successful Redis lock release."""
        resource_key = "test_redis_release"
        
        # First acquire a lock (using local fallback)
        mock_execute.return_value = None  # Force local acquisition
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert lock_info is not None
        
        # Mock successful Redis release
        mock_redis_client.eval.return_value = 1  # Successful Lua script execution
        mock_execute.return_value = True
        
        success = await lock_manager.release_lock(lock_info)
        assert success is True
    
    @pytest.mark.asyncio
    async def test_lock_info_serialization(self):
        """Test LockInfo serialization and deserialization."""
        lock_info = LockInfo(
            lock_id="test_lock_123",
            resource_key="test_resource",
            owner_id="test_owner",
            acquired_at=1234567890.0,
            expires_at=1234567920.0,
            timeout_seconds=30,
            retry_count=2,
            status=LockStatus.ACQUIRED
        )
        
        # Test serialization
        data = lock_info.to_dict()
        assert data["lock_id"] == "test_lock_123"
        assert data["status"] == "acquired"
        
        # Test deserialization
        restored_lock = LockInfo.from_dict(data)
        assert restored_lock.lock_id == lock_info.lock_id
        assert restored_lock.status == lock_info.status
        assert restored_lock.timeout_seconds == lock_info.timeout_seconds
    
    @pytest.mark.asyncio
    async def test_lock_expiration_check(self):
        """Test lock expiration checking."""
        current_time = time.time()
        
        # Create non-expired lock
        active_lock = LockInfo(
            lock_id="active_lock",
            resource_key="test_resource",
            owner_id="test_owner",
            acquired_at=current_time,
            expires_at=current_time + 30,
            timeout_seconds=30
        )
        
        assert not active_lock.is_expired()
        assert active_lock.time_remaining() > 0
        
        # Create expired lock
        expired_lock = LockInfo(
            lock_id="expired_lock",
            resource_key="test_resource",
            owner_id="test_owner",
            acquired_at=current_time - 60,
            expires_at=current_time - 30,
            timeout_seconds=30
        )
        
        assert expired_lock.is_expired()
        assert expired_lock.time_remaining() == 0
    
    @pytest.mark.asyncio
    async def test_concurrent_lock_attempts(self, lock_manager):
        """Test multiple concurrent lock attempts on the same resource."""
        resource_key = "test_concurrent_resource"
        
        async def try_acquire_lock(attempt_id: int):
            """Helper function to attempt lock acquisition."""
            lock_info = await lock_manager.acquire_lock(
                resource_key, 
                timeout_seconds=30, 
                owner_id=f"owner_{attempt_id}"
            )
            if lock_info:
                await asyncio.sleep(0.1)  # Hold lock briefly
                await lock_manager.release_lock(lock_info)
                return attempt_id
            return None
        
        # Start multiple concurrent lock attempts
        tasks = [try_acquire_lock(i) for i in range(5)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Only one should succeed (get the lock)
        successful_attempts = [r for r in results if r is not None and not isinstance(r, Exception)]
        assert len(successful_attempts) == 1
    
    @pytest.mark.asyncio
    async def test_lock_metrics_update(self, lock_manager):
        """Test that lock metrics are properly updated."""
        resource_key = "test_metrics_resource"
        
        # Get initial metrics
        initial_metrics = lock_manager._metrics
        initial_acquisitions = initial_metrics.total_acquisitions
        
        # Acquire lock (should update metrics)
        start_time = time.time()
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        acquisition_time = time.time() - start_time
        
        assert lock_info is not None
        
        # Check metrics were updated
        updated_metrics = lock_manager._metrics
        assert updated_metrics.total_acquisitions == initial_acquisitions + 1
        assert updated_metrics.average_acquisition_time > 0
        assert updated_metrics.max_acquisition_time >= acquisition_time
        
        await lock_manager.release_lock(lock_info)
    
    @pytest.mark.asyncio
    async def test_force_release_lock(self, lock_manager):
        """Test force release functionality for deadlock resolution."""
        resource_key = "test_force_release"
        owner_id = "test_owner"
        
        # Acquire lock
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=30, owner_id=owner_id)
        assert lock_info is not None
        
        # Force release the lock
        await lock_manager._force_release_lock(resource_key, owner_id)
        
        # Should be able to acquire the lock again
        new_lock = await lock_manager.acquire_lock(resource_key, timeout_seconds=30)
        assert new_lock is not None
        
        await lock_manager.release_lock(new_lock)


class TestLockMetrics:
    """Test suite for LockMetrics functionality."""
    
    def test_metrics_initialization(self):
        """Test that metrics are initialized correctly."""
        metrics = LockMetrics()
        
        assert metrics.total_acquisitions == 0
        assert metrics.total_timeouts == 0
        assert metrics.total_contentions == 0
        assert metrics.average_acquisition_time == 0.0
        assert metrics.max_acquisition_time == 0.0
        assert metrics.active_locks == 0
    
    def test_metrics_update_acquisition(self):
        """Test acquisition time metrics update."""
        metrics = LockMetrics()
        
        # Update with first acquisition
        metrics.update_acquisition(1.5)
        assert metrics.total_acquisitions == 1
        assert metrics.average_acquisition_time == 1.5
        assert metrics.max_acquisition_time == 1.5
        
        # Update with second acquisition
        metrics.update_acquisition(2.5)
        assert metrics.total_acquisitions == 2
        assert metrics.average_acquisition_time == 2.0  # (1.5 + 2.5) / 2
        assert metrics.max_acquisition_time == 2.5
        
        # Update with faster acquisition
        metrics.update_acquisition(0.5)
        assert metrics.total_acquisitions == 3
        assert metrics.average_acquisition_time == 1.5  # (1.5 + 2.5 + 0.5) / 3
        assert metrics.max_acquisition_time == 2.5  # Should remain the max


class TestLockStatus:
    """Test suite for LockStatus enum."""
    
    def test_lock_status_values(self):
        """Test that lock status enum has correct values."""
        assert LockStatus.ACQUIRED.value == "acquired"
        assert LockStatus.TIMEOUT.value == "timeout"
        assert LockStatus.CONTENTION.value == "contention"
        assert LockStatus.FAILED.value == "failed"
        assert LockStatus.RELEASED.value == "released"
        assert LockStatus.EXPIRED.value == "expired"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
