"""
Crystal Calculator Module

Handles all calculation and scoring methods for crystals:
- Evidence strength calculations
- Confidence score calculations
- Time span calculations
- Relevance scoring for prioritization

Separated from main management system for cleaner architecture.
"""

import logging
from typing import List
from datetime import datetime

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard

logger = logging.getLogger(__name__)

class CrystalCalculator:
    """Handles all crystal calculations and scoring."""
    
    def calculate_evidence_strength(self, existing_crystal: Crystal, new_shards: List[CrystalShard]) -> str:
        """Calculate evidence strength based on shard count and quality."""
        total_shards = existing_crystal.observation_count + len(new_shards)
        
        if total_shards >= 20:
            return "overwhelming"
        elif total_shards >= 10:
            return "strong"
        elif total_shards >= 5:
            return "moderate"
        else:
            return "weak"

    def calculate_evidence_strength_from_shards(self, shards: List[CrystalShard]) -> str:
        """Calculate evidence strength for new crystal."""
        shard_count = len(shards)
        
        if shard_count >= 15:
            return "overwhelming"
        elif shard_count >= 8:
            return "strong"
        elif shard_count >= 4:
            return "moderate"
        else:
            return "weak"

    def calculate_confidence_score(self, existing: Crystal, new: Crystal) -> str:
        """Calculate updated confidence score."""
        # Simple logic - could be more sophisticated
        existing_scores = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        new_scores = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        
        existing_val = existing_scores.get(existing.confidence_score, 1)
        new_val = new_scores.get(new.confidence_score, 1)
        
        # Average and boost slightly for reinforcement
        avg_val = min(4, (existing_val + new_val) / 2 + 0.5)
        
        score_map = {1: "developing", 2: "moderate", 3: "high", 4: "very_high"}
        return score_map[int(avg_val)]

    def calculate_time_span(self, existing_crystal: Crystal, new_shards: List[CrystalShard]) -> int:
        """Calculate time span covered by crystal evidence."""
        try:
            # Get timestamps from shards
            timestamps = []
            
            # Add existing time span (approximate)
            if existing_crystal.createdAt:
                timestamps.append(existing_crystal.createdAt)
            
            # Add new shard timestamps
            for shard in new_shards:
                if hasattr(shard, 'createdAt') and shard.createdAt:
                    timestamps.append(shard.createdAt)
                elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
                    timestamps.append(shard.extraction_timestamp)
            
            if len(timestamps) < 2:
                return existing_crystal.time_span_days or 1
            
            min_time = min(timestamps)
            max_time = max(timestamps)
            
            # Convert to days
            return max(1, int((max_time - min_time) / (1000 * 60 * 60 * 24)))
            
        except Exception as e:
            logger.error(f"Error calculating time span: {str(e)}")
            return existing_crystal.time_span_days or 1

    def calculate_time_span_from_shards(self, shards: List[CrystalShard]) -> int:
        """Calculate time span for new crystal from shards."""
        try:
            timestamps = []
            
            for shard in shards:
                if hasattr(shard, 'createdAt') and shard.createdAt:
                    timestamps.append(shard.createdAt)
                elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
                    timestamps.append(shard.extraction_timestamp)
            
            if len(timestamps) < 2:
                return 1
            
            min_time = min(timestamps)
            max_time = max(timestamps)
            
            return max(1, int((max_time - min_time) / (1000 * 60 * 60 * 24)))
            
        except Exception as e:
            logger.error(f"Error calculating time span from shards: {str(e)}")
            return 1

    def crystal_relevance_score(self, crystal: Crystal) -> float:
        """Calculate relevance score for crystal prioritization."""
        try:
            # Factors: usage frequency, confidence, recency, evidence strength
            usage_score = crystal.usage_frequency or 0.0
            
            confidence_scores = {"developing": 0.25, "moderate": 0.5, "high": 0.75, "very_high": 1.0}
            confidence_score = confidence_scores.get(crystal.confidence_score, 0.25)
            
            evidence_scores = {"weak": 0.25, "moderate": 0.5, "strong": 0.75, "overwhelming": 1.0}
            evidence_score = evidence_scores.get(crystal.evidence_strength, 0.25)
            
            # Recency (more recent = higher score)
            now = datetime.now().timestamp() * 1000
            days_old = (now - (crystal.last_used or crystal.createdAt or now)) / (1000 * 60 * 60 * 24)
            recency_score = max(0.1, 1.0 - (days_old / 365))  # Decay over a year
            
            return (usage_score * 0.3 + confidence_score * 0.3 + evidence_score * 0.2 + recency_score * 0.2)
            
        except Exception as e:
            logger.error(f"Error calculating relevance score: {str(e)}")
            return 0.0

    def merge_insights(self, existing: str, new: str) -> str:
        """Intelligently merge core insights."""
        if not existing:
            return new
        if not new:
            return existing
        
        # Simple merge - in production could use LLM for intelligent merging
        if len(new) > len(existing):
            return f"{new} (evolved from: {existing[:100]}...)"
        else:
            return f"{existing} (reinforced by: {new[:100]}...)"

    def merge_analysis(self, existing: str, new: str) -> str:
        """Intelligently merge detailed analysis."""
        if not existing:
            return new
        if not new:
            return existing
        
        return f"{existing}\n\n--- Updated Analysis ---\n{new}"

    def create_context_query_from_shards(self, shards: List[CrystalShard]) -> str:
        """Create a context query from source shards for better vector matching."""
        try:
            # Combine shard quotes and sources for context
            context_parts = []
            
            for shard in shards[:5]:  # Use top 5 shards for context
                if hasattr(shard, 'exact_quote') and shard.exact_quote:
                    context_parts.append(shard.exact_quote[:200])  # First 200 chars
                elif hasattr(shard, 'quote') and shard.quote:
                    context_parts.append(shard.quote[:200])  # Fallback for legacy
                if hasattr(shard, 'source') and shard.source:
                    context_parts.append(f"from {shard.source}")
            
            return " ".join(context_parts)
        except Exception as e:
            logger.error(f"Error creating context query: {str(e)}")
            return ""


# Global instance
crystal_calculator = CrystalCalculator()
