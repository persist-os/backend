"""
Quality Gate Validator - Simple threshold checks before formation.

Pydantic models handle structural validation.
This just checks if we have enough data to proceed.
"""

import logging
from typing import Dict, List, Any, Tuple, Optional
from datetime import datetime
from collections import Counter

logger = logging.getLogger(__name__)


class QualityGate:
    """Validates data readiness before expensive LLM calls."""
    
    def __init__(self, thresholds: Optional[Dict[str, Any]] = None):
        from app.agents.cognitive_field_layered.layer_configs import FORMATION_THRESHOLDS
        self.thresholds = thresholds or FORMATION_THRESHOLDS
    
    def check_formation_readiness(
        self,
        user_id: str,
        shards: List[Dict[str, Any]],
        stardust: List[Dict[str, Any]]
    ) -> Tuple[bool, Optional[str]]:
        """
        Check if user has sufficient data for formation.
        
        Returns: (is_ready, failure_reason)
        """
        logger.info(f"[QUALITY_GATE] Checking readiness: {len(shards)} shards, {len(stardust)} stardust")
        
        checks = [
            self._check_minimum_count(shards, stardust),
            self._check_temporal_span(shards),
            self._check_content_diversity(shards),
            self._check_content_quality(shards),
            self._check_recency(shards)
        ]
        
        for is_valid, reason in checks:
            if not is_valid:
                logger.warning(f"[QUALITY_GATE] ❌ {reason}")
                return False, reason
        
        logger.info(f"[QUALITY_GATE] ✅ Ready for formation")
        return True, None
    
    def _check_minimum_count(self, shards: List[Dict], stardust: List[Dict]) -> Tuple[bool, Optional[str]]:
        """Check minimum counts."""
        if len(shards) < self.thresholds["min_shards"]:
            return False, f"Need {self.thresholds['min_shards']} shards (have {len(shards)})"
        if len(stardust) < self.thresholds["min_stardust"]:
            return False, f"Need {self.thresholds['min_stardust']} stardust (have {len(stardust)})"
        return True, None
    
    def _check_temporal_span(self, shards: List[Dict]) -> Tuple[bool, Optional[str]]:
        """Check if shards span enough time."""
        timestamps = [self._extract_timestamp(s) for s in shards]
        timestamps = [t for t in timestamps if t]  # Remove None
        
        if len(timestamps) < 2:
            return False, "Insufficient temporal data"
        
        span_days = (max(timestamps) - min(timestamps)) / 86400
        if span_days < self.thresholds["min_days_span"]:
            return False, f"Temporal span {span_days:.1f} days < {self.thresholds['min_days_span']}"
        
        return True, None
    
    def _check_content_diversity(self, shards: List[Dict]) -> Tuple[bool, Optional[str]]:
        """Check content type diversity."""
        types = [s.get("contentType") or s.get("sourceType", "unknown") for s in shards]
        unique = len(set(types))
        
        if unique < self.thresholds["min_content_types"]:
            return False, f"Need {self.thresholds['min_content_types']} content types (have {unique})"
        
        return True, None
    
    def _check_content_quality(self, shards: List[Dict]) -> Tuple[bool, Optional[str]]:
        """Check content substance."""
        min_words = self.thresholds["min_words_per_shard"]
        substantial = sum(1 for s in shards if len((s.get("content") or "").split()) >= min_words)
        required = int(len(shards) * 0.7)  # 70% threshold
        
        if substantial < required:
            return False, f"Only {substantial}/{len(shards)} shards substantial (need {required})"
        
        return True, None
    
    def _check_recency(self, shards: List[Dict]) -> Tuple[bool, Optional[str]]:
        """Check most recent content isn't too old."""
        timestamps = [self._extract_timestamp(s) for s in shards]
        timestamps = [t for t in timestamps if t]
        
        if not timestamps:
            return False, "No temporal data"
        
        days_since = (datetime.now().timestamp() - max(timestamps)) / 86400
        if days_since > self.thresholds["max_days_since_last"]:
            return False, f"Last content {days_since:.1f} days ago (max {self.thresholds['max_days_since_last']})"
        
        return True, None
    
    def _extract_timestamp(self, item: Dict) -> Optional[float]:
        """Extract timestamp in seconds."""
        ts = item.get("_creationTime") or item.get("createdAt")
        if not ts:
            return None
        return ts / 1000 if ts > 1e12 else ts  # Convert ms to seconds


# Global instance
quality_gate = QualityGate()
