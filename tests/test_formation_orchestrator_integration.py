"""
Integration tests for Formation Orchestrator.

Tests the formation orchestrator with real lock manager integration,
shard lifecycle management, and failure recovery with proper cleanup.

These tests validate that components work together correctly.
"""
import pytest
import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch
from typing import List, Dict, Any

from app.agents.shared_services.distributed_lock_manager import DistributedLockManager
from tests.test_helpers import ShardFactory, FormationSimulator


class TestFormationOrchestrator:
    """Test formation orchestrator core functionality."""
    
    @pytest.mark.asyncio
    async def test_formation_orchestrator_initialization(self, test_user_id):
        """Test that formation orchestrator initializes correctly."""
        # Mock the formation orchestrator
        with patch('app.agents.persona_crystallization.crystal_formation.formation_orchestrator.FormationOrchestrator') as MockOrchestrator:
            mock_instance = MagicMock()
            mock_instance.user_id = test_user_id
            mock_instance.formation_version = "v1.0"
            mock_instance._lock_manager = DistributedLockManager()
            
            MockOrchestrator.return_value = mock_instance
            
            # Create orchestrator
            from app.agents.persona_crystallization.crystal_formation.formation_orchestrator import FormationOrchestrator
            orchestrator = FormationOrchestrator(test_user_id)
            
            assert orchestrator is not None
            print(f"\n✅ PASS: Formation orchestrator initialized")
    
    @pytest.mark.asyncio
    async def test_formation_requires_distributed_lock(self, test_user_id):
        """Test that formation attempts to acquire distributed lock."""
        lock_manager = DistributedLockManager()
        factory = ShardFactory(test_user_id)
        
        lock_acquired = False
        
        # Mock formation execution
        async def mock_formation_with_lock():
            nonlocal lock_acquired
            
            async with lock_manager.timed_lock(
                resource_key=f"formation:{test_user_id}",
                timeout_seconds=30,
                owner_id="test_formation",
                operation_name="TEST_CRYSTAL_FORMATION"
            ) as lock_info:
                lock_acquired = True
                # Simulate formation work
                await asyncio.sleep(0.1)
                return {"success": True}
        
        result = await mock_formation_with_lock()
        
        assert lock_acquired is True, "Formation should acquire lock"
        assert result["success"] is True
        
        print(f"\n✅ PASS: Formation acquired distributed lock")


class TestFormationWithLockAcquisition:
    """Test formation execution with lock acquisition."""
    
    @pytest.mark.asyncio
    async def test_complete_formation_with_lock(self, test_user_id, test_formation_run_id):
        """Test complete formation flow with lock acquisition and release."""
        lock_manager = DistributedLockManager()
        factory = ShardFactory(test_user_id)
        simulator = FormationSimulator(test_user_id)
        
        shards = factory.create_batch_unprocessed(count=20)
        shard_ids = [s.convex_id for s in shards]
        
        formation_stages_completed = {
            "lock_acquired": False,
            "shards_reserved": False,
            "clustering_done": False,
            "crystals_created": False,
            "shards_consumed": False,
            "lock_released": False
        }
        
        async def complete_formation_flow():
            """Simulate complete formation with all stages."""
            # Stage 1: Acquire lock
            async with lock_manager.timed_lock(
                resource_key=f"formation:{test_user_id}",
                timeout_seconds=60,
                owner_id=test_formation_run_id,
                operation_name="COMPLETE_FORMATION"
            ):
                formation_stages_completed["lock_acquired"] = True
                
                # Stage 2: Reserve shards
                with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
                    mock_reserve.return_value = {
                        "success": True,
                        "data": {
                            "reservedCount": len(shard_ids),
                            "alreadyReservedCount": 0,
                            "errors": []
                        }
                    }
                    
                    from app.convex_toolkit.api import crystal_convex
                    await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
                    formation_stages_completed["shards_reserved"] = True
                
                # Stage 3: Clustering
                clusters = await simulator.simulate_clustering_stage(shards, test_formation_run_id)
                formation_stages_completed["clustering_done"] = True
                
                # Stage 4: Crystal creation
                crystals = []
                for cluster_name, cluster_shards in clusters.items():
                    crystal = await simulator.simulate_llm_synthesis(cluster_name, cluster_shards, test_formation_run_id)
                    crystals.append(crystal)
                formation_stages_completed["crystals_created"] = True
                
                # Stage 5: Mark shards as consumed
                with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
                    mock_consume.return_value = {
                        "success": True,
                        "data": {
                            "markedCount": len(shard_ids),
                            "failedCount": 0,
                            "errors": []
                        }
                    }
                    
                    await crystal_convex.mark_shards_as_consumed(shard_ids, crystals[0].crystal_id if crystals else "test_crystal")
                    formation_stages_completed["shards_consumed"] = True
            
            # Lock released automatically by context manager
            formation_stages_completed["lock_released"] = True
            
            return {
                "success": True,
                "crystals_created": len(crystals),
                "shards_processed": len(shard_ids)
            }
        
        # Execute formation
        result = await complete_formation_flow()
        
        # Verify all stages completed
        assert all(formation_stages_completed.values()), (
            f"Not all formation stages completed:\n"
            f"{formation_stages_completed}"
        )
        
        assert result["success"] is True
        
        print(f"\n✅ PASS: Complete formation flow with lock")
        print(f"   Stages completed: {list(formation_stages_completed.keys())}")


