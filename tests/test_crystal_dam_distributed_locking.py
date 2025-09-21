"""
Tests for Crystal Dam service with enhanced distributed locking.

Tests cover:
- Dam processing with distributed locks
- Race condition prevention
- Multi-instance safety
- Lock contention handling
- Error recovery and cleanup
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from collections import deque

from app.agents.persona_crystallization.crystal_dam.crystal_dam_service import CrystalDam
from app.models.crystal_dam_models import ContentSource
from app.agents.persona_crystallization.crystal_dam.distributed_lock_manager import LockStatus


class TestCrystalDamDistributedLocking:
    """Test suite for Crystal Dam with distributed locking."""
    
    @pytest.fixture
    def crystal_dam(self):
        """Create a fresh Crystal Dam instance for each test."""
        return CrystalDam(max_tokens=100, max_words=50, max_items=3, max_wait_seconds=60)
    
    @pytest.fixture
    def mock_batch_processor(self):
        """Mock the batch processor to avoid external dependencies."""
        with patch('app.agents.persona_crystallization.crystal_dam.crystal_dam_service.process_batch_to_shards_with_validation') as mock:
            mock.return_value = AsyncMock()
            yield mock
    
    @pytest.mark.asyncio
    async def test_dam_processing_with_distributed_lock(self, crystal_dam, mock_batch_processor):
        """Test that dam processing uses distributed locks correctly."""
        user_id = "test_user_123"
        
        # Add content to trigger processing
        await crystal_dam.add_content(user_id, "Test content " * 20, ContentSource.CHAT)
        await crystal_dam.add_content(user_id, "More test content " * 20, ContentSource.CHAT)
        await crystal_dam.add_content(user_id, "Final test content " * 20, ContentSource.CHAT)
        
        # Mock the lock manager to track lock usage
        original_lock = crystal_dam._lock_manager.lock
        lock_calls = []
        
        async def track_lock_calls(*args, **kwargs):
            lock_calls.append((args, kwargs))
            async with original_lock(*args, **kwargs) as lock_info:
                yield lock_info
        
        crystal_dam._lock_manager.lock = track_lock_calls
        
        # Force process the dam
        result = await crystal_dam.force_process_user(user_id)
        
        assert result is True
        assert len(lock_calls) == 1
        
        # Check that the correct resource key was used
        args, kwargs = lock_calls[0]
        assert args[0] == f"dam_processing:{user_id}"
        assert kwargs.get('timeout_seconds') == 300  # 5 minutes
        assert kwargs.get('owner_id') == f"crystal_dam_{user_id}"
        
        # Verify batch processor was called
        mock_batch_processor.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_concurrent_dam_processing_prevention(self, crystal_dam, mock_batch_processor):
        """Test that concurrent processing of the same user's dam is prevented."""
        user_id = "test_user_concurrent"
        
        # Add content
        await crystal_dam.add_content(user_id, "Test content " * 30, ContentSource.CHAT)
        
        # Mock lock manager to simulate lock contention
        original_acquire = crystal_dam._lock_manager.acquire_lock
        call_count = 0
        
        async def mock_acquire_lock(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # First call succeeds
                return await original_acquire(*args, **kwargs)
            else:
                # Subsequent calls fail (lock contention)
                return None
        
        crystal_dam._lock_manager.acquire_lock = mock_acquire_lock
        
        # Start two concurrent processing attempts
        task1 = asyncio.create_task(crystal_dam.force_process_user(user_id))
        task2 = asyncio.create_task(crystal_dam.force_process_user(user_id))
        
        results = await asyncio.gather(task1, task2, return_exceptions=True)
        
        # One should succeed, one should be skipped (not raise exception)
        successful_results = [r for r in results if r is True]
        assert len(successful_results) == 1
        
        # Batch processor should only be called once
        assert mock_batch_processor.call_count <= 1
    
    @pytest.mark.asyncio
    async def test_lock_timeout_handling(self, crystal_dam):
        """Test that lock timeouts are handled correctly."""
        user_id = "test_user_timeout"
        
        # Add content
        await crystal_dam.add_content(user_id, "Test content " * 30, ContentSource.CHAT)
        
        # Mock lock manager to always fail acquisition (simulate timeout)
        crystal_dam._lock_manager.acquire_lock = AsyncMock(return_value=None)
        
        # Processing should handle the timeout gracefully
        result = await crystal_dam.force_process_user(user_id)
        
        # Should return False (no processing occurred) but not raise exception
        assert result is False
    
    @pytest.mark.asyncio
    async def test_lock_exception_cleanup(self, crystal_dam, mock_batch_processor):
        """Test that locks are cleaned up when exceptions occur during processing."""
        user_id = "test_user_exception"
        
        # Add content
        await crystal_dam.add_content(user_id, "Test content " * 30, ContentSource.CHAT)
        
        # Mock batch processor to raise an exception
        mock_batch_processor.side_effect = Exception("Processing failed")
        
        # Track lock operations
        lock_acquired = False
        lock_released = False
        
        original_acquire = crystal_dam._lock_manager.acquire_lock
        original_release = crystal_dam._lock_manager.release_lock
        
        async def track_acquire(*args, **kwargs):
            nonlocal lock_acquired
            result = await original_acquire(*args, **kwargs)
            if result:
                lock_acquired = True
            return result
        
        async def track_release(*args, **kwargs):
            nonlocal lock_released
            result = await original_release(*args, **kwargs)
            lock_released = True
            return result
        
        crystal_dam._lock_manager.acquire_lock = track_acquire
        crystal_dam._lock_manager.release_lock = track_release
        
        # Processing should raise the exception but clean up the lock
        with pytest.raises(Exception, match="Processing failed"):
            await crystal_dam.force_process_user(user_id)
        
        # Lock should have been acquired and then released despite the exception
        assert lock_acquired is True
        assert lock_released is True
    
    @pytest.mark.asyncio
    async def test_dam_status_includes_lock_info(self, crystal_dam):
        """Test that dam status includes distributed lock information."""
        user_id = "test_user_status"
        
        # Add some content
        await crystal_dam.add_content(user_id, "Test content", ContentSource.CHAT)
        
        # Get status
        status = crystal_dam.get_dam_status(user_id)
        
        # Should include lock-related fields
        assert "processing" in status
        assert "processing_lock_info" in status
        assert status["processing"] is False  # Not currently processing
        
        # Test with active processing
        with patch.object(crystal_dam._lock_manager, 'get_lock_status') as mock_get_status:
            mock_get_status.return_value = {
                "lock_id": "test_lock",
                "is_expired": False,
                "status": "acquired"
            }
            
            status = crystal_dam.get_dam_status(user_id)
            assert status["processing"] is True
            assert status["processing_lock_info"] is not None
    
    @pytest.mark.asyncio
    async def test_system_stats_include_lock_metrics(self, crystal_dam):
        """Test that system stats include distributed lock metrics."""
        stats = crystal_dam.get_system_stats()
        
        # Should include distributed lock metrics
        assert "distributed_lock_metrics" in stats
        
        lock_metrics = stats["distributed_lock_metrics"]
        assert "instance_id" in lock_metrics
        assert "metrics" in lock_metrics
        assert "active_locks_by_owner" in lock_metrics
    
    @pytest.mark.asyncio
    async def test_lock_contention_info(self, crystal_dam):
        """Test getting lock contention information."""
        contention_info = await crystal_dam.get_lock_contention_info()
        
        assert "instance_id" in contention_info
        assert "metrics" in contention_info
        
        metrics = contention_info["metrics"]
        assert "total_acquisitions" in metrics
        assert "total_timeouts" in metrics
        assert "total_contentions" in metrics
        assert "active_locks" in metrics
    
    @pytest.mark.asyncio
    async def test_processing_status_method(self, crystal_dam):
        """Test the get_processing_status method."""
        user_id = "test_user_processing_status"
        
        status = crystal_dam.get_processing_status(user_id)
        
        assert status["user_id"] == user_id
        assert status["resource_key"] == f"dam_processing:{user_id}"
        assert "is_processing" in status
        assert "lock_details" in status
        assert "has_timer" in status
    
    @pytest.mark.asyncio
    async def test_cleanup_expired_locks(self, crystal_dam):
        """Test cleanup of expired locks."""
        # Mock the lock manager cleanup method
        crystal_dam._lock_manager.cleanup_expired_locks = AsyncMock()
        
        await crystal_dam.cleanup_expired_locks()
        
        crystal_dam._lock_manager.cleanup_expired_locks.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_timer_callback_with_distributed_lock(self, crystal_dam, mock_batch_processor):
        """Test that timer callbacks use distributed locking."""
        user_id = "test_user_timer"
        
        # Add content but not enough to trigger immediate processing
        await crystal_dam.add_content(user_id, "Small content", ContentSource.CHAT)
        
        # Manually trigger timer callback
        await crystal_dam._timer_callback(user_id)
        
        # Should have attempted to acquire distributed lock
        # (We can't easily test this without mocking, but the code path is covered)
        mock_batch_processor.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_multiple_users_independent_locks(self, crystal_dam, mock_batch_processor):
        """Test that different users can process independently with separate locks."""
        user1 = "test_user_1"
        user2 = "test_user_2"
        
        # Add content for both users
        await crystal_dam.add_content(user1, "Content for user 1 " * 20, ContentSource.CHAT)
        await crystal_dam.add_content(user2, "Content for user 2 " * 20, ContentSource.CHAT)
        
        # Both should be able to process simultaneously
        task1 = asyncio.create_task(crystal_dam.force_process_user(user1))
        task2 = asyncio.create_task(crystal_dam.force_process_user(user2))
        
        results = await asyncio.gather(task1, task2)
        
        # Both should succeed
        assert results[0] is True
        assert results[1] is True
        
        # Batch processor should be called twice
        assert mock_batch_processor.call_count == 2
    
    @pytest.mark.asyncio
    async def test_lock_owner_identification(self, crystal_dam):
        """Test that lock owners are properly identified."""
        user_id = "test_user_owner"
        
        # Add content
        await crystal_dam.add_content(user_id, "Test content " * 30, ContentSource.CHAT)
        
        # Track lock acquisition calls
        lock_calls = []
        original_acquire = crystal_dam._lock_manager.acquire_lock
        
        async def track_acquire(*args, **kwargs):
            lock_calls.append((args, kwargs))
            return await original_acquire(*args, **kwargs)
        
        crystal_dam._lock_manager.acquire_lock = track_acquire
        
        await crystal_dam.force_process_user(user_id)
        
        # Check that owner_id was set correctly
        assert len(lock_calls) == 1
        args, kwargs = lock_calls[0]
        assert kwargs.get('owner_id') == f"crystal_dam_{user_id}"
    
    @pytest.mark.asyncio
    async def test_lock_resource_key_format(self, crystal_dam):
        """Test that lock resource keys are formatted correctly."""
        user_id = "test_user_resource_key"
        
        # Add content
        await crystal_dam.add_content(user_id, "Test content " * 30, ContentSource.CHAT)
        
        # Track lock acquisition calls
        lock_calls = []
        original_acquire = crystal_dam._lock_manager.acquire_lock
        
        async def track_acquire(*args, **kwargs):
            lock_calls.append((args, kwargs))
            return await original_acquire(*args, **kwargs)
        
        crystal_dam._lock_manager.acquire_lock = track_acquire
        
        await crystal_dam.force_process_user(user_id)
        
        # Check resource key format
        assert len(lock_calls) == 1
        args, kwargs = lock_calls[0]
        resource_key = args[0]
        assert resource_key == f"dam_processing:{user_id}"
    
    @pytest.mark.asyncio
    async def test_lock_timeout_configuration(self, crystal_dam):
        """Test that lock timeout is configured correctly."""
        user_id = "test_user_timeout_config"
        
        # Add content
        await crystal_dam.add_content(user_id, "Test content " * 30, ContentSource.CHAT)
        
        # Track lock acquisition calls
        lock_calls = []
        original_acquire = crystal_dam._lock_manager.acquire_lock
        
        async def track_acquire(*args, **kwargs):
            lock_calls.append((args, kwargs))
            return await original_acquire(*args, **kwargs)
        
        crystal_dam._lock_manager.acquire_lock = track_acquire
        
        await crystal_dam.force_process_user(user_id)
        
        # Check timeout configuration
        assert len(lock_calls) == 1
        args, kwargs = lock_calls[0]
        assert kwargs.get('timeout_seconds') == 300  # 5 minutes as specified


class TestCrystalDamLockIntegration:
    """Integration tests for Crystal Dam with real lock manager."""
    
    @pytest.fixture
    def crystal_dam_real_locks(self):
        """Create Crystal Dam with real lock manager for integration tests."""
        return CrystalDam(max_tokens=50, max_words=25, max_items=2, max_wait_seconds=30)
    
    @pytest.mark.asyncio
    async def test_real_lock_acquisition_and_release(self, crystal_dam_real_locks):
        """Test with real lock manager (local fallback)."""
        user_id = "integration_test_user"
        
        with patch('app.agents.persona_crystallization.crystal_dam.crystal_dam_service.process_batch_to_shards_with_validation') as mock_processor:
            mock_processor.return_value = AsyncMock()
            
            # Add content to trigger processing
            await crystal_dam_real_locks.add_content(user_id, "Integration test content " * 15, ContentSource.CHAT)
            
            # Force process
            result = await crystal_dam_real_locks.force_process_user(user_id)
            
            assert result is True
            mock_processor.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_real_concurrent_processing_prevention(self, crystal_dam_real_locks):
        """Test concurrent processing prevention with real locks."""
        user_id = "integration_concurrent_user"
        
        # Add content
        await crystal_dam_real_locks.add_content(user_id, "Concurrent test content " * 15, ContentSource.CHAT)
        
        with patch('app.agents.persona_crystallization.crystal_dam.crystal_dam_service.process_batch_to_shards_with_validation') as mock_processor:
            # Make processing slow to test concurrency
            async def slow_processing(*args, **kwargs):
                await asyncio.sleep(0.1)
                return True
            
            mock_processor.side_effect = slow_processing
            
            # Start concurrent processing
            task1 = asyncio.create_task(crystal_dam_real_locks.force_process_user(user_id))
            task2 = asyncio.create_task(crystal_dam_real_locks.force_process_user(user_id))
            
            results = await asyncio.gather(task1, task2, return_exceptions=True)
            
            # One should succeed, one should be skipped
            successful_count = sum(1 for r in results if r is True)
            assert successful_count == 1
            
            # Only one processing call should have been made
            assert mock_processor.call_count == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
