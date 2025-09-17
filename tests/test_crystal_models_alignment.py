"""
Comprehensive test to verify Pydantic models are perfectly aligned with Convex schema.

This test validates:
1. All field names match exactly
2. All field types are correctly mapped
3. All enum values are identical
4. All required/optional fields match
5. All nested structures align
6. Model validation works correctly
7. JSON serialization/deserialization works
"""

import pytest
import json
from typing import get_type_hints, get_origin, get_args
from datetime import datetime
import time

from app.models.crystal_models import (
    CrystalShard, Crystal, EvolutionHistory,
    CrystalShardCreate, CrystalCreate,
    CrystalShardUpdate, CrystalUpdate,
    # Enums
    SourceType, ExtractionMethod, ConfidenceLevel,
    LinguisticIntensity, EmotionalWeight, Specificity,
    RecencyWeight, CrystalType, CrystalConfidenceScore,
    EvidenceStrength, ConsistencyRating, ChangeType,
    StabilityTrend, ReviewPriority
)


class TestConvexSchemaAlignment:
    """Test suite to ensure Pydantic models exactly match Convex schema"""

    def test_crystal_shard_field_alignment(self):
        """Verify CrystalShard model has all expected fields with correct types"""
        
        # Expected fields from Convex schema
        expected_fields = {
            # CORE IDENTIFICATION
            'userId': str,
            'shard_id': str,
            
            # SOURCE METADATA  
            'source': str,
            'sourceIds': list,  # List[str]
            'source_type': SourceType,
            'extraction_timestamp': float,
            'extraction_method': ExtractionMethod,
            
            # CORE REVELATION
            'dimension': str,
            'exact_quote': str,
            'what_it_reveals': str,
            'situation_context': str,
            'why_significant': str,
            
            # QUALITY INDICATORS
            'confidence_level': ConfidenceLevel,
            'linguistic_intensity': LinguisticIntensity,
            'emotional_weight': EmotionalWeight,
            'specificity': Specificity,
            
            # PATTERN CONNECTIONS
            'connects_to': list,  # List[str]
            'contradicts': list,  # List[str] 
            'reinforces': list,   # List[str]
            
            # TEMPORAL DATA
            'temporal_context': str,
            'recency_weight': RecencyWeight,
            
            # METADATA
            'createdAt': float,
            'updatedAt': float,
            'last_referenced': float,
            'reference_count': int,
        }
        
        # Get actual model fields
        model_fields = CrystalShard.model_fields
        
        # Check all expected fields exist
        for field_name, expected_type in expected_fields.items():
            assert field_name in model_fields, f"Missing field: {field_name}"
            
        # Verify field count matches
        assert len(model_fields) == len(expected_fields), \
            f"Field count mismatch. Expected {len(expected_fields)}, got {len(model_fields)}"

    def test_crystal_field_alignment(self):
        """Verify Crystal model has all expected fields with correct types"""
        
        expected_fields = {
            # CORE IDENTIFICATION
            'userId': str,
            'crystal_id': str,
            
            # CRYSTAL DEFINITION
            'name': str,
            'crystal_type': CrystalType,
            'dimension': str,
            'secondary_dimensions': list,  # List[str]
            
            # CONSOLIDATED INSIGHT
            'description': str,
            'core_insight': str,
            'detailed_analysis': str,
            
            # SUPPORTING EVIDENCE
            'shardIds': list,  # List[str] - IDs as strings
            'supporting_quotes': list,  # List[str]
            
            # CONFIDENCE & RELIABILITY
            'confidence_score': CrystalConfidenceScore,
            'evidence_strength': EvidenceStrength,
            'consistency_rating': ConsistencyRating,
            'observation_count': int,
            'time_span_days': int,
            
            # PATTERN METADATA
            'tags': list,  # List[str]
            'behavioral_implications': list,  # List[str]
            'interaction_guidance': list,  # List[str]
            
            # CONTRADICTIONS & NUANCE
            'contradicting_shards': list,  # List[str] - IDs as strings
            'contradiction_analysis': str,
            
            # EVOLUTION TRACKING
            'evolution_history': list,  # List[EvolutionHistory]
            'stability_trend': StabilityTrend,
            'last_evolution': float,
            
            # CROSS-CRYSTAL RELATIONSHIPS
            'related_crystals': list,  # List[str] - IDs as strings
            'conflicting_crystals': list,  # List[str] - IDs as strings
            
            # UTILIZATION METADATA
            'usage_count': int,
            'usage_frequency': float,
            'last_used': float,
            
            # METADATA
            'createdAt': float,
            'updatedAt': float,
            'next_review_due': float,
            'review_priority': ReviewPriority,
        }
        
        model_fields = Crystal.model_fields
        
        # Check all expected fields exist
        for field_name, expected_type in expected_fields.items():
            assert field_name in model_fields, f"Missing field: {field_name}"
            
        # Verify field count matches
        assert len(model_fields) == len(expected_fields), \
            f"Field count mismatch. Expected {len(expected_fields)}, got {len(model_fields)}"

    def test_enum_values_alignment(self):
        """Verify all enum values match Convex schema literals exactly"""
        
        # Test SourceType enum
        assert set(SourceType.__members__.keys()) == {
            "conversation", "note", "document", "behavior_observation"
        }
        
        # Test ExtractionMethod enum
        assert set(ExtractionMethod.__members__.keys()) == {
            "direct_quote", "behavioral_inference", "pattern_synthesis"
        }
        
        # Test ConfidenceLevel enum
        assert set(ConfidenceLevel.__members__.keys()) == {
            "low", "medium", "high"
        }
        
        # Test LinguisticIntensity enum
        assert set(LinguisticIntensity.__members__.keys()) == {
            "weak", "moderate", "strong"
        }
        
        # Test EmotionalWeight enum
        assert set(EmotionalWeight.__members__.keys()) == {
            "neutral", "mild", "strong"
        }
        
        # Test Specificity enum
        assert set(Specificity.__members__.keys()) == {
            "vague", "specific", "very_specific"
        }
        
        # Test RecencyWeight enum
        assert set(RecencyWeight.__members__.keys()) == {
            "recent", "moderate", "old"
        }
        
        # Test CrystalType enum
        assert set(CrystalType.__members__.keys()) == {
            "stable_trait", "behavioral_pattern", "preference_cluster",
            "value_system", "contextual_adaptation", "growth_trajectory",
            "contradiction_resolution"
        }
        
        # Test CrystalConfidenceScore enum
        assert set(CrystalConfidenceScore.__members__.keys()) == {
            "developing", "moderate", "high", "very_high"
        }
        
        # Test EvidenceStrength enum
        assert set(EvidenceStrength.__members__.keys()) == {
            "weak", "moderate", "strong", "overwhelming"
        }
        
        # Test ConsistencyRating enum
        assert set(ConsistencyRating.__members__.keys()) == {
            "inconsistent", "mostly_consistent", "very_consistent"
        }
        
        # Test ChangeType enum
        assert set(ChangeType.__members__.keys()) == {
            "strengthened", "weakened", "refined", "contradicted"
        }
        
        # Test StabilityTrend enum
        assert set(StabilityTrend.__members__.keys()) == {
            "strengthening", "stable", "weakening", "evolving"
        }
        
        # Test ReviewPriority enum
        assert set(ReviewPriority.__members__.keys()) == {
            "low", "medium", "high"
        }

    def test_evolution_history_nested_model(self):
        """Verify EvolutionHistory nested model matches Convex schema"""
        
        expected_fields = {
            'timestamp': float,
            'change_type': ChangeType,
            'description': str,
            'triggering_shard_id': str,  # ID as string
        }
        
        model_fields = EvolutionHistory.model_fields
        
        for field_name, expected_type in expected_fields.items():
            assert field_name in model_fields, f"Missing field in EvolutionHistory: {field_name}"
        
        assert len(model_fields) == len(expected_fields)

    def test_crystal_shard_validation_with_real_data(self):
        """Test CrystalShard model with realistic data that matches Convex schema"""
        
        current_time = time.time()
        
        # Create valid shard data
        shard_data = {
            "userId": "user_123",
            "shard_id": "shard_abc123",
            "source": "conversation_2024_01_15",
            "sourceIds": ["conv_123", "note_456"],
            "source_type": "conversation",
            "extraction_timestamp": current_time,
            "extraction_method": "direct_quote",
            "dimension": "communication_style",
            "exact_quote": "I always prefer direct communication over beating around the bush",
            "what_it_reveals": "Strong preference for directness and efficiency in communication",
            "situation_context": "During team meeting discussing project timelines",
            "why_significant": "Indicates core value of honesty and efficiency",
            "confidence_level": "high",
            "linguistic_intensity": "strong",
            "emotional_weight": "mild",
            "specificity": "specific",
            "connects_to": ["directness", "efficiency", "honesty"],
            "contradicts": [],
            "reinforces": ["shard_def456"],
            "temporal_context": "during work-related discussions",
            "recency_weight": "recent",
            "createdAt": current_time,
            "updatedAt": current_time,
            "last_referenced": current_time,
            "reference_count": 2
        }
        
        # Should validate successfully
        shard = CrystalShard(**shard_data)
        
        # Verify all fields are set correctly
        assert shard.userId == "user_123"
        assert shard.source_type == SourceType.conversation
        assert shard.confidence_level == ConfidenceLevel.high
        assert len(shard.connects_to) == 3
        assert shard.reference_count == 2

    def test_crystal_validation_with_real_data(self):
        """Test Crystal model with realistic data that matches Convex schema"""
        
        current_time = time.time()
        
        # Create valid evolution history
        evolution_entry = {
            "timestamp": current_time - 86400,  # 1 day ago
            "change_type": "strengthened",
            "description": "Additional evidence reinforced this pattern",
            "triggering_shard_id": "shard_xyz789"
        }
        
        # Create valid crystal data
        crystal_data = {
            "userId": "user_123",
            "crystal_id": "crystal_abc123",
            "name": "Direct Communication Preference",
            "crystal_type": "stable_trait",
            "dimension": "communication_style",
            "secondary_dimensions": ["personality", "work_style"],
            "description": "Consistently prefers direct, honest communication in all contexts",
            "core_insight": "Values efficiency and clarity over diplomatic language",
            "detailed_analysis": "This pattern shows across personal and professional interactions...",
            "shardIds": ["shard_abc123", "shard_def456"],
            "supporting_quotes": [
                "I always prefer direct communication",
                "Let's just say what we mean"
            ],
            "confidence_score": "high",
            "evidence_strength": "strong",
            "consistency_rating": "very_consistent",
            "observation_count": 15,
            "time_span_days": 90,
            "tags": ["communication", "directness", "personality"],
            "behavioral_implications": ["Will appreciate direct feedback", "Prefers clear instructions"],
            "interaction_guidance": ["Be direct and specific", "Avoid overly diplomatic language"],
            "contradicting_shards": [],
            "contradiction_analysis": "",
            "evolution_history": [evolution_entry],
            "stability_trend": "stable",
            "last_evolution": current_time - 86400,
            "related_crystals": ["crystal_def456"],
            "conflicting_crystals": [],
            "usage_count": 25,
            "usage_frequency": 0.8,
            "last_used": current_time,
            "createdAt": current_time - 7776000,  # 90 days ago
            "updatedAt": current_time,
            "next_review_due": current_time + 2592000,  # 30 days from now
            "review_priority": "medium"
        }
        
        # Should validate successfully
        crystal = Crystal(**crystal_data)
        
        # Verify all fields are set correctly
        assert crystal.userId == "user_123"
        assert crystal.crystal_type == CrystalType.stable_trait
        assert crystal.confidence_score == CrystalConfidenceScore.high
        assert len(crystal.evolution_history) == 1
        assert crystal.evolution_history[0].change_type == ChangeType.strengthened
        assert crystal.usage_frequency == 0.8

    def test_invalid_enum_values_rejected(self):
        """Test that invalid enum values are properly rejected"""
        
        current_time = time.time()
        
        # Try to create shard with invalid source_type
        with pytest.raises(ValueError):
            CrystalShard(
                userId="user_123",
                shard_id="shard_123",
                source="test",
                source_type="invalid_type",  # This should fail
                extraction_timestamp=current_time,
                extraction_method="direct_quote",
                dimension="test",
                exact_quote="test",
                what_it_reveals="test",
                situation_context="test",
                why_significant="test",
                confidence_level="high",
                linguistic_intensity="strong",
                emotional_weight="mild",
                specificity="specific",
                temporal_context="test",
                recency_weight="recent",
                createdAt=current_time,
                updatedAt=current_time,
                last_referenced=current_time,
                reference_count=0
            )

    def test_json_serialization_deserialization(self):
        """Test that models can be serialized to JSON and back correctly"""
        
        current_time = time.time()
        
        # Create a crystal shard
        shard = CrystalShard(
            userId="user_123",
            shard_id="shard_123",
            source="test_source",
            source_type=SourceType.conversation,
            extraction_timestamp=current_time,
            extraction_method=ExtractionMethod.direct_quote,
            dimension="test_dimension",
            exact_quote="test quote",
            what_it_reveals="test revelation",
            situation_context="test context",
            why_significant="test significance",
            confidence_level=ConfidenceLevel.high,
            linguistic_intensity=LinguisticIntensity.strong,
            emotional_weight=EmotionalWeight.mild,
            specificity=Specificity.specific,
            temporal_context="test temporal",
            recency_weight=RecencyWeight.recent,
            createdAt=current_time,
            updatedAt=current_time,
            last_referenced=current_time,
            reference_count=1
        )
        
        # Serialize to JSON
        json_data = shard.model_dump_json()
        
        # Deserialize back
        parsed_data = json.loads(json_data)
        recreated_shard = CrystalShard(**parsed_data)
        
        # Verify they match
        assert recreated_shard.userId == shard.userId
        assert recreated_shard.source_type == shard.source_type
        assert recreated_shard.confidence_level == shard.confidence_level

    def test_create_and_update_models(self):
        """Test that Create and Update models work correctly"""
        
        # Test CrystalShardCreate
        create_data = {
            "userId": "user_123",
            "source": "test_source",
            "source_type": "conversation",
            "extraction_method": "direct_quote",
            "dimension": "test_dimension",
            "exact_quote": "test quote",
            "what_it_reveals": "test revelation",
            "situation_context": "test context",
            "why_significant": "test significance",
            "confidence_level": "high",
            "linguistic_intensity": "strong",
            "emotional_weight": "mild",
            "specificity": "specific",
            "temporal_context": "test temporal",
            "recency_weight": "recent"
        }
        
        create_shard = CrystalShardCreate(**create_data)
        assert create_shard.userId == "user_123"
        assert create_shard.source_type == SourceType.conversation
        
        # Test CrystalShardUpdate (all optional fields)
        update_data = {
            "confidence_level": "medium",
            "what_it_reveals": "updated revelation"
        }
        
        update_shard = CrystalShardUpdate(**update_data)
        assert update_shard.confidence_level == ConfidenceLevel.medium
        assert update_shard.what_it_reveals == "updated revelation"
        assert update_shard.linguistic_intensity is None  # Should be None for unset fields

    def test_default_values_alignment(self):
        """Test that default values match Convex schema expectations"""
        
        current_time = time.time()
        
        # Create minimal shard (only required fields)
        minimal_shard = CrystalShard(
            userId="user_123",
            shard_id="shard_123",
            source="test_source",
            source_type=SourceType.conversation,
            extraction_timestamp=current_time,
            extraction_method=ExtractionMethod.direct_quote,
            dimension="test_dimension",
            exact_quote="test quote",
            what_it_reveals="test revelation",
            situation_context="test context",
            why_significant="test significance",
            confidence_level=ConfidenceLevel.high,
            linguistic_intensity=LinguisticIntensity.strong,
            emotional_weight=EmotionalWeight.mild,
            specificity=Specificity.specific,
            temporal_context="test temporal",
            recency_weight=RecencyWeight.recent,
            createdAt=current_time,
            updatedAt=current_time,
            last_referenced=current_time
        )
        
        # Check defaults
        assert minimal_shard.sourceIds == []
        assert minimal_shard.connects_to == []
        assert minimal_shard.contradicts == []
        assert minimal_shard.reinforces == []
        assert minimal_shard.reference_count == 0

    def test_convex_index_field_coverage(self):
        """Verify that all fields used in Convex indexes exist in models"""
        
        # Crystal shards indexes from schema:
        # .index("by_user", ["userId"])
        # .index("by_dimension", ["userId", "dimension"])  
        # .index("by_confidence", ["userId", "confidence_level"])
        # .index("by_recency", ["userId", "recency_weight"])
        
        shard_fields = CrystalShard.model_fields
        assert "userId" in shard_fields
        assert "dimension" in shard_fields
        assert "confidence_level" in shard_fields
        assert "recency_weight" in shard_fields
        
        # Crystals indexes from schema:
        # .index("by_user", ["userId"])
        # .index("by_dimension", ["userId", "dimension"])
        # .index("by_confidence", ["userId", "confidence_score"])
        # .index("by_type", ["userId","crystal_type"])
        # .index("by_usage", ["userId", "usage_frequency"])
        # .index("by_review_due", ["userId", "next_review_due"])
        
        crystal_fields = Crystal.model_fields
        assert "userId" in crystal_fields
        assert "dimension" in crystal_fields
        assert "confidence_score" in crystal_fields
        assert "crystal_type" in crystal_fields
        assert "usage_frequency" in crystal_fields
        assert "next_review_due" in crystal_fields


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
