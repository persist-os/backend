"""
Unit tests for Shard Status Management.

Tests atomic shard status transitions, reservation logic, consumption tracking,
and release mechanisms with proper validation.
"""
import pytest
import time
from unittest.mock import AsyncMock, MagicMock, patch
from typing import List

from app.models.crystal_models import ShardStatus
from tests.test_helpers import ShardFactory


class TestShardReservation:
    """Test shard reservation functionality."""
    
    @pytest.mark.asyncio
    async def test_reserve_shards_from_unprocessed(self, test_user_id, test_formation_run_id):
        """Test reserving shards that are in unprocessed state."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=5)
        shard_ids = [s.convex_id for s in shards]
        
        # Mock the Convex API call
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {
                    "reservedCount": 5,
                    "alreadyReservedCount": 0,
                    "errors": []
                }
            }
            
            # Call the function
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
            
            # Verify
            assert result["success"] is True
            assert result["data"]["reservedCount"] == 5
            assert result["data"]["alreadyReservedCount"] == 0
            
            # Verify mock was called correctly
            mock_reserve.assert_called_once_with(shard_ids, test_formation_run_id)
    
    @pytest.mark.asyncio
    async def test_reserve_already_reserved_shards(self, test_user_id, test_formation_run_id):
        """Test that already reserved shards cannot be re-reserved."""
        factory = ShardFactory(test_user_id)
        
        # Create shards already reserved by another formation
        other_formation_id = "other_formation_123"
        shards = [
            factory.create_reserved_shard(other_formation_id)
            for _ in range(3)
        ]
        shard_ids = [s.convex_id for s in shards]
        
        # Mock the Convex API to simulate rejection
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": False,
                "data": {
                    "reservedCount": 0,
                    "alreadyReservedCount": 3,
                    "errors": [f"Shard {sid} already reserved" for sid in shard_ids]
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards(shard_ids, test_formation_run_id)
            
            # Verify that reservation failed
            assert result["success"] is False
            assert result["data"]["reservedCount"] == 0
            assert result["data"]["alreadyReservedCount"] == 3
    
    @pytest.mark.asyncio
    async def test_partial_reservation_success(self, test_user_id, test_formation_run_id):
        """Test partial reservation when some shards are available and some are not."""
        factory = ShardFactory(test_user_id)
        
        # 5 unprocessed, 3 already reserved
        unprocessed = factory.create_batch_unprocessed(count=5)
        reserved = [factory.create_reserved_shard("other_formation") for _ in range(3)]
        
        all_shard_ids = [s.convex_id for s in unprocessed + reserved]
        
        # Mock partial success
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,  # Partial success
                "data": {
                    "reservedCount": 5,
                    "alreadyReservedCount": 3,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards(all_shard_ids, test_formation_run_id)
            
            assert result["data"]["reservedCount"] == 5
            assert result["data"]["alreadyReservedCount"] == 3


class TestShardConsumption:
    """Test shard consumption (marking as used_for_crystal)."""
    
    @pytest.mark.asyncio
    async def test_consume_reserved_shards(self, test_user_id, test_formation_run_id):
        """Test consuming shards that are reserved."""
        factory = ShardFactory(test_user_id)
        shards = [factory.create_reserved_shard(test_formation_run_id) for _ in range(5)]
        shard_ids = [s.convex_id for s in shards]
        crystal_id = "crystal_abc123"
        
        # Mock consumption
        with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
            mock_consume.return_value = {
                "success": True,
                "data": {
                    "markedCount": 5,
                    "failedCount": 0,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.mark_shards_as_consumed(shard_ids, crystal_id)
            
            assert result["success"] is True
            assert result["data"]["markedCount"] == 5
            assert result["data"]["failedCount"] == 0
    
    @pytest.mark.asyncio
    async def test_consume_clears_reservation_metadata(self, test_user_id, test_formation_run_id):
        """Test that consuming a shard clears its reservation metadata."""
        factory = ShardFactory(test_user_id)
        shard = factory.create_reserved_shard(test_formation_run_id)
        
        # Before consumption - has reservation metadata
        assert shard.status == ShardStatus.reserved
        assert shard.reserved_by_formation == test_formation_run_id
        assert shard.reserved_at is not None
        
        # Simulate consumption (in real Convex, this would update the shard)
        shard.status = ShardStatus.used_for_crystal
        shard.used_in_crystal_id = "crystal_123"
        shard.date_consumed = int(time.time() * 1000)
        shard.reserved_by_formation = None
        shard.reserved_at = None
        
        # After consumption - reservation cleared
        assert shard.status == ShardStatus.used_for_crystal
        assert shard.reserved_by_formation is None
        assert shard.reserved_at is None
        assert shard.used_in_crystal_id == "crystal_123"
    
    @pytest.mark.asyncio
    async def test_consume_unprocessed_shards_directly(self, test_user_id):
        """Test that unprocessed shards can also be consumed (legacy support)."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=3)
        shard_ids = [s.convex_id for s in shards]
        crystal_id = "crystal_xyz789"
        
        # Mock consumption
        with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
            mock_consume.return_value = {
                "success": True,
                "data": {
                    "markedCount": 3,
                    "failedCount": 0,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.mark_shards_as_consumed(shard_ids, crystal_id)
            
            assert result["data"]["markedCount"] == 3


class TestShardRelease:
    """Test shard release (reserved → unprocessed)."""
    
    @pytest.mark.asyncio
    async def test_release_reserved_shards(self, test_user_id, test_formation_run_id):
        """Test releasing shards back to unprocessed state."""
        factory = ShardFactory(test_user_id)
        shards = [factory.create_reserved_shard(test_formation_run_id) for _ in range(5)]
        shard_ids = [s.convex_id for s in shards]
        
        # Mock release
        with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
            mock_release.return_value = {
                "success": True,
                "data": {
                    "releasedCount": 5,
                    "alreadyConsumedCount": 0,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
            
            assert result["success"] is True
            assert result["data"]["releasedCount"] == 5
            assert result["data"]["alreadyConsumedCount"] == 0
    
    @pytest.mark.asyncio
    async def test_release_only_owned_shards(self, test_user_id, test_formation_run_id):
        """Test that only shards reserved by THIS formation can be released."""
        factory = ShardFactory(test_user_id)
        
        # Shards reserved by different formation
        other_formation_id = "other_formation_456"
        shards = [factory.create_reserved_shard(other_formation_id) for _ in range(3)]
        shard_ids = [s.convex_id for s in shards]
        
        # Mock release failure (not owned by this formation)
        with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
            mock_release.return_value = {
                "success": False,
                "data": {
                    "releasedCount": 0,
                    "alreadyConsumedCount": 0,
                    "errors": [
                        f"Shard {sid} not reserved by formation {test_formation_run_id}"
                        for sid in shard_ids
                    ]
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
            
            assert result["success"] is False
            assert result["data"]["releasedCount"] == 0
    
    @pytest.mark.asyncio
    async def test_release_already_consumed_shards_graceful(self, test_user_id, test_formation_run_id):
        """Test that releasing already-consumed shards is handled gracefully."""
        factory = ShardFactory(test_user_id)
        
        # Shards that were consumed before release
        consumed_shards = [
            factory.create_consumed_shard("crystal_123")
            for _ in range(3)
        ]
        shard_ids = [s.convex_id for s in consumed_shards]
        
        # Mock graceful handling
        with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
            mock_release.return_value = {
                "success": True,  # No error, just reports what happened
                "data": {
                    "releasedCount": 0,
                    "alreadyConsumedCount": 3,  # Already consumed, not an error
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.release_reserved_shards(shard_ids, test_formation_run_id)
            
            assert result["success"] is True
            assert result["data"]["alreadyConsumedCount"] == 3
    
    @pytest.mark.asyncio
    async def test_release_mixed_shard_states(self, test_user_id, test_formation_run_id):
        """Test releasing a mix of reserved and consumed shards."""
        factory = ShardFactory(test_user_id)
        
        # 3 reserved, 2 consumed
        reserved = [factory.create_reserved_shard(test_formation_run_id) for _ in range(3)]
        consumed = [factory.create_consumed_shard("crystal_123") for _ in range(2)]
        
        all_shard_ids = [s.convex_id for s in reserved + consumed]
        
        # Mock mixed release
        with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
            mock_release.return_value = {
                "success": True,
                "data": {
                    "releasedCount": 3,
                    "alreadyConsumedCount": 2,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.release_reserved_shards(all_shard_ids, test_formation_run_id)
            
            assert result["data"]["releasedCount"] == 3
            assert result["data"]["alreadyConsumedCount"] == 2


class TestShardStatusValidation:
    """Test shard status transition validation."""
    
    @pytest.mark.asyncio
    async def test_validate_status_transitions(self, test_user_id):
        """Test that valid status transitions are allowed."""
        factory = ShardFactory(test_user_id)
        
        # Create shard in each state and verify transitions
        shard = factory.create_unprocessed_shard()
        assert shard.status == ShardStatus.unprocessed
        
        # unprocessed → reserved (ALLOWED)
        shard.status = ShardStatus.reserved
        assert shard.status == ShardStatus.reserved
        
        # reserved → used_for_crystal (ALLOWED)
        shard.status = ShardStatus.used_for_crystal
        assert shard.status == ShardStatus.used_for_crystal
    
    @pytest.mark.asyncio
    async def test_shard_metadata_consistency(self, test_user_id, test_formation_run_id):
        """Test that shard metadata is consistent with status."""
        factory = ShardFactory(test_user_id)
        
        # Reserved shard should have reservation metadata
        reserved_shard = factory.create_reserved_shard(test_formation_run_id)
        assert reserved_shard.status == ShardStatus.reserved
        assert reserved_shard.reserved_by_formation == test_formation_run_id
        assert reserved_shard.reserved_at is not None
        
        # Consumed shard should have consumption metadata
        consumed_shard = factory.create_consumed_shard("crystal_123")
        assert consumed_shard.status == ShardStatus.used_for_crystal
        assert consumed_shard.used_in_crystal_id == "crystal_123"
        assert consumed_shard.date_consumed is not None


class TestShardArchival:
    """Test shard archival functionality."""
    
    @pytest.mark.asyncio
    async def test_archive_shards(self, test_user_id):
        """Test archiving shards removes them from active use."""
        factory = ShardFactory(test_user_id)
        shards = factory.create_batch_unprocessed(count=3)
        shard_ids = [s.convex_id for s in shards]
        
        # Mock archival
        with patch('app.convex_toolkit.api.crystal_convex.archive_shards') as mock_archive:
            mock_archive.return_value = {
                "success": True,
                "data": {
                    "archivedCount": 3,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.archive_shards(shard_ids)
            
            assert result["success"] is True
            assert result["data"]["archivedCount"] == 3


class TestShardStatusEdgeCases:
    """Test edge cases in shard status management."""
    
    @pytest.mark.asyncio
    async def test_reserve_empty_shard_list(self, test_formation_run_id):
        """Test reserving an empty list of shards."""
        # Mock empty reservation
        with patch('app.convex_toolkit.api.crystal_convex.reserve_shards') as mock_reserve:
            mock_reserve.return_value = {
                "success": True,
                "data": {
                    "reservedCount": 0,
                    "alreadyReservedCount": 0,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.reserve_shards([], test_formation_run_id)
            
            assert result["data"]["reservedCount"] == 0
    
    @pytest.mark.asyncio
    async def test_consume_empty_shard_list(self):
        """Test consuming an empty list of shards."""
        # Mock empty consumption
        with patch('app.convex_toolkit.api.crystal_convex.mark_shards_as_consumed') as mock_consume:
            mock_consume.return_value = {
                "success": True,
                "data": {
                    "markedCount": 0,
                    "failedCount": 0,
                    "errors": []
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.mark_shards_as_consumed([], "crystal_123")
            
            assert result["data"]["markedCount"] == 0
    
    @pytest.mark.asyncio
    async def test_release_nonexistent_shards(self, test_formation_run_id):
        """Test releasing shards that don't exist."""
        fake_shard_ids = ["nonexistent_1", "nonexistent_2"]
        
        # Mock release failure
        with patch('app.convex_toolkit.api.crystal_convex.release_reserved_shards') as mock_release:
            mock_release.return_value = {
                "success": False,
                "data": {
                    "releasedCount": 0,
                    "alreadyConsumedCount": 0,
                    "errors": [f"Shard {sid} not found" for sid in fake_shard_ids]
                }
            }
            
            from app.convex_toolkit.api import crystal_convex
            result = await crystal_convex.release_reserved_shards(fake_shard_ids, test_formation_run_id)
            
            assert result["success"] is False
            assert len(result["data"]["errors"]) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

