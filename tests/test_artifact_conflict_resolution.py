"""
Unit tests for Artifact Conflict Resolution.

Tests conflict detection, merge strategies, user edit precedence, and edge cases.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, Any, Optional

from app.services.unified_artifact_service import UnifiedArtifactService
from app.convex_toolkit.models.base import ConvexResponse


class TestMergeStrategies:
    """Test merge strategy implementations."""
    
    @pytest.mark.asyncio
    async def test_merge_strategy_overwrite(self):
        """Test overwrite strategy replaces existing data."""
        service = UnifiedArtifactService()
        
        existing_data = {"key1": "value1", "key2": "value2"}
        new_data = {"key1": "new_value1", "key3": "value3"}
        
        merged = service._merge_data(existing_data, new_data, "overwrite")
        
        assert merged == new_data
        assert merged["key1"] == "new_value1"
        assert merged["key2"] is None or "key2" not in merged
        assert merged["key3"] == "value3"
    
    @pytest.mark.asyncio
    async def test_merge_strategy_merge_dicts(self):
        """Test merge strategy deep merges dictionaries."""
        service = UnifiedArtifactService()
        
        existing_data = {
            "key1": "value1",
            "key2": {"nested1": "nested_value1", "nested2": "nested_value2"},
            "key3": "value3"
        }
        new_data = {
            "key1": "new_value1",
            "key2": {"nested1": "new_nested_value1", "nested3": "nested_value3"},
            "key4": "value4"
        }
        
        merged = service._merge_data(existing_data, new_data, "merge")
        
        assert merged["key1"] == "new_value1"  # Overwritten
        assert merged["key2"]["nested1"] == "new_nested_value1"  # Overwritten
        assert merged["key2"]["nested2"] == "nested_value2"  # Preserved
        assert merged["key2"]["nested3"] == "nested_value3"  # Added
        assert merged["key3"] == "value3"  # Preserved
        assert merged["key4"] == "value4"  # Added
    
    @pytest.mark.asyncio
    async def test_merge_strategy_merge_lists(self):
        """Test merge strategy combines lists."""
        service = UnifiedArtifactService()
        
        existing_data = [1, 2, 3]
        new_data = [3, 4, 5]
        
        merged = service._merge_data(existing_data, new_data, "merge")
        
        assert 1 in merged
        assert 2 in merged
        assert 3 in merged  # Should appear once (unique items)
        assert 4 in merged
        assert 5 in merged
        assert len(merged) == 5
    
    @pytest.mark.asyncio
    async def test_merge_strategy_user_precedence_data(self):
        """Test user_precedence strategy for data merging."""
        service = UnifiedArtifactService()
        
        existing_data = {"key1": "value1"}
        new_data = {"key1": "new_value1"}
        
        # user_precedence at data level is same as overwrite
        merged = service._merge_data(existing_data, new_data, "user_precedence")
        
        assert merged == new_data
    
    @pytest.mark.asyncio
    async def test_merge_strategy_none_data(self):
        """Test merge strategy handles None data."""
        service = UnifiedArtifactService()
        
        existing_data = {"key1": "value1"}
        new_data = None
        
        merged = service._merge_data(existing_data, new_data, "overwrite")
        assert merged is None
        
        merged = service._merge_data(None, new_data, "overwrite")
        assert merged is None
    
    @pytest.mark.asyncio
    async def test_merge_strategy_empty_data(self):
        """Test merge strategy handles empty data."""
        service = UnifiedArtifactService()
        
        existing_data = {"key1": "value1"}
        new_data = {}
        
        merged = service._merge_data(existing_data, new_data, "overwrite")
        assert merged == {}
        
        merged = service._merge_data(existing_data, new_data, "merge")
        assert merged == existing_data  # Empty dict doesn't overwrite
    
    @pytest.mark.asyncio
    async def test_merge_strategy_nested_structures(self):
        """Test merge strategy handles deeply nested structures."""
        service = UnifiedArtifactService()
        
        existing_data = {
            "level1": {
                "level2": {
                    "level3": {
                        "key1": "value1",
                        "key2": "value2"
                    }
                }
            }
        }
        new_data = {
            "level1": {
                "level2": {
                    "level3": {
                        "key1": "new_value1",
                        "key3": "value3"
                    }
                }
            }
        }
        
        merged = service._merge_data(existing_data, new_data, "merge")
        
        assert merged["level1"]["level2"]["level3"]["key1"] == "new_value1"
        assert merged["level1"]["level2"]["level3"]["key2"] == "value2"
        assert merged["level1"]["level2"]["level3"]["key3"] == "value3"
    
    @pytest.mark.asyncio
    async def test_merge_strategy_different_types(self):
        """Test merge strategy handles different data types."""
        service = UnifiedArtifactService()
        
        # Dict vs List - should overwrite
        existing_data = {"key1": "value1"}
        new_data = [1, 2, 3]
        
        merged = service._merge_data(existing_data, new_data, "merge")
        assert merged == new_data  # Different types: overwrite
    
    @pytest.mark.asyncio
    async def test_merge_strategy_unknown_strategy(self):
        """Test merge strategy defaults to overwrite for unknown strategies."""
        service = UnifiedArtifactService()
        
        existing_data = {"key1": "value1"}
        new_data = {"key1": "new_value1"}
        
        merged = service._merge_data(existing_data, new_data, "unknown_strategy")
        
        assert merged == new_data  # Defaults to overwrite


class TestConflictDetection:
    """Test version conflict detection."""
    
    @pytest.fixture
    def mock_artifact_lock_service(self):
        """Mock artifact lock service."""
        lock_service = MagicMock()
        
        @asyncio.asynccontextmanager
        async def mock_locked_by_artifact_id(artifact_id, retry=True):
            yield
        
        lock_service.locked_by_artifact_id = mock_locked_by_artifact_id
        return lock_service
    
    @pytest.fixture
    def mock_get_artifact_by_id(self):
        """Mock get_artifact_by_id function."""
        async def mock_get(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {"items": []},
                "metadata": {
                    "version": 1,
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        return mock_get
    
    @pytest.fixture
    def mock_update_artifact(self):
        """Mock update_artifact function."""
        async def mock_update(
            artifact_id: str,
            data: Optional[Any] = None,
            tags: Optional[list] = None,
            updated_by: str = "",
            edit_source: Optional[str] = "widget",
            expected_version: Optional[int] = None
        ) -> ConvexResponse[bool]:
            return ConvexResponse.success_response(True)
        return mock_update
    
    @pytest.mark.asyncio
    async def test_version_conflict_detection(self, mock_artifact_lock_service, mock_get_artifact_by_id, mock_update_artifact):
        """Test that version conflicts are detected correctly."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock artifact with version 2 (different from expected version 1)
        async def mock_get_conflict(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {"items": []},
                "metadata": {
                    "version": 2,  # Different from expected
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_conflict):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update_artifact):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={"items": [1, 2, 3]},
                    updated_by="widget_2",
                    edit_source="widget",
                    expected_version=1,  # Expects version 1, but current is 2
                    merge_strategy="overwrite"
                )
        
        # Should detect conflict and apply merge strategy
        assert result["success"] is True
        assert result.get("conflict_info") is not None
        assert result["conflict_info"]["resolved"] is True
        assert result["conflict_info"]["merge_strategy"] == "overwrite"
    
    @pytest.mark.asyncio
    async def test_no_version_conflict(self, mock_artifact_lock_service, mock_get_artifact_by_id, mock_update_artifact):
        """Test that no conflict is detected when versions match."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock artifact with version 1 (matches expected)
        async def mock_get_no_conflict(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {"items": []},
                "metadata": {
                    "version": 1,  # Matches expected
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_no_conflict):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update_artifact):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={"items": [1, 2, 3]},
                    updated_by="widget_2",
                    edit_source="widget",
                    expected_version=1,  # Matches current version
                    merge_strategy="overwrite"
                )
        
        # Should succeed without conflict
        assert result["success"] is True
        assert result.get("conflict_info") is None
    
    @pytest.mark.asyncio
    async def test_no_expected_version_no_conflict(self, mock_artifact_lock_service, mock_get_artifact_by_id, mock_update_artifact):
        """Test that no conflict is detected when expected_version is None."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_artifact_by_id):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update_artifact):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={"items": [1, 2, 3]},
                    updated_by="widget_2",
                    edit_source="widget",
                    expected_version=None,  # No version check
                    merge_strategy="overwrite"
                )
        
        # Should succeed without conflict check
        assert result["success"] is True
        assert result.get("conflict_info") is None