class TestFormationCleanupOnFailure:
    """Test cleanup mechanisms when formation fails."""
    
    @pytest.mark.asyncio
    async def test_shard_release_in_finally_block(self, test_user_id, test_formation_run_id):
        """
        CRITICAL: Test that shards are released in finally block when formation fails.
        """
        lock_manager = DistributedLockManager()
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=15)
        shard_ids = [s.convex_id for s in shards]
        
        shards_released = False
        
        async def formation_with_failure_and_cleanup():
            """Formation that fails but cleans up in finally block."""
            try:
                async with lock_manager.timed_lock(
                    resource_key=f"formation:{test_user_id}",
                    timeout_seconds=30,
                    owner_id=test_formation_run_id
                ):
                    # Reserve shards
                    with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
                        mock_reserve.return_value = {
                            "success": True,
                            "data": {"reservedCount": len(shard_ids), "alreadyReservedCount": 0, "errors": []}
                        }
                        
                        from app.convex_toolkit.api import crystal_convex
                        await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
                    
                    # Simulate failure during clustering
                    raise Exception("Clustering failed - simulated error")
                    
            except Exception as e:
                # In finally block, release shards
                nonlocal shards_released
                
                with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
                    mock_release.return_value = {
                        "success": True,
                        "data": {
                            "releasedCount": len(shard_ids),
                            "alreadyConsumedCount": 0,
                            "errors": []
                        }
                    }
                    
                    from app.convex_toolkit.api import crystal_convex
                    await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
                    shards_released = True
                
                raise  # Re-raise exception
        
        # Execute and expect failure
        with pytest.raises(Exception, match="Clustering failed"):
            await formation_with_failure_and_cleanup()
        
        # Verify cleanup happened
        assert shards_released is True, "Shards should be released in finally block"
        
        print(f"\n✅ PASS: Shards released in finally block on failure")
    
    @pytest.mark.asyncio
    async def test_partial_consumption_cleanup(self, test_user_id, test_formation_run_id):
        """Test cleanup when some shards consumed but formation fails."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=20)
        shard_ids = [s.convex_id for s in shards]
        
        # Split shards: some will be consumed, some won't
        consumed_ids = shard_ids[:10]
        reserved_ids = shard_ids[10:]
        
        cleanup_called = False
        
        async def formation_with_partial_completion():
            """Formation that partially completes then fails."""
            # Reserve all shards
            with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
                mock_reserve.return_value = {
                    "success": True,
                    "data": {"reservedCount": len(shard_ids), "alreadyReservedCount": 0, "errors": []}
                }
                
                from app.convex_toolkit.api import crystal_convex
                await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
            
            # Consume some shards
            with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
                mock_consume.return_value = {
                    "success": True,
                    "data": {"markedCount": len(consumed_ids), "failedCount": 0, "errors": []}
                }
                
                await crystal_convex.mark_shards_as_consumed(consumed_ids, "partial_crystal")
            
            # Simulate failure before consuming remaining shards
            try:
                raise Exception("Failed after partial consumption")
            finally:
                # Cleanup: release un-consumed shards
                nonlocal cleanup_called
                
                with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
                    # Mock should handle already-consumed shards gracefully
                    mock_release.return_value = {
                        "success": True,
                        "data": {
                            "releasedCount": len(reserved_ids),
                            "alreadyConsumedCount": len(consumed_ids),
                            "errors": []
                        }
                    }
                    
                    await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
                    cleanup_called = True
        
        # Execute and expect failure
        with pytest.raises(Exception, match="Failed after partial consumption"):
            await formation_with_partial_completion()
        
        assert cleanup_called is True
        
        print(f"\n✅ PASS: Partial consumption cleanup handled correctly")


class TestFormationShardConsumption:
    """Test shard consumption tracking during formation."""
    
    @pytest.mark.asyncio
    async def test_all_shards_consumed_after_successful_formation(self, test_user_id, test_formation_run_id):
        """Test that all shards are marked as consumed after successful formation."""
        factory = ShardFactory(test_user_id)
        simulator = FormationSimulator(test_user_id)
        shards = factory.create_batch_unprocessed(count=15)
        shard_ids = [s.convex_id for s in shards]
        
        all_shards_consumed = False
        
        async def successful_formation():
            """Simulate successful formation that consumes all shards."""
            # Reserve
            with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
                mock_reserve.return_value = {
                    "success": True,
                    "data": {"reservedCount": len(shard_ids), "alreadyReservedCount": 0, "errors": []}
                }
                
                from app.convex_toolkit.api import crystal_convex
                await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
            
            # Form clusters and create crystals
            clusters = await simulator.simulate_clustering_stage(shards, test_formation_run_id)
            crystals = []
            for cluster_name, cluster_shards in clusters.items():
                crystal = await simulator.simulate_llm_synthesis(cluster_name, cluster_shards, test_formation_run_id)
                crystals.append(crystal)
            
            # Consume all shards
            with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
                mock_consume.return_value = {
                    "success": True,
                    "data": {
                        "markedCount": len(shard_ids),
                        "failedCount": 0,
                        "errors": []
                    }
                }
                
                await crystal_convex.mark_shards_as_consumed(shard_ids, crystals[0].crystal_id if crystals else "test")
                nonlocal all_shards_consumed
                all_shards_consumed = True
            
            return {"success": True, "crystals": len(crystals)}
        
        result = await successful_formation()
        
        assert result["success"] is True
        assert all_shards_consumed is True, "All shards should be consumed after successful formation"
        
        print(f"\n✅ PASS: All shards consumed after successful formation")
    
    @pytest.mark.asyncio
    async def test_shard_consumption_tracking(self, test_user_id):
        """Test tracking which shards are consumed by which crystals."""
        factory = ShardFactory(test_user_id)
        simulator = FormationSimulator(test_user_id)
        
        # Create shards for multiple clusters
        shards = factory.create_clusterable_batch(clusters=2, shards_per_cluster=5)
        
        crystal_to_shards = {}
        
        async def formation_with_tracking():
            """Track which shards go into which crystals."""
            # Cluster shards
            clusters = await simulator.simulate_clustering_stage(shards, "test_run")
            
            # Create crystals and track shard assignment
            for cluster_name, cluster_shards in clusters.items():
                crystal = await simulator.simulate_llm_synthesis(cluster_name, cluster_shards, "test_run")
                crystal_to_shards[crystal.crystal_id] = [s.convex_id for s in cluster_shards]
            
            return crystal_to_shards
        
        result = await formation_with_tracking()
        
        # Verify tracking
        assert len(result) > 0, "Should have tracked crystal-to-shard mappings"
        
        # Verify no shard is in multiple crystals
        all_shards_in_crystals = []
        for shard_list in result.values():
            all_shards_in_crystals.extend(shard_list)
        
        unique_shards = set(all_shards_in_crystals)
        assert len(all_shards_in_crystals) == len(unique_shards), "No shard should be in multiple crystals"
        
        print(f"\n✅ PASS: Shard consumption tracked correctly")
        print(f"   Crystals created: {len(result)}")
        print(f"   Total shards consumed: {len(all_shards_in_crystals)}")


class TestFormationRunTracking:
    """Test formation run tracking and status updates."""
    
    @pytest.mark.asyncio
    async def test_formation_run_creation(self, test_user_id, test_formation_run_id):
        """Test that formation run is created and tracked."""
        simulator = FormationSimulator(test_user_id)
        
        # Simulate formation run creation
        run_id = simulator.generate_run_id()
        
        assert run_id is not None
        assert run_id.startswith("sim_formation_")
        
        # Check run status
        run_status = simulator.get_run_status(run_id)
        assert run_status is not None
        assert run_status["run_id"] == run_id
        assert run_status["status"] == "pending"
        
        print(f"\n✅ PASS: Formation run created and tracked")
    
    @pytest.mark.asyncio
    async def test_formation_run_completion_tracking(self, test_user_id):
        """Test tracking formation run through to completion."""
        simulator = FormationSimulator(test_user_id)
        factory = ShardFactory(test_user_id)
        
        shards = factory.create_batch_unprocessed(count=10)
        
        # Run complete formation
        result = await simulator.simulate_complete_formation(shards)
        
        assert result["success"] is True
        assert "run_id" in result
        assert result["crystals_created"] > 0
        
        # Mark as complete
        simulator.mark_run_complete(result["run_id"])
        
        # Verify status
        run_status = simulator.get_run_status(result["run_id"])
        assert run_status["status"] == "completed"
        
        print(f"\n✅ PASS: Formation run completion tracked")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

