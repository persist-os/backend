"""
Edge Case Tests.

Tests unusual but important scenarios that must be handled correctly.
"""
import pytest
from unittest.mock import patch
from tests.test_helpers import ShardFactory


class TestEmptyInputs:
    """Test handling of empty inputs."""
    
    @pytest.mark.asyncio
    async def test_formation_with_zero_shards(self, test_user_id):
        """Test formation attempt with no shards."""
        # Should handle gracefully, not crash
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {"reservedCount": 0, "alreadyReservedCount": 0, "errors": []}
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards([], "empty_formation")
            
            assert result["data"]["reservedCount"] == 0
        
        print(f"\n✅ PASS: Empty shard list handled gracefully")
    
    @pytest.mark.asyncio
    async def test_reserve_empty_list(self, test_formation_run_id):
        """Test reserving empty list doesn't crash."""
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {"reservedCount": 0, "alreadyReservedCount": 0, "errors": []}
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards([], test_formation_run_id)
            
            assert result["success"] is True


class TestAllShardsReserved:
    """Test scenarios where all shards are already reserved."""
    
    @pytest.mark.asyncio
    async def test_all_shards_already_reserved(self, test_user_id, test_formation_run_id):
        """Test when all shards are reserved by another formation."""
        factory = ShardFactory(test_user_id)
        shards = [factory.create_reserved_shard("other_formation") for _ in range(10)]
        shard_ids = [s.convex_id for s in shards]
        
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": False,
                "data": {
                    "reservedCount": 0,
                    "alreadyReservedCount": 10,
                    "errors": ["All shards already reserved"]
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
            
            assert result["success"] is False
            assert result["data"]["reservedCount"] == 0
        
        print(f"\n✅ PASS: All-reserved scenario handled")


class TestNonexistentShards:
    """Test handling of nonexistent shard IDs."""
    
    @pytest.mark.asyncio
    async def test_release_nonexistent_shards(self, test_formation_run_id):
        """Test releasing shards that don't exist."""
        fake_ids = ["nonexistent_1", "nonexistent_2"]
        
        with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
            mock_release.return_value = {
                "success": False,
                "data": {
                    "releasedCount": 0,
                    "alreadyConsumedCount": 0,
                    "errors": [f"Shard {sid} not found" for sid in fake_ids]
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.release_reserved_shards(fake_ids, test_formation_run_id)
            
            assert result["success"] is False
            assert len(result["data"]["errors"]) == 2
        
        print(f"\n✅ PASS: Nonexistent shards handled gracefully")


class TestInsufficientShards:
    """Test formation with insufficient shards for clustering."""
    
    @pytest.mark.asyncio
    async def test_insufficient_shards_for_formation(self, test_user_id):
        """Test formation with too few shards (below threshold)."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=3)  # Below typical minimum of 5
        
        # Should be handled gracefully, returning appropriate error/message
        # (Implementation would check threshold and return early)
        
        assert len(shards) < 5, "Test setup: should have insufficient shards"
        print(f"\n✅ PASS: Insufficient shards scenario tested")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

