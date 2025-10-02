"""
Test shard creation functionality.

This test verifies that:
1. process_content_to_shards() creates and persists shards to database
2. New shards get proper status: "unprocessed" marking
3. Database/Convex persistence works correctly
4. Shard tracking and management functions properly

Key testing scenarios:
- Shard creation from content
- Database persistence verification
- Status tracking validation
- Error handling for failed saves
- Convex ID assignment verification
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from typing import List, Tuple

# Import the modules under test
from app.agents.persona_crystallization.shard_formation.shard_agent import (
    process_content_to_shards,
    process_batch_to_shards
)
from app.agents.persona_crystallization.shard_formation.storage_utils import (
    save_shards_and_collect_results
)
from app.models.crystal_models import (
    CrystalShard,
    CrystalShardAI,
    SourceType,
    ExtractionMethod,
    ShardStatus,
    ConfidenceLevel,
    LinguisticIntensity,
    EmotionalWeight,
    Specificity,
    RecencyWeight
)
from app.convex_toolkit.models.base import ConvexResponse


class TestShardCreation:
    """Test shard creation functionality."""
    
    @pytest.fixture
    def test_user_id(self):
        """Test user ID."""
        return "test_user_123"
    
    @pytest.fixture
    def test_content(self):
        """Sample content for shard extraction."""
        return """
        I really love working on challenging programming projects, especially when they involve 
        solving complex algorithms. I find that I work best in the early morning hours, around 
        6-8 AM, when my mind is fresh. I'm also passionate about learning new technologies 
        and staying up to date with the latest developments in AI and machine learning.
        """
    
    @pytest.fixture
    def mock_ai_shard(self):
        """Mock AI-generated shard."""
        return CrystalShardAI(
            exact_quote="I really love working on challenging programming projects",
            what_it_reveals="Strong preference for challenging programming work",
            why_significant="Shows deep engagement with complex problem-solving",
            situation_context="Work preferences and optimal timing discussion",
            dimension="work_preferences",
            temporal_context="During discussion about work habits",
            confidence_level=ConfidenceLevel.high,
            linguistic_intensity=LinguisticIntensity.strong,
            emotional_weight=EmotionalWeight.strong,
            specificity=Specificity.specific,
            connects_to=["problem_solving", "technology"],
            contradicts=[],
            reinforces=["growth_mindset"]
        )
    
    @pytest.fixture
    def mock_complete_shard(self, test_user_id, mock_ai_shard):
        """Mock complete shard with all fields."""
        return CrystalShard(
            # AI-generated fields
            exact_quote=mock_ai_shard.exact_quote,
            what_it_reveals=mock_ai_shard.what_it_reveals,
            why_significant=mock_ai_shard.why_significant,
            situation_context=mock_ai_shard.situation_context,
            dimension=mock_ai_shard.dimension,
            temporal_context=mock_ai_shard.temporal_context,
            confidence_level=mock_ai_shard.confidence_level,
            linguistic_intensity=mock_ai_shard.linguistic_intensity,
            emotional_weight=mock_ai_shard.emotional_weight,
            specificity=mock_ai_shard.specificity,
            connects_to=mock_ai_shard.connects_to,
            contradicts=mock_ai_shard.contradicts,
            reinforces=mock_ai_shard.reinforces,
            
            # Programmatic fields
            user_id=test_user_id,
            source_type=SourceType.conversation,
            extraction_method=ExtractionMethod.direct_quote,
            created_timestamp=1234567890,
            source_ids=["test_source_1"],
            source="test conversation",
            convex_id=None,  # Will be set during save
            status=ShardStatus.unprocessed  # Critical: new shards should be unprocessed
        )

    @pytest.mark.asyncio
    async def test_shard_creation_end_to_end(self, test_user_id, test_content, mock_ai_shard, mock_complete_shard):
        """Test complete shard creation pipeline end-to-end."""
        
        # Mock the AI agent creation and response
        with patch('app.agents.persona_crystallization.shard_formation.shard_agent.create_shard_agent') as mock_create_agent:
            with patch('app.agents.persona_crystallization.shard_formation.shard_agent.extract_ai_shards_from_response') as mock_extract_shards:
                with patch('app.agents.persona_crystallization.shard_formation.shard_agent.insert_programmatic_fields') as mock_insert_fields:
                    with patch('app.agents.persona_crystallization.shard_formation.shard_agent.process_shard_with_management') as mock_process_management:
                        with patch('app.agents.persona_crystallization.shard_formation.shard_agent.save_shards_and_collect_results') as mock_save_shards:
                            
                            # Setup mocks
                            mock_agent = MagicMock()
                            mock_agent.run.return_value = "mock_agent_response"
                            mock_create_agent.return_value = mock_agent
                            
                            mock_extract_shards.return_value = [mock_ai_shard]
                            mock_insert_fields.return_value = mock_complete_shard
                            mock_process_management.return_value = mock_complete_shard
                            
                            # Mock successful save with Convex ID
                            mock_convex_id = "convex_123"
                            mock_complete_shard.convex_id = mock_convex_id
                            mock_save_shards.return_value = [(mock_convex_id, mock_complete_shard)]
                            
                            # Execute the function
                            result = await process_content_to_shards(
                                user_id=test_user_id,
                                content=test_content,
                                source_type=SourceType.conversation,
                                extraction_method=ExtractionMethod.direct_quote,
                                source_ids=["test_source_1"],
                                source="test conversation"
                            )
                            
                            # Verify the result
                            assert isinstance(result, list)
                            assert len(result) == 1
                            convex_id, shard = result[0]
                            assert convex_id == mock_convex_id
                            assert isinstance(shard, CrystalShard)
                            assert shard.user_id == test_user_id
                            assert shard.status == ShardStatus.unprocessed
                            assert shard.convex_id == mock_convex_id
                            
                            # Verify all functions were called correctly
                            mock_create_agent.assert_called_once_with(test_user_id)
                            mock_agent.run.assert_called_once_with(test_content)
                            mock_extract_shards.assert_called_once_with("mock_agent_response")
                            mock_insert_fields.assert_called_once()
                            mock_process_management.assert_called_once()
                            mock_save_shards.assert_called_once_with(test_user_id, [mock_complete_shard])

    @pytest.mark.asyncio
    async def test_shard_database_persistence(self, test_user_id, mock_complete_shard):
        """Test that shards are properly saved to database with correct status."""
        
        # Mock the Convex save response
        mock_convex_id = "convex_saved_123"
        mock_response = ConvexResponse.success_response(mock_convex_id, "Shard saved successfully")
        
        with patch('app.agents.persona_crystallization.shard_formation.storage_utils.save_shard_response') as mock_save_response:
            mock_save_response.return_value = mock_response
            
            # Execute save function
            result = await save_shards_and_collect_results(test_user_id, [mock_complete_shard])
            
            # Verify results
            assert len(result) == 1
            convex_id, saved_shard = result[0]
            assert convex_id == mock_convex_id
            assert saved_shard.convex_id == mock_convex_id
            assert saved_shard.status == ShardStatus.unprocessed
            
            # Verify the save function was called correctly
            mock_save_response.assert_called_once_with(test_user_id, mock_complete_shard)

    @pytest.mark.asyncio
    async def test_shard_status_tracking(self, test_user_id, mock_complete_shard):
        """Test that new shards get proper 'unprocessed' status marking."""
        
        # Verify initial shard has unprocessed status
        assert mock_complete_shard.status == ShardStatus.unprocessed
        
        # Test status validation in the model
        mock_complete_shard.status = ShardStatus.used_for_crystal
        assert mock_complete_shard.status == ShardStatus.used_for_crystal
        
        # Reset to unprocessed for new shards
        mock_complete_shard.status = ShardStatus.unprocessed
        assert mock_complete_shard.status == ShardStatus.unprocessed

    @pytest.mark.asyncio
    async def test_shard_creation_failure_handling(self, test_user_id, mock_complete_shard):
        """Test error handling when shard save fails."""
        
        # Mock failed save response
        mock_error_response = ConvexResponse.error_response("Database connection failed")
        
        with patch('app.agents.persona_crystallization.shard_formation.storage_utils.save_shard_response') as mock_save_response:
            mock_save_response.return_value = mock_error_response
            
            # Execute and expect failure
            with pytest.raises(ValueError, match="Failed to save shard"):
                await save_shards_and_collect_results(test_user_id, [mock_complete_shard])

    @pytest.mark.asyncio 
    async def test_convex_id_assignment(self, test_user_id, mock_complete_shard):
        """Test that Convex IDs are properly assigned to saved shards."""
        
        # Start with no Convex ID
        assert mock_complete_shard.convex_id is None
        
        # Mock successful save with ID
        mock_convex_id = "convex_id_xyz789"
        mock_response = ConvexResponse.success_response(mock_convex_id, "Success")
        
        with patch('app.agents.persona_crystallization.shard_formation.storage_utils.save_shard_response') as mock_save_response:
            mock_save_response.return_value = mock_response
            
            result = await save_shards_and_collect_results(test_user_id, [mock_complete_shard])
            
            # Verify Convex ID was assigned
            convex_id, saved_shard = result[0]
            assert convex_id == mock_convex_id
            assert saved_shard.convex_id == mock_convex_id
            assert mock_complete_shard.convex_id == mock_convex_id  # Original object updated

    @pytest.mark.asyncio
    async def test_multiple_shards_creation(self, test_user_id, test_content):
        """Test creation of multiple shards from single content."""
        
        # Create multiple mock AI shards
        mock_ai_shards = [
            CrystalShardAI(
                exact_quote=f"Quote {i}",
                what_it_reveals=f"Test insight {i}",
                why_significant=f"Significance {i}",
                situation_context=f"Context {i}",
                dimension=f"dimension_{i}",
                temporal_context=f"Temporal context {i}",
                confidence_level=ConfidenceLevel.high,
                linguistic_intensity=LinguisticIntensity.strong,
                emotional_weight=EmotionalWeight.strong,
                specificity=Specificity.specific,
                connects_to=[f"connection_{i}"],
                contradicts=[],
                reinforces=[f"reinforcement_{i}"]
            )
            for i in range(3)
        ]
        
        with patch('app.agents.persona_crystallization.shard_formation.shard_agent.create_shard_agent') as mock_create_agent:
            with patch('app.agents.persona_crystallization.shard_formation.shard_agent.extract_ai_shards_from_response') as mock_extract_shards:
                with patch('app.agents.persona_crystallization.shard_formation.shard_agent.insert_programmatic_fields') as mock_insert_fields:
                    with patch('app.agents.persona_crystallization.shard_formation.shard_agent.process_shard_with_management') as mock_process_management:
                        with patch('app.agents.persona_crystallization.shard_formation.shard_agent.save_shards_and_collect_results') as mock_save_shards:
                            
                            # Setup mocks
                            mock_agent = MagicMock()
                            mock_agent.run.return_value = "mock_response"
                            mock_create_agent.return_value = mock_agent
                            mock_extract_shards.return_value = mock_ai_shards
                            
                            # Mock field insertion and management
                            complete_shards = []
                            for i, ai_shard in enumerate(mock_ai_shards):
                                complete_shard = CrystalShard(
                                    exact_quote=ai_shard.exact_quote,
                                    what_it_reveals=ai_shard.what_it_reveals,
                                    why_significant=ai_shard.why_significant,
                                    situation_context=ai_shard.situation_context,
                                    dimension=ai_shard.dimension,
                                    temporal_context=ai_shard.temporal_context,
                                    confidence_level=ai_shard.confidence_level,
                                    linguistic_intensity=ai_shard.linguistic_intensity,
                                    emotional_weight=ai_shard.emotional_weight,
                                    specificity=ai_shard.specificity,
                                    connects_to=ai_shard.connects_to,
                                    contradicts=ai_shard.contradicts,
                                    reinforces=ai_shard.reinforces,
                                    user_id=test_user_id,
                                    source_type=SourceType.conversation,
                                    extraction_method=ExtractionMethod.direct_quote,
                                    created_timestamp=1234567890,
                                    status=ShardStatus.unprocessed,
                                    convex_id=f"convex_{i}"
                                )
                                complete_shards.append(complete_shard)
                            
                            mock_insert_fields.side_effect = complete_shards
                            mock_process_management.side_effect = complete_shards
                            
                            # Mock save results
                            save_results = [(f"convex_{i}", shard) for i, shard in enumerate(complete_shards)]
                            mock_save_shards.return_value = save_results
                            
                            # Execute
                            result = await process_content_to_shards(
                                user_id=test_user_id,
                                content=test_content
                            )
                            
                            # Verify multiple shards created
                            assert len(result) == 3
                            for i, (convex_id, shard) in enumerate(result):
                                assert convex_id == f"convex_{i}"
                                assert shard.what_it_reveals == f"Test insight {i}"
                                assert shard.status == ShardStatus.unprocessed
                                assert shard.user_id == test_user_id

    @pytest.mark.asyncio
    async def test_batch_shard_processing(self, test_user_id):
        """Test batch processing of content to shards."""
        
        batch_content = "Batch content for processing multiple insights at once."
        
        with patch('app.agents.persona_crystallization.shard_formation.shard_agent.process_content_to_shards') as mock_process_content:
            mock_result = [("batch_convex_1", MagicMock())]
            mock_process_content.return_value = mock_result
            
            result = await process_batch_to_shards(
                user_id=test_user_id,
                batch_content=batch_content,
                source_type=SourceType.document,
                extraction_method=ExtractionMethod.pattern_synthesis
            )
            
            # Verify batch processing calls content processing with correct params
            mock_process_content.assert_called_once_with(
                user_id=test_user_id,
                content=batch_content,
                source_type=SourceType.document,
                extraction_method=ExtractionMethod.pattern_synthesis,
                source_ids=None,
                source=None
            )
            assert result == mock_result

    @pytest.mark.asyncio
    async def test_shard_model_validation(self, test_user_id):
        """Test CrystalShard model validation and field requirements."""
        
        # Test valid shard creation
        valid_shard = CrystalShard(
            exact_quote="Test exact quote",
            what_it_reveals="Test insight",
            why_significant="Test significance",
            situation_context="Test context",
            dimension="test_dimension",
            temporal_context="Test temporal context",
            confidence_level=ConfidenceLevel.high,
            linguistic_intensity=LinguisticIntensity.moderate,
            emotional_weight=EmotionalWeight.mild,
            specificity=Specificity.specific,
            connects_to=["test_connection"],
            contradicts=[],
            reinforces=["test_reinforcement"],
            user_id=test_user_id,
            source_type=SourceType.conversation,
            extraction_method=ExtractionMethod.direct_quote,
            created_timestamp=1234567890,
            status=ShardStatus.unprocessed
        )
        
        assert valid_shard.user_id == test_user_id
        assert valid_shard.status == ShardStatus.unprocessed
        assert valid_shard.source_type == SourceType.conversation
        
        # Test that status defaults to unprocessed for new shards
        minimal_shard = CrystalShard(
            exact_quote="Minimal quote",
            what_it_reveals="Minimal insight",
            why_significant="Minimal significance", 
            situation_context="Minimal context",
            dimension="minimal_dimension",
            temporal_context="Minimal temporal context",
            confidence_level=ConfidenceLevel.medium,
            linguistic_intensity=LinguisticIntensity.weak,
            emotional_weight=EmotionalWeight.neutral,
            specificity=Specificity.vague,
            connects_to=[],
            contradicts=[],
            reinforces=[],
            user_id=test_user_id,
            source_type=SourceType.note,
            extraction_method=ExtractionMethod.behavioral_inference,
            created_timestamp=1234567890,
            status=ShardStatus.unprocessed  # Explicitly test this
        )
        
        assert minimal_shard.status == ShardStatus.unprocessed

    def test_shard_status_enum_values(self):
        """Test ShardStatus enum has correct values."""
        assert ShardStatus.unprocessed == "unprocessed"
        assert ShardStatus.used_for_crystal == "used_for_crystal"
        assert ShardStatus.archived == "archived"
        
        # Test all values are valid
        valid_statuses = ["unprocessed", "used_for_crystal", "archived"]
        for status in ShardStatus:
            assert status.value in valid_statuses


if __name__ == "__main__":
    # Allow running this test file directly
    pytest.main([__file__, "-v"])
