"""
Centralized Crystal System Configuration

This module provides a single source of truth for all thresholds, limits, and
configuration values across the Crystal Evolution, Formation Pipeline, and
Clustering systems.

Key Benefits:
- Environment variable overrides for production tuning
- Type-safe configuration with validation
- Clear documentation for each parameter's purpose
- No code deployment needed for threshold adjustments

Usage:
    from app.agents.persona_crystallization.crystal_config import get_config
    
    config = get_config()
    if similarity > config.evolution_similarity_threshold:
        # trigger evolution
"""

import os
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class CrystalSystemConfig:
    """
    Centralized configuration for all crystal systems.
    
    All thresholds can be overridden via environment variables in the format:
    CRYSTAL_{SECTION}_{PARAMETER} (e.g., CRYSTAL_EVOLUTION_SIMILARITY_THRESHOLD)
    
    Thresholds are grouped by system component for clarity.
    """
    
    # ==========================================
    # EVOLUTION SYSTEM THRESHOLDS
    # ==========================================
    
    evolution_similarity_threshold: float = 0.55
    """
    Semantic similarity threshold for evolution trigger.
    
    Purpose: Determines when a new crystal is similar enough to an existing 
    crystal to trigger evolution rather than creation.
    
    Range: 0.0-1.0 (higher = more strict)
    Default: 0.55 (55% similarity)
    Impact: Lower = more evolutions, fewer duplicates | Higher = more new crystals
    
    ENV: CRYSTAL_EVOLUTION_SIMILARITY_THRESHOLD
    """
    
    evolution_dimension_overlap_threshold: float = 0.65
    """
    Dimension overlap threshold for evolution trigger.
    
    Purpose: Determines when crystals share enough thematic dimensions to merge.
    
    Range: 0.0-1.0 (higher = more strict)
    Default: 0.65 (65% overlap)
    Impact: Lower = more dimension-based merging | Higher = stricter dimension matching
    
    ENV: CRYSTAL_EVOLUTION_DIMENSION_OVERLAP_THRESHOLD
    """
    
    evolution_evidence_accumulation_threshold: int = 3
    """
    Minimum new shards required to trigger evolution.
    
    Purpose: Ensures sufficient new evidence before evolving a crystal.
    
    Range: 1+ (higher = more strict)
    Default: 3 shards
    Impact: Lower = more frequent evolution | Higher = more evidence required
    
    ENV: CRYSTAL_EVOLUTION_EVIDENCE_THRESHOLD
    """
    
    evolution_confidence_boost_threshold: int = 1
    """
    Confidence level improvement needed to trigger evolution.
    
    Purpose: Detects when user confidence in an insight has increased significantly.
    
    Range: 1+ levels
    Default: 1 level
    Impact: Lower = more sensitive to confidence changes
    
    ENV: CRYSTAL_EVOLUTION_CONFIDENCE_THRESHOLD
    """
    
    evolution_strength_boost_threshold: int = 1
    """
    Evidence strength improvement needed to trigger evolution.
    
    Purpose: Detects when supporting evidence has become stronger.
    
    Range: 1+ levels
    Default: 1 level
    Impact: Lower = more sensitive to evidence strength changes
    
    ENV: CRYSTAL_EVOLUTION_STRENGTH_THRESHOLD
    """
    
    # ==========================================
    # FORMATION PIPELINE THRESHOLDS
    # ==========================================
    
    formation_min_shards: int = 12
    """
    Minimum unprocessed shards required to trigger formation.
    
    Purpose: Prevents premature formation with insufficient data.
    
    Range: 5-30 (lower = more frequent | higher = more data required)
    Default: 12 shards
    Impact: Lower = more frequent formations | Higher = longer wait, better quality
    
    ENV: CRYSTAL_FORMATION_MIN_SHARDS
    """
    
    formation_cooldown_hours: float = 6.0
    """
    Minimum hours between formation runs for a user.
    
    Purpose: Prevents formation spam and resource exhaustion.
    
    Range: 0.25-72 hours (0.25 = 15 minutes for testing)
    Default: 6.0 hours
    Impact: Lower = more frequent formations | Higher = less frequent but more data
    
    ENV: CRYSTAL_FORMATION_COOLDOWN_HOURS
    """
    
    formation_min_cluster_size: int = 5
    """
    Minimum shards per dimension to trigger ML clustering.
    
    Purpose: Ensures enough data for meaningful clustering.
    
    Range: 3-10 shards
    Default: 5 shards
    Impact: Lower = more clustering attempts | Higher = more broad clusters
    
    ENV: CRYSTAL_FORMATION_MIN_CLUSTER_SIZE
    """
    
    # ==========================================
    # MATCHING SYSTEM THRESHOLDS
    # ==========================================
    
    matching_similarity_threshold: float = 0.45
    """
    Similarity threshold for crystal matching.
    
    Purpose: Determines when crystals are similar enough to be considered matches.
    Note: Should be lower than evolution_similarity_threshold to catch more candidates.
    
    Range: 0.0-1.0 (higher = more strict)
    Default: 0.45 (45% similarity)
    Impact: Lower = more matches, more evolution candidates | Higher = fewer matches
    
    ENV: CRYSTAL_MATCHING_SIMILARITY_THRESHOLD
    """
    
    matching_context_threshold: float = 0.20
    """
    Broad context gathering threshold for matching.
    
    Purpose: Casts a wide net to gather contextual crystals for enrichment.
    Note: Should be significantly lower than matching_similarity_threshold.
    
    Range: 0.0-0.5 (higher = more strict)
    Default: 0.20 (20% similarity)
    Impact: Lower = more context | Higher = more focused context
    
    ENV: CRYSTAL_MATCHING_CONTEXT_THRESHOLD
    """
    
    # ==========================================
    # MANAGEMENT SYSTEM THRESHOLDS
    # ==========================================
    
    management_similarity_threshold: float = 0.45
    """
    Similarity threshold for duplicate prevention in management.
    
    Purpose: Prevents duplicate crystals during lifecycle management.
    Note: Should match matching_similarity_threshold for consistency.
    
    Range: 0.0-1.0 (higher = more strict)
    Default: 0.45 (45% similarity)
    Impact: Lower = more aggressive deduplication | Higher = allows more similar crystals
    
    ENV: CRYSTAL_MANAGEMENT_SIMILARITY_THRESHOLD
    """
    
    management_semantic_similarity_threshold: float = 0.85
    """
    High-precision semantic similarity for deduplication.
    
    Purpose: Detects near-identical crystals for removal.
    
    Range: 0.7-1.0 (higher = more strict)
    Default: 0.85 (85% similarity)
    Impact: Lower = more aggressive deduplication | Higher = only removes near-duplicates
    
    ENV: CRYSTAL_MANAGEMENT_SEMANTIC_THRESHOLD
    """
    
    management_relationship_threshold: float = 0.60
    """
    Similarity threshold for crystal relationship detection.
    
    Purpose: Determines when crystals should be linked via relationships.
    
    Range: 0.4-0.8 (higher = more strict)
    Default: 0.60 (60% similarity)
    Impact: Lower = more relationships | Higher = stricter relationship criteria
    
    ENV: CRYSTAL_MANAGEMENT_RELATIONSHIP_THRESHOLD
    """
    
    # ==========================================
    # CAPACITY & LIMITS
    # ==========================================
    
    max_crystals_per_user: int = 20
    """
    Maximum crystals a user can have (soft limit with graduated consolidation).
    
    Purpose: Caps crystal growth while allowing flexibility for active users.
    With graduated consolidation (intelligence analyzer), system becomes more
    aggressive about merging similar crystals as count approaches this limit.
    
    Graduated pressure modes:
    - 0-10 crystals: Conservative (70% overlap to merge)
    - 11-16 crystals: Moderate (60% overlap, 0.65+ similarity)  
    - 17-20 crystals: Aggressive (50% overlap, 0.55+ similarity)
    
    Range: 15-30 (higher = more crystals allowed)
    Default: 20 crystals (raised from 15 due to better consolidation)
    Impact: Lower = stricter capping | Higher = more crystals but relies on consolidation
    
    ENV: CRYSTAL_MAX_CRYSTALS_PER_USER
    """
    
    max_crystals_per_dimension: int = 4
    """
    Maximum crystals per dimension (ensures breadth).
    
    Purpose: Prevents over-concentration in single dimensions.
    
    Range: 2-10 (higher = more per dimension)
    Default: 4 crystals
    Impact: Lower = broader coverage | Higher = deeper per dimension
    
    ENV: CRYSTAL_MAX_CRYSTALS_PER_DIMENSION
    """
    
    max_evolution_history_entries: int = 50
    """
    Maximum evolution history entries per crystal.
    
    Purpose: Prevents unbounded growth of evolution history.
    
    Range: 20-100 (higher = more history)
    Default: 50 entries
    Impact: Lower = less history, smaller data | Higher = more complete history
    
    ENV: CRYSTAL_MAX_EVOLUTION_HISTORY
    """
    
    max_supporting_quotes: int = 25
    """
    Maximum supporting quotes per crystal.
    
    Purpose: Prevents unbounded evidence accumulation.
    
    Range: 10-50 (higher = more quotes)
    Default: 25 quotes
    Impact: Lower = more selective | Higher = more comprehensive evidence
    
    ENV: CRYSTAL_MAX_SUPPORTING_QUOTES
    """
    
    # ==========================================
    # TIMEOUTS & CIRCUIT BREAKERS
    # ==========================================
    
    vector_search_timeout_seconds: float = 15.0
    """
    Timeout for vector search operations.
    
    Purpose: Prevents hanging on slow vector searches.
    
    Range: 5-60 seconds (higher = more patient)
    Default: 15.0 seconds
    Impact: Lower = faster failures, more fallbacks | Higher = fewer timeouts
    
    ENV: CRYSTAL_VECTOR_SEARCH_TIMEOUT
    """
    
    circuit_breaker_failure_threshold: int = 5
    """
    Consecutive failures before circuit breaker opens.
    
    Purpose: Protects against cascading failures.
    
    Range: 3-10 (higher = more tolerant)
    Default: 5 failures
    Impact: Lower = opens faster, more protective | Higher = more tolerant
    
    ENV: CRYSTAL_CIRCUIT_BREAKER_THRESHOLD
    """
    
    circuit_breaker_timeout_seconds: int = 300
    """
    Circuit breaker timeout before attempting recovery (seconds).
    
    Purpose: Allows time for system recovery before retry.
    
    Range: 60-600 seconds (higher = longer recovery time)
    Default: 300 seconds (5 minutes)
    Impact: Lower = faster retry | Higher = more recovery time
    
    ENV: CRYSTAL_CIRCUIT_BREAKER_TIMEOUT
    """
    
    def __post_init__(self):
        """Validate configuration consistency after initialization."""
        self._validate_threshold_relationships()
        self._log_configuration()
    
    def _validate_threshold_relationships(self):
        """
        Validate that related thresholds maintain logical relationships.
        
        This prevents configuration errors like having matching_similarity_threshold
        higher than evolution_similarity_threshold, which would cause matching to
        skip valid evolution candidates.
        """
        errors = []
        
        # Context threshold should be lower than matching threshold
        if self.matching_context_threshold >= self.matching_similarity_threshold:
            errors.append(
                f"matching_context_threshold ({self.matching_context_threshold}) "
                f"should be lower than matching_similarity_threshold ({self.matching_similarity_threshold})"
            )
        
        # Matching threshold should be lower than evolution threshold
        if self.matching_similarity_threshold > self.evolution_similarity_threshold:
            errors.append(
                f"matching_similarity_threshold ({self.matching_similarity_threshold}) "
                f"should be lower than or equal to evolution_similarity_threshold ({self.evolution_similarity_threshold})"
            )
        
        # Semantic deduplication should be higher than regular matching
        if self.management_semantic_similarity_threshold <= self.management_similarity_threshold:
            errors.append(
                f"management_semantic_similarity_threshold ({self.management_semantic_similarity_threshold}) "
                f"should be higher than management_similarity_threshold ({self.management_similarity_threshold})"
            )
        
        # Formation min shards should be reasonable
        if self.formation_min_shards < 5:
            logger.warning(
                f"formation_min_shards ({self.formation_min_shards}) is quite low - "
                f"may result in low-quality formations"
            )
        
        if errors:
            error_msg = "Configuration validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
            raise ValueError(error_msg)
    
    def _log_configuration(self):
        """Log current configuration for debugging and auditing."""
        logger.info("=" * 60)
        logger.info("CRYSTAL SYSTEM CONFIGURATION")
        logger.info("=" * 60)
        logger.info("Evolution Thresholds:")
        logger.info(f"  similarity: {self.evolution_similarity_threshold}")
        logger.info(f"  dimension_overlap: {self.evolution_dimension_overlap_threshold}")
        logger.info(f"  evidence_accumulation: {self.evolution_evidence_accumulation_threshold}")
        logger.info("Formation Thresholds:")
        logger.info(f"  min_shards: {self.formation_min_shards}")
        logger.info(f"  cooldown_hours: {self.formation_cooldown_hours}")
        logger.info("Matching Thresholds:")
        logger.info(f"  similarity: {self.matching_similarity_threshold}")
        logger.info(f"  context: {self.matching_context_threshold}")
        logger.info("Timeouts:")
        logger.info(f"  vector_search: {self.vector_search_timeout_seconds}s")
        logger.info(f"  circuit_breaker: {self.circuit_breaker_timeout_seconds}s")
        logger.info("=" * 60)


