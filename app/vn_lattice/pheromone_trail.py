"""
VN-encoded pheromone trails for stigmergic learning.

Agents deposit success patterns as VN pheromones. Future agents sample strongest trails
to guide behavior without explicit coordination.
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, ConfigDict

from app.vn_lattice.symbol_lexicon import TRAIL
from app.vn_lattice.compression_engine import get_vn_compression_engine
from app.rate_limiter.redis_client import get_redis_client, execute_with_retry

logger = logging.getLogger(__name__)


class PheromoneTrail(BaseModel):
    """
    VN-encoded pheromone trail for stigmergic learning.
    
    Example VN: "●TRAIL|approach:citation_extraction|context:academic_papers|yield:12_citations|R:0.11|strength:0.89"
    """
    approach: str = Field(..., description="VN-encoded approach vector")
    context: str = Field(..., description="Semantic context signature")
    yield_metric: Any = Field(..., description="What the approach produced")
    r_factor: float = Field(..., ge=0.0, le=1.0, description="Quality score (R-factor)")
    strength: float = Field(..., ge=0.0, le=1.0, description="Pheromone concentration (decays over time)")
    timestamp: float = Field(default_factory=time.time, description="Deposit timestamp")
    half_life_hours: float = Field(default=24.0, description="Half-life in hours for evaporation")
    
    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
    )
    
    def to_vn(self) -> str:
        """Serialize to VN pheromone format."""
        yield_str = str(self.yield_metric) if not isinstance(self.yield_metric, str) else self.yield_metric
        parts = [
            f"{TRAIL}|approach:{self.approach}",
            f"context:{self.context}",
            f"yield:{yield_str}",
            f"R:{self.r_factor:.3f}",
            f"strength:{self.strength:.2f}",
            f"timestamp:{self.timestamp}",
        ]
        return "|".join(parts)
    
    @classmethod
    def from_vn(cls, vn_string: str) -> "PheromoneTrail":
        """Parse VN pheromone string to PheromoneTrail."""
        if not vn_string or "|" not in vn_string:
            raise ValueError(f"Invalid VN pheromone format: {vn_string}")
        
        parts = vn_string.split("|")
        if not parts or not parts[0].startswith("●"):
            raise ValueError(f"Invalid VN pheromone format: missing trail symbol")
        
        fields: Dict[str, str] = {}
        for part in parts[1:]:
            if ":" not in part:
                continue
            key, value = part.split(":", 1)
            fields[key] = value
        
        if "approach" not in fields or "context" not in fields or "yield" not in fields:
            raise ValueError(f"Missing required fields in VN pheromone: {vn_string}")
        
        return cls(
            approach=fields["approach"],
            context=fields["context"],
            yield_metric=fields["yield"],
            r_factor=float(fields.get("R", "0.0")),
            strength=float(fields.get("strength", "1.0")),
            timestamp=float(fields.get("timestamp", time.time())),
        )
    
    def get_current_strength(self) -> float:
        """Calculate current strength after evaporation."""
        elapsed_hours = (time.time() - self.timestamp) / 3600.0
        decay_factor = 2 ** (-elapsed_hours / self.half_life_hours)
        return self.strength * decay_factor


class PheromoneTrailManager:
    """
    Manages pheromone trail storage and retrieval.
    
    Stores trails in Redis with TTL based on strength and half-life.
    """
    
    def __init__(self):
        """Initialize pheromone trail manager."""
        self._redis_prefix = "vn:pheromone:trail:"
    
    async def deposit_trail(
        self,
        approach: str,
        context: str,
        yield_metric: Any,
        r_factor: float,
        strength: float = 1.0,
    ) -> bool:
        """
        Deposit a success pattern as VN pheromone trail.
        
        Args:
            approach: VN-encoded approach vector
            context: Semantic context signature
            yield_metric: What the approach produced
            r_factor: Quality score (0-1)
            strength: Initial concentration (0-1)
            
        Returns:
            bool: True if deposited successfully
        """
        redis_client = await get_redis_client()
        if not redis_client:
            logger.warning("[PHEROMONE] Redis unavailable, cannot deposit trail")
            return False
        
        trail = PheromoneTrail(
            approach=approach,
            context=context,
            yield_metric=yield_metric,
            r_factor=r_factor,
            strength=strength,
        )
        
        # Store as VN string
        trail_vn = trail.to_vn()
        
        # Calculate TTL based on half-life (store for 2x half-life)
        ttl_seconds = int(trail.half_life_hours * 2 * 3600)
        
        # Use context as key (allows sampling by context)
        key = f"{self._redis_prefix}{context}"
        
        async def _deposit_operation(client) -> bool:
            """Store trail in Redis sorted set (sorted by strength)."""
            # Use sorted set to enable strength-based sampling
            score = trail.strength * trail.r_factor  # Combined score for ranking
            await client.zadd(key, {trail_vn: score})
            await client.expire(key, ttl_seconds)
            logger.debug(f"[PHEROMONE] Deposited trail for context '{context}' with strength {strength:.2f}")
            return True
        
        try:
            result = await execute_with_retry(_deposit_operation, client=redis_client, max_retries=2)
            return result is not None
        except Exception as e:
            logger.error(f"[PHEROMONE] Error depositing trail: {e}", exc_info=True)
            return False
    
    async def sample_trails(
        self,
        context: str,
        limit: int = 5,
        min_strength: float = 0.1,
    ) -> List[PheromoneTrail]:
        """
        Retrieve strongest trails for a given context.
        
        Args:
            context: Semantic context signature
            limit: Maximum number of trails to return
            min_strength: Minimum current strength threshold
            
        Returns:
            List of PheromoneTrail instances, sorted by strength (strongest first)
        """
        redis_client = await get_redis_client()
        if not redis_client:
            logger.warning("[PHEROMONE] Redis unavailable, cannot sample trails")
            return []
        
        key = f"{self._redis_prefix}{context}"
        
        async def _sample_operation(client) -> List[str]:
            """Retrieve trails from Redis sorted set."""
            # Get top trails by score (descending order)
            trails = await client.zrevrange(key, 0, limit - 1, withscores=False)
            return [t.decode() if isinstance(t, bytes) else t for t in trails]
        
        try:
            trail_strings = await execute_with_retry(_sample_operation, client=redis_client, max_retries=2)
            if not trail_strings:
                return []
            
            # Parse trails and filter by current strength
            trails = []
            for trail_str in trail_strings:
                try:
                    trail = PheromoneTrail.from_vn(trail_str)
                    current_strength = trail.get_current_strength()
                    if current_strength >= min_strength:
                        trail.strength = current_strength  # Update to current strength
                        trails.append(trail)
                except Exception as e:
                    logger.warning(f"[PHEROMONE] Failed to parse trail: {e}")
                    continue
            
            # Sort by strength (strongest first)
            trails.sort(key=lambda t: t.strength * t.r_factor, reverse=True)
            return trails[:limit]
            
        except Exception as e:
            logger.error(f"[PHEROMONE] Error sampling trails: {e}", exc_info=True)
            return []
    
    async def evaporate_trails(self, context: Optional[str] = None) -> int:
        """
        Evaporate trails below threshold strength (cleanup).
        
        Args:
            context: Optional context to evaporate (None = all contexts)
            
        Returns:
            Number of trails removed
        """
        redis_client = await get_redis_client()
        if not redis_client:
            return 0
        
        if context:
            keys = [f"{self._redis_prefix}{context}"]
        else:
            # Get all pheromone keys (pattern match)
            pattern = f"{self._redis_prefix}*"
            keys = []
            async for key in redis_client.scan_iter(match=pattern):
                keys.append(key.decode() if isinstance(key, bytes) else key)
        
        removed_count = 0
        min_strength = 0.01  # Remove trails below 1% strength
        
        for key in keys:
            try:
                # Get all trails
                trail_strings = await redis_client.zrange(key, 0, -1, withscores=False)
                
                for trail_str in trail_strings:
                    trail_str_decoded = trail_str.decode() if isinstance(trail_str, bytes) else trail_str
                    try:
                        trail = PheromoneTrail.from_vn(trail_str_decoded)
                        current_strength = trail.get_current_strength()
                        if current_strength < min_strength:
                            # Remove from sorted set
                            await redis_client.zrem(key, trail_str)
                            removed_count += 1
                    except Exception:
                        continue
            except Exception as e:
                logger.warning(f"[PHEROMONE] Error evaporating trails from {key}: {e}")
                continue
        
        if removed_count > 0:
            logger.info(f"[PHEROMONE] Evaporated {removed_count} trails")
        
        return removed_count


# Singleton instance
_pheromone_manager: Optional[PheromoneTrailManager] = None
_manager_lock = asyncio.Lock()


async def get_pheromone_manager() -> PheromoneTrailManager:
    """Get singleton pheromone trail manager instance."""
    global _pheromone_manager
    
    if _pheromone_manager is not None:
        return _pheromone_manager
    
    async with _manager_lock:
        if _pheromone_manager is None:
            _pheromone_manager = PheromoneTrailManager()
        return _pheromone_manager