class TestUserEditPrecedence:
    """Test user edit precedence over widget edits."""
    
    @pytest.fixture
    def mock_artifact_lock_service(self):
        """Mock artifact lock service."""
        lock_service = MagicMock()
        
        @asyncio.asynccontextmanager
        async def mock_locked_by_artifact_id(artifact_id, retry=True):
            yield
        
        lock_service.locked_by_artifact_id = mock_locked_by_artifact_id
        return lock_service
    
    @pytest.mark.asyncio
    async def test_user_edit_precedence_over_widget(self, mock_artifact_lock_service):
        """Test that user edits take precedence over widget edits."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock artifact with widget edit (version 1)
        async def mock_get_widget_edit(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {"items": [1, 2, 3]},
                "metadata": {
                    "version": 1,
                    "editSource": "widget",  # Current edit is from widget
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        # Mock update artifact
        async def mock_update(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            return ConvexResponse.success_response(True)
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_widget_edit):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={"items": [4, 5, 6]},
                    updated_by="user_1",
                    edit_source="user",  # User edit
                    expected_version=1,
                    merge_strategy="user_precedence"
                )
        
        # User edit should succeed (takes precedence over widget)
        assert result["success"] is True
        assert result.get("conflict_info") is not None
        assert result["conflict_info"]["resolved"] is True
    
    @pytest.mark.asyncio
    async def test_widget_edit_rejected_when_user_edit_exists(self, mock_artifact_lock_service):
        """Test that widget edits are rejected when user edit exists."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock artifact with user edit (version 1)
        async def mock_get_user_edit(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {"items": [1, 2, 3]},
                "metadata": {
                    "version": 1,
                    "editSource": "user",  # Current edit is from user
                    "lastUpdatedBy": "user_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_user_edit):
            result = await service.update_artifact(
                artifact_id="test_artifact",
                data={"items": [4, 5, 6]},
                updated_by="widget_1",
                edit_source="widget",  # Widget edit
                expected_version=1,
                merge_strategy="user_precedence"
            )
        
        # Widget edit should be rejected
        assert result["success"] is False
        assert result["error"] == "USER_EDIT_PRECEDENCE"
        assert result.get("conflict_info") is not None
        assert result["conflict_info"]["message"] == "User edit takes precedence over widget edit"
    
    @pytest.mark.asyncio
    async def test_same_edit_source_merge(self, mock_artifact_lock_service):
        """Test that same edit sources merge correctly."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock artifact with widget edit
        async def mock_get_widget_edit(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {"items": [1, 2, 3]},
                "metadata": {
                    "version": 1,
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        async def mock_update(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            return ConvexResponse.success_response(True)
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_widget_edit):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={"items": [4, 5, 6]},
                    updated_by="widget_2",
                    edit_source="widget",  # Same edit source
                    expected_version=1,
                    merge_strategy="user_precedence"
                )
        
        # Should merge (same edit source)
        assert result["success"] is True
        assert result.get("conflict_info") is not None


class TestMergeStrategyApplication:
    """Test merge strategy application in conflict resolution."""
    
    @pytest.fixture
    def mock_artifact_lock_service(self):
        """Mock artifact lock service."""
        lock_service = MagicMock()
        
        @asyncio.asynccontextmanager
        async def mock_locked_by_artifact_id(artifact_id, retry=True):
            yield
        
        lock_service.locked_by_artifact_id = mock_locked_by_artifact_id
        return lock_service
    
    @pytest.mark.asyncio
    async def test_merge_strategy_applied_on_conflict(self, mock_artifact_lock_service):
        """Test that merge strategy is applied when conflict is detected."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        existing_data = {"key1": "value1", "key2": "value2"}
        new_data = {"key1": "new_value1", "key3": "value3"}
        
        # Mock artifact with version conflict
        async def mock_get_conflict(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": existing_data,
                "metadata": {
                    "version": 2,  # Different from expected
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        # Track what data was passed to update
        updated_data = None
        
        async def mock_update(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            nonlocal updated_data
            updated_data = data
            return ConvexResponse.success_response(True)
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_conflict):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data=new_data,
                    updated_by="widget_2",
                    edit_source="widget",
                    expected_version=1,
                    merge_strategy="merge"  # Use merge strategy
                )
        
        # Should apply merge strategy
        assert result["success"] is True
        assert updated_data is not None
        # Merged data should have both existing and new keys
        assert "key1" in updated_data
        assert "key2" in updated_data
        assert "key3" in updated_data
    
    @pytest.mark.asyncio
    async def test_tag_merging_on_conflict(self, mock_artifact_lock_service):
        """Test that tags are merged when merge strategy is used."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        existing_tags = ["tag1", "tag2"]
        new_tags = ["tag2", "tag3"]
        
        # Mock artifact with version conflict
        async def mock_get_conflict(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {},
                "tags": existing_tags,
                "metadata": {
                    "version": 2,
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        # Track what tags were passed to update
        updated_tags = None
        
        async def mock_update(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            nonlocal updated_tags
            updated_tags = tags
            return ConvexResponse.success_response(True)
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_conflict):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={},
                    tags=new_tags,
                    updated_by="widget_2",
                    edit_source="widget",
                    expected_version=1,
                    merge_strategy="merge"  # Use merge strategy
                )
        
        # Should merge tags
        assert result["success"] is True
        assert updated_tags is not None
        assert "tag1" in updated_tags
        assert "tag2" in updated_tags
        assert "tag3" in updated_tags
        assert len(updated_tags) == 3  # Unique tags


class TestErrorHandling:
    """Test error handling in conflict resolution."""
    
    @pytest.fixture
    def mock_artifact_lock_service(self):
        """Mock artifact lock service."""
        lock_service = MagicMock()
        
        @asyncio.asynccontextmanager
        async def mock_locked_by_artifact_id(artifact_id, retry=True):
            yield
        
        lock_service.locked_by_artifact_id = mock_locked_by_artifact_id
        return lock_service
    
    @pytest.mark.asyncio
    async def test_artifact_not_found_error(self, mock_artifact_lock_service):
        """Test error handling when artifact is not found."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock get_artifact_by_id returning error
        async def mock_get_not_found(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.error_response("Artifact not found")
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_not_found):
            result = await service.update_artifact(
                artifact_id="nonexistent_artifact",
                data={"items": [1, 2, 3]},
                updated_by="widget_1",
                edit_source="widget",
                expected_version=1,
                merge_strategy="overwrite"
            )
        
        # Should return error
        assert result["success"] is False
        assert result["error"] == "ARTIFACT_NOT_FOUND"
    
    @pytest.mark.asyncio
    async def test_network_error_handling(self, mock_artifact_lock_service):
        """Test error handling when network error occurs."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock get_artifact_by_id raising exception
        async def mock_get_error(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            raise Exception("Network error")
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_error):
            result = await service.update_artifact(
                artifact_id="test_artifact",
                data={"items": [1, 2, 3]},
                updated_by="widget_1",
                edit_source="widget",
                expected_version=1,
                merge_strategy="overwrite"
            )
        
        # Should return error
        assert result["success"] is False
        assert result["error"] is not None
    
    @pytest.mark.asyncio
    async def test_update_failure_after_conflict_resolution(self, mock_artifact_lock_service):
        """Test error handling when update fails after conflict resolution."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        # Mock artifact with version conflict
        async def mock_get_conflict(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {},
                "metadata": {
                    "version": 2,
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        # Mock update_artifact returning error
        async def mock_update_error(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            return ConvexResponse.error_response("Update failed")
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get_conflict):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update_error):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={"items": [1, 2, 3]},
                    updated_by="widget_2",
                    edit_source="widget",
                    expected_version=1,
                    merge_strategy="overwrite"
                )
        
        # Should return error
        assert result["success"] is False
        assert result["error"] == "Update failed"
        assert result.get("conflict_info") is not None
        assert result["conflict_info"]["resolved"] is False


class TestEdgeCases:
    """Test edge cases in conflict resolution."""
    
    @pytest.fixture
    def mock_artifact_lock_service(self):
        """Mock artifact lock service."""
        lock_service = MagicMock()
        
        @asyncio.asynccontextmanager
        async def mock_locked_by_artifact_id(artifact_id, retry=True):
            yield
        
        lock_service.locked_by_artifact_id = mock_locked_by_artifact_id
        return lock_service
    
    @pytest.mark.asyncio
    async def test_none_data_handling(self, mock_artifact_lock_service):
        """Test handling of None data."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        async def mock_get(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": None,
                "metadata": {
                    "version": 1,
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        async def mock_update(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            return ConvexResponse.success_response(True)
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data=None,
                    updated_by="widget_1",
                    edit_source="widget",
                    expected_version=1,
                    merge_strategy="overwrite"
                )
        
        # Should handle None data gracefully
        assert result["success"] is True
    
    @pytest.mark.asyncio
    async def test_empty_data_handling(self, mock_artifact_lock_service):
        """Test handling of empty data."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        async def mock_get(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {},
                "metadata": {
                    "version": 1,
                    "editSource": "widget",
                    "lastUpdatedBy": "widget_1",
                    "lastUpdatedAt": 1000
                }
            })
        
        async def mock_update(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            return ConvexResponse.success_response(True)
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={},
                    updated_by="widget_1",
                    edit_source="widget",
                    expected_version=1,
                    merge_strategy="merge"
                )
        
        # Should handle empty data gracefully
        assert result["success"] is True
    
    @pytest.mark.asyncio
    async def test_missing_metadata_handling(self, mock_artifact_lock_service):
        """Test handling of missing metadata."""
        service = UnifiedArtifactService()
        service._lock_service = mock_artifact_lock_service
        
        async def mock_get(artifact_id: str) -> ConvexResponse[Dict[str, Any]]:
            return ConvexResponse.success_response({
                "_id": artifact_id,
                "type": "structured_list",
                "data": {},
                # Missing metadata
            })
        
        async def mock_update(artifact_id, data, tags, updated_by, edit_source, expected_version) -> ConvexResponse[bool]:
            return ConvexResponse.success_response(True)
        
        with patch('app.services.unified_artifact_service.get_artifact_by_id', side_effect=mock_get):
            with patch('app.services.unified_artifact_service.update_artifact', side_effect=mock_update):
                result = await service.update_artifact(
                    artifact_id="test_artifact",
                    data={"items": [1, 2, 3]},
                    updated_by="widget_1",
                    edit_source="widget",
                    expected_version=1,
                    merge_strategy="overwrite"
                )
        
        # Should handle missing metadata gracefully (defaults to version 1, editSource "widget")
        assert result["success"] is True


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
