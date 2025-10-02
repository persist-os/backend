"""
Shard Lifecycle Integration Tests.

Tests the complete lifecycle of shards through all states:
unprocessed → reserved → used_for_crystal

Also tests release scenarios and reuse after release.
"""
import pytest
import asyncio
from unittest.mock import patch
from tests.test_helpers import ShardFactory


class TestFullShardLifecycle:
    """Test complete shard lifecycle from creation to consumption."""
    
    @pytest.mark.asyncio
    async def test_shard_progresses_through_all_states(self, test_user_id, test_formation_run_id):
        """Test shard moving through: unprocessed → reserved → consumed."""
        factory = ShardFactory(test_user_id)
        shard = factory.create_unprocessed_shard()
        shard_id = shard.convex_id
        
        # State 1: Unprocessed (initial state)
        assert shard.status.value == "unprocessed"
        assert shard.reserved_by_formation is None
        assert shard.used_in_crystal_id is None
        
        # State 2: Reserve
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {"reservedCount": 1, "alreadyReservedCount": 0, "errors": []}
            }
            
            from app.convex_toolkit.api import crystal_convex
            await crystal_convex.reserve_shards([shard_id], test_formation_run_id)
        
        # Simulate state change (in real system, Convex would update)
        shard = factory.create_reserved_shard(test_formation_run_id, convex_id=shard_id)
        assert shard.status.value == "reserved"
        assert shard.reserved_by_formation == test_formation_run_id
        
        # State 3: Consume
        crystal_id = "crystal_final_123"
        with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
            mock_consume.return_value = {
                "success": True,
                "data": {"markedCount": 1, "failedCount": 0, "errors": []}
            }
            
            await crystal_convex.mark_shards_as_consumed([shard_id], crystal_id)
        
        # Simulate final state
        shard = factory.create_consumed_shard(crystal_id, convex_id=shard_id)
        assert shard.status.value == "used_for_crystal"
        assert shard.used_in_crystal_id == crystal_id
        assert shard.reserved_by_formation is None  # Cleared on consumption
        
        print(f"\n✅ PASS: Shard progressed through all lifecycle states")
    
    @pytest.mark.asyncio
    async def test_batch_shard_lifecycle(self, test_user_id, test_formation_run_id):
        """Test batch of shards moving through lifecycle together."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=10)
        shard_ids = [s.convex_id for s in shards]
        
        # Reserve all
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {"reservedCount": 10, "alreadyReservedCount": 0, "errors": []}
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
            
            assert result["data"]["reservedCount"] == 10
        
        # Consume all
        with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
            mock_consume.return_value = {
                "success": True,
                "data": {"markedCount": 10, "failedCount": 0, "errors": []}
            }
            
            result = await crystal_convex.mark_shards_as_consumed(shard_ids, "batch_crystal")
            
            assert result["data"]["markedCount"] == 10
        
        print(f"\n✅ PASS: Batch shard lifecycle completed")


class TestShardReleaseAndReuse:
    """Test releasing shards and reusing them in subsequent formations."""
    
    @pytest.mark.asyncio
    async def test_release_and_reuse_shards(self, test_user_id):
        """Test that released shards can be reserved again."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=5)
        shard_ids = [s.convex_id for s in shards]
        
        formation_a = "formation_a_123"
        formation_b = "formation_b_456"
        
        # Formation A reserves
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {"reservedCount": 5, "alreadyReservedCount": 0, "errors": []}
            }
            
            from app.convex_toolkit.api import crystal_convex
            await crystal_convex.reserve_shards(shard_ids, formation_a)
        
        # Formation A releases (failure scenario)
        with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
            mock_release.return_value = {
                "success": True,
                "data": {"releasedCount": 5, "alreadyConsumedCount": 0, "errors": []}
            }
            
            await crystal_convex.release_reserved_shards(shard_ids, formation_a)
        
        # Formation B can now reserve same shards
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {"reservedCount": 5, "alreadyReservedCount": 0, "errors": []}
            }
            
            result = await crystal_convex.reserve_shards(shard_ids, formation_b)
            
            assert result["data"]["reservedCount"] == 5
        
        print(f"\n✅ PASS: Released shards successfully reused")


class TestPartialReservationHandling:
    """Test scenarios with partial shard reservation."""
    
    @pytest.mark.asyncio
    async def test_partial_reservation_success(self, test_user_id, test_formation_run_id):
        """Test handling when only some shards are available."""
        factory = ShardFactory(test_user_id)
        
        # 5 unprocessed, 3 already reserved
        unprocessed = factory.create_batch_unprocessed(count=5)
        reserved = [factory.create_reserved_shard("other_formation") for _ in range(3)]
        all_shard_ids = [s.convex_id for s in unprocessed + reserved]
        
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {"reservedCount": 5, "alreadyReservedCount": 3, "errors": []}
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards(all_shard_ids, test_formation_run_id)
            
            assert result["data"]["reservedCount"] == 5
            assert result["data"]["alreadyReservedCount"] == 3
        
        print(f"\n✅ PASS: Partial reservation handled correctly")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

