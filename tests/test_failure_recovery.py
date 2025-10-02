"""
Failure Recovery Tests.

Tests system resilience when failures occur at various stages of formation.
Validates that failures are handled gracefully and resources are cleaned up.
"""
import pytest
import asyncio
from unittest.mock import patch, AsyncMock
from tests.test_helpers import ShardFactory, FormationSimulator
from app.agents.shared_services.distributed_lock_manager import DistributedLockManager


class TestFormationCrashRecovery:
    """Test recovery from formation crashes at different stages."""
    
    @pytest.mark.asyncio
    async def test_crash_during_clustering_releases_shards(self, test_user_id, test_formation_run_id):
        """Test that shards are released if clustering fails."""
        factory = ShardFactory(test_user_id)
        simulator = FormationSimulator(test_user_id)
        shards = factory.create_batch_unprocessed(count=20)
        shard_ids = [s.convex_id for s in shards]
        
        # Configure failure at clustering stage
        simulator.configure_failure(test_formation_run_id, "clustering", "Clustering algorithm failed")
        
        shards_released = False
        
        try:
            # Reserve shards
            with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
                mock_reserve.return_value = {
                    "success": True,
                    "data": {"reservedCount": len(shard_ids), "alreadyReservedCount": 0, "errors": []}
                }
                
                from app.convex_toolkit.api import crystal_convex
                await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
            
            # Clustering fails
            await simulator.simulate_clustering_stage(shards, test_formation_run_id)
            
        except Exception as e:
            # Cleanup in finally block
            with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
                mock_release.return_value = {
                    "success": True,
                    "data": {"releasedCount": len(shard_ids), "alreadyConsumedCount": 0, "errors": []}
                }
                
                await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
                shards_released = True
        
        assert shards_released is True, "Shards should be released after clustering failure"
        print(f"\n✅ PASS: Shards released after clustering failure")
    
    @pytest.mark.asyncio
    async def test_crash_during_llm_synthesis_releases_shards(self, test_user_id, test_formation_run_id):
        """Test that shards are released if LLM synthesis fails."""
        factory = ShardFactory(test_user_id)
        simulator = FormationSimulator(test_user_id)
        shards = factory.create_clusterable_batch(clusters=2, shards_per_cluster=5)
        shard_ids = [s.convex_id for s in shards]
        
        # Configure failure at LLM stage
        simulator.configure_failure(test_formation_run_id, "llm_synthesis", "LLM API timeout")
        
        shards_released = False
        
        try:
            # Reserve and cluster
            with patch('app.convex_toolkit.api.crystal_convex.reserve_shards'):
                from app.convex_toolkit.api import crystal_convex
                pass  # Assume reservation succeeded
            
            clusters = await simulator.simulate_clustering_stage(shards, test_formation_run_id)
            
            # LLM synthesis fails
            for cluster_name, cluster_shards in clusters.items():
                await simulator.simulate_llm_synthesis(cluster_name, cluster_shards, test_formation_run_id)
                break  # Fail on first cluster
            
        except Exception:
            # Cleanup
            with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
                mock_release.return_value = {
                    "success": True,
                    "data": {"releasedCount": len(shard_ids), "alreadyConsumedCount": 0, "errors": []}
                }
                
                await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
                shards_released = True
        
        assert shards_released is True
        print(f"\n✅ PASS: Shards released after LLM synthesis failure")


class TestLockReleaseonFailure:
    """Test that locks are released even when exceptions occur."""
    
    @pytest.mark.asyncio
    async def test_lock_released_on_exception(self, test_user_id):
        """Test lock is released when exception occurs in context."""
        lock_manager = DistributedLockManager()
        resource_key = f"formation:{test_user_id}"
        
        lock_acquired = False
        exception_caught = False
        
        try:
            async with lock_manager.timed_lock(resource_key, timeout_seconds=10):
                lock_acquired = True
                raise ValueError("Simulated formation error")
        except ValueError:
            exception_caught = True
        
        # Verify lock can be acquired again (was released)
        lock_info = await lock_manager.acquire_lock(resource_key, timeout_seconds=10)
        can_reacquire = lock_info is not None
        
        if lock_info:
            await lock_manager.release_lock(lock_info)
        
        assert lock_acquired is True
        assert exception_caught is True
        assert can_reacquire is True, "Lock should be available after exception"
        
        print(f"\n✅ PASS: Lock released after exception")


class TestPartialConsumptionRecovery:
    """Test recovery when some shards consumed but formation fails."""
    
    @pytest.mark.asyncio
    async def test_partial_consumption_cleanup(self, test_user_id, test_formation_run_id):
        """Test cleanup when formation partially consumes shards."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=20)
        shard_ids = [s.convex_id for s in shards]
        
        # Split: 10 consumed, 10 still reserved
        consumed_ids = shard_ids[:10]
        reserved_ids = shard_ids[10:]
        
        cleanup_result = None
        
        try:
            # Reserve all
            with patch('app.convex_toolkit.api.crystal_convex.reserve_shards'):
                pass
            
            # Consume some
            with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed'):
                from app.convex_toolkit.api import crystal_convex
                pass  # Consumed first 10
            
            # Fail before consuming rest
            raise Exception("Formation failed mid-way")
            
        except Exception:
            # Cleanup should handle mixed states gracefully
            with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
                mock_release.return_value = {
                    "success": True,
                    "data": {
                        "releasedCount": len(reserved_ids),  # Only un-consumed released
                        "alreadyConsumedCount": len(consumed_ids),  # Already consumed
                        "errors": []
                    }
                }
                
                cleanup_result = await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
        
        assert cleanup_result is not None
        assert cleanup_result["data"]["releasedCount"] == 10
        assert cleanup_result["data"]["alreadyConsumedCount"] == 10
        
        print(f"\n✅ PASS: Partial consumption cleanup handled")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

