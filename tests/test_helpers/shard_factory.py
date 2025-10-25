"""
Shard factory for creating test shards with various configurations.

Provides convenient methods to create shards in different states and scenarios.
"""
import time
import uuid
from typing import List, Optional
from app.models.crystal_models import (
    SourceType, ExtractionMethod,
    ConfidenceLevel, LinguisticIntensity, EmotionalWeight, Specificity
)

from app.models.shard_models import CrystalShard, CrystalShardAI, ShardStatus


class ShardFactory:
    """Factory for creating test shards with realistic data."""
    
    SAMPLE_QUOTES = [
        "I love solving complex programming challenges in the morning",
        "I prefer working alone on deep technical problems",
        "I get energized by helping team members understand difficult concepts",
        "I need quiet time to process new information effectively",
        "I thrive in fast-paced, collaborative environments",
        "I prefer detailed planning before starting any project",
        "I enjoy experimenting with new technologies and approaches",
        "I value work-life balance and protect my personal time",
        "I find meaning in creating tools that help others",
        "I am motivated by solving real-world problems with impact"
    ]
    
    DIMENSIONS = [
        "work_preferences", "communication_style", "learning_style",
        "decision_making", "collaboration", "time_management",
        "problem_solving", "values", "motivation", "energy_patterns"
    ]
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self._counter = 0
    
    def create_unprocessed_shard(
        self,
        quote: Optional[str] = None,
        dimension: Optional[str] = None,
        convex_id: Optional[str] = None
    ) -> CrystalShard:
        """Create a shard in unprocessed state."""
        self._counter += 1
        idx = self._counter % len(self.SAMPLE_QUOTES)
        
        return self._create_shard(
            quote=quote or self.SAMPLE_QUOTES[idx],
            dimension=dimension or self.DIMENSIONS[idx % len(self.DIMENSIONS)],
            status=ShardStatus.unprocessed,
            convex_id=convex_id or f"shard_{uuid.uuid4().hex[:12]}"
        )
    
    def create_reserved_shard(
        self,
        formation_run_id: str,
        quote: Optional[str] = None,
        dimension: Optional[str] = None,
        convex_id: Optional[str] = None
    ) -> CrystalShard:
        """Create a shard in reserved state."""
        self._counter += 1
        idx = self._counter % len(self.SAMPLE_QUOTES)
        
        shard = self._create_shard(
            quote=quote or self.SAMPLE_QUOTES[idx],
            dimension=dimension or self.DIMENSIONS[idx % len(self.DIMENSIONS)],
            status=ShardStatus.reserved,
            convex_id=convex_id or f"shard_{uuid.uuid4().hex[:12]}"
        )
        
        shard.reserved_by_formation = formation_run_id
        shard.reserved_at = int(time.time() * 1000)
        
        return shard
    
    def create_consumed_shard(
        self,
        crystal_id: str,
        quote: Optional[str] = None,
        dimension: Optional[str] = None,
        convex_id: Optional[str] = None
    ) -> CrystalShard:
        """Create a shard in consumed state."""
        self._counter += 1
        idx = self._counter % len(self.SAMPLE_QUOTES)
        
        shard = self._create_shard(
            quote=quote or self.SAMPLE_QUOTES[idx],
            dimension=dimension or self.DIMENSIONS[idx % len(self.DIMENSIONS)],
            status=ShardStatus.used_for_crystal,
            convex_id=convex_id or f"shard_{uuid.uuid4().hex[:12]}"
        )
        
        shard.used_in_crystal_id = crystal_id
        shard.date_consumed = int(time.time() * 1000)
        
        return shard
    
    def create_batch_unprocessed(
        self,
        count: int = 10,
        dimensions: Optional[List[str]] = None
    ) -> List[CrystalShard]:
        """Create a batch of unprocessed shards."""
        shards = []
        
        for i in range(count):
            dimension = None
            if dimensions:
                dimension = dimensions[i % len(dimensions)]
            
            shards.append(self.create_unprocessed_shard(dimension=dimension))
        
        return shards
    
    def create_clusterable_batch(
        self,
        clusters: int = 3,
        shards_per_cluster: int = 5
    ) -> List[CrystalShard]:
        """
        Create shards that will cluster together.
        Returns shards grouped by dimension for predictable clustering.
        """
        shards = []
        
        for cluster_idx in range(clusters):
            dimension = self.DIMENSIONS[cluster_idx % len(self.DIMENSIONS)]
            
            for i in range(shards_per_cluster):
                shard = self.create_unprocessed_shard(dimension=dimension)
                shards.append(shard)
        
        return shards
    
    def _create_shard(
        self,
        quote: str,
        dimension: str,
        status: ShardStatus,
        convex_id: str
    ) -> CrystalShard:
        """Internal method to create a shard with all fields."""
        return CrystalShard(
            # AI fields
            exact_quote=quote,
            what_it_reveals=f"Reveals {dimension} pattern from: {quote[:50]}...",
            why_significant=f"Significant for understanding {dimension} preferences",
            situation_context="Test conversation context",
            dimension=dimension,
            temporal_context="During work discussion",
            confidence_level=ConfidenceLevel.high,
            linguistic_intensity=LinguisticIntensity.moderate,
            emotional_weight=EmotionalWeight.mild,
            specificity=Specificity.specific,
            connects_to=[f"{dimension}_related"],
            contradicts=[],
            reinforces=[f"{dimension}_pattern"],
            
            # Programmatic fields
            user_id=self.user_id,
            source_type=SourceType.conversation,
            extraction_method=ExtractionMethod.direct_quote,
            created_timestamp=int(time.time() * 1000),
            status=status,
            convex_id=convex_id,
            source="test_conversation",
            source_ids=["test_source"]
        )
    
    def create_ai_shard(
        self,
        quote: Optional[str] = None,
        dimension: Optional[str] = None
    ) -> CrystalShardAI:
        """Create an AI-generated shard (before programmatic fields added)."""
        self._counter += 1
        idx = self._counter % len(self.SAMPLE_QUOTES)
        
        return CrystalShardAI(
            exact_quote=quote or self.SAMPLE_QUOTES[idx],
            what_it_reveals=f"Test insight {self._counter}",
            why_significant=f"Test significance {self._counter}",
            situation_context="Test context",
            dimension=dimension or self.DIMENSIONS[idx % len(self.DIMENSIONS)],
            temporal_context="Test temporal context",
            confidence_level=ConfidenceLevel.high,
            linguistic_intensity=LinguisticIntensity.moderate,
            emotional_weight=EmotionalWeight.mild,
            specificity=Specificity.specific,
            connects_to=["test_connection"],
            contradicts=[],
            reinforces=["test_reinforcement"]
        )