def _load_from_env() -> CrystalSystemConfig:
    """
    Load configuration from environment variables with type coercion.
    
    Environment variables override defaults using the pattern:
    CRYSTAL_{SECTION}_{PARAMETER}
    
    Returns:
        CrystalSystemConfig with environment overrides applied
    """
    def get_float(key: str, default: float) -> float:
        """Get float from environment or return default."""
        value = os.getenv(key)
        if value is None:
            return default
        try:
            return float(value)
        except ValueError:
            logger.warning(f"Invalid float value for {key}: {value}, using default: {default}")
            return default
    
    def get_int(key: str, default: int) -> int:
        """Get int from environment or return default."""
        value = os.getenv(key)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError:
            logger.warning(f"Invalid int value for {key}: {value}, using default: {default}")
            return default
    
    return CrystalSystemConfig(
        # Evolution thresholds
        evolution_similarity_threshold=get_float("CRYSTAL_EVOLUTION_SIMILARITY_THRESHOLD", 0.55),
        evolution_dimension_overlap_threshold=get_float("CRYSTAL_EVOLUTION_DIMENSION_OVERLAP_THRESHOLD", 0.65),
        evolution_evidence_accumulation_threshold=get_int("CRYSTAL_EVOLUTION_EVIDENCE_THRESHOLD", 3),
        evolution_confidence_boost_threshold=get_int("CRYSTAL_EVOLUTION_CONFIDENCE_THRESHOLD", 1),
        evolution_strength_boost_threshold=get_int("CRYSTAL_EVOLUTION_STRENGTH_THRESHOLD", 1),
        
        # Formation thresholds
        formation_min_shards=get_int("CRYSTAL_FORMATION_MIN_SHARDS", 12),
        formation_cooldown_hours=get_float("CRYSTAL_FORMATION_COOLDOWN_HOURS", 6.0),
        formation_min_cluster_size=get_int("CRYSTAL_FORMATION_MIN_CLUSTER_SIZE", 5),
        
        # Matching thresholds
        matching_similarity_threshold=get_float("CRYSTAL_MATCHING_SIMILARITY_THRESHOLD", 0.45),
        matching_context_threshold=get_float("CRYSTAL_MATCHING_CONTEXT_THRESHOLD", 0.20),
        
        # Management thresholds
        management_similarity_threshold=get_float("CRYSTAL_MANAGEMENT_SIMILARITY_THRESHOLD", 0.45),
        management_semantic_similarity_threshold=get_float("CRYSTAL_MANAGEMENT_SEMANTIC_THRESHOLD", 0.85),
        management_relationship_threshold=get_float("CRYSTAL_MANAGEMENT_RELATIONSHIP_THRESHOLD", 0.60),
        
        # Capacity limits
        max_crystals_per_user=get_int("CRYSTAL_MAX_CRYSTALS_PER_USER", 20),
        max_crystals_per_dimension=get_int("CRYSTAL_MAX_CRYSTALS_PER_DIMENSION", 4),
        max_evolution_history_entries=get_int("CRYSTAL_MAX_EVOLUTION_HISTORY", 50),
        max_supporting_quotes=get_int("CRYSTAL_MAX_SUPPORTING_QUOTES", 25),
        
        # Timeouts & circuit breakers
        vector_search_timeout_seconds=get_float("CRYSTAL_VECTOR_SEARCH_TIMEOUT", 15.0),
        circuit_breaker_failure_threshold=get_int("CRYSTAL_CIRCUIT_BREAKER_THRESHOLD", 5),
        circuit_breaker_timeout_seconds=get_int("CRYSTAL_CIRCUIT_BREAKER_TIMEOUT", 300),
    )


# Singleton configuration instance
_config: Optional[CrystalSystemConfig] = None


def get_config() -> CrystalSystemConfig:
    """
    Get the singleton configuration instance.
    
    Configuration is loaded once on first access and cached.
    Environment variables are read during this initialization.
    
    Returns:
        CrystalSystemConfig singleton instance
    """
    global _config
    if _config is None:
        _config = _load_from_env()
    return _config


def reload_config() -> CrystalSystemConfig:
    """
    Force reload configuration from environment variables.
    
    Useful for testing or hot-reloading configuration changes.
    
    Returns:
        Newly loaded CrystalSystemConfig instance
    """
    global _config
    _config = _load_from_env()
    return _config
