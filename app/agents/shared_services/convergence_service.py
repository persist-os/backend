"""
Convergence Service

Unified service for loading and managing Convergence-optimized configurations.
Provides a simple interface for all systems (MAB, tool workflows, agents) to
access optimized parameters from The Convergence framework.

Key Features:
- Load top N configs for any system
- Automatic fallback to defaults if no configs exist
- Track config usage and success rates
- Simple interface for MAB systems and tool workflows
"""

import logging
from typing import Dict, Any, List, Optional, TypeVar, Generic
from dataclasses import dataclass

from app.convex_toolkit.api import convergence_convex

logger = logging.getLogger(__name__)

T = TypeVar('T')  # Generic type for config params


@dataclass
class ConvergenceConfig(Generic[T]):
    """
    Runtime wrapper for Convergence config with typed parameters.
    
    NOTE: This is distinct from app.models.convergence.ConvergenceConfig:
    - This dataclass is used for internal service operations with generic typing
    - app.models.convergence.ConvergenceConfig is a Pydantic model for API validation
    
    Both represent the same data but serve different purposes in the architecture.
    """
    config_id: str
    system_name: str
    params: T
    score: float
    rank: int
    status: str
    version: str
    
    def __post_init__(self):
        """Validate config data."""
        if not self.config_id:
            raise ValueError("config_id is required")
        if not self.system_name:
            raise ValueError("system_name is required")
        if self.score < 0 or self.score > 1:
            raise ValueError(f"score must be between 0 and 1, got {self.score}")


class ConvergenceService:
    """Service for loading and managing Convergence configs."""
    
    def __init__(self):
        """Initialize the Convergence service."""
        self.cache: Dict[str, List[ConvergenceConfig]] = {}
        self.cache_ttl_seconds = 300  # 5 minutes
        self.last_fetch_times: Dict[str, float] = {}
        
        logger.info("[CONVERGENCE] Service initialized")
    
    async def load_optimized_config(
        self,
        system_name: str,
        rank: int = 1
    ) -> Dict[str, Any]:
        """
        Load a single optimized config for a system.
        
        NEVER uses fallback - forces convergence optimization to run.
        This ensures the system always learns from real optimized configs.
        
        Args:
            system_name: System identifier (e.g., "context_enrichment")
            rank: Config rank to load (1 = best, default)
        
        Returns:
            Config params dict (empty if no configs exist)
        
        Example:
            ```python
            config = await convergence_service.load_optimized_config(
                "context_enrichment",
                rank=1
            )
            
            # Use config (empty if optimization hasn't run yet)
            threshold = config.get("threshold", 0.5)  # Default if empty
            limit = config.get("limit", 10)  # Default if empty
            ```
        """
        try:
            response = await convergence_convex.get_config_by_rank(
                system_name=system_name,
                rank=rank,
                status="active"
            )
            
            if response.get("success") and response.get("data"):
                config_data = response["data"]
                params = config_data.get("params", {})
                
                logger.info(
                    f"[CONVERGENCE] Loaded optimized config for {system_name} "
                    f"(rank {rank}, score {config_data.get('score', 0):.3f})"
                )
                
                return params
            else:
                logger.warning(f"[CONVERGENCE] No optimized config for {system_name}")
                logger.info(f"[CONVERGENCE] System needs convergence optimization")
                return {}
                    
        except Exception as e:
            logger.error(
                f"[CONVERGENCE] Error loading config for {system_name}: {e}",
                exc_info=True
            )
            logger.warning(f"[CONVERGENCE] System needs convergence optimization")
            return {}
    
    async def load_top_configs(
        self,
        system_name: str,
        limit: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Load top N optimized configs for a system (for MAB arms).
        
        NEVER uses fallback - forces convergence optimization to run.
        This ensures the MAB always learns from real optimized configs.
        
        Args:
            system_name: System identifier
            limit: Number of configs to load (default 3)
        
        Returns:
            List of config params dicts (empty if none exist)
        
        Example:
            ```python
            # Load top 3 configs as MAB arms
            arms = await convergence_service.load_top_configs(
                "context_enrichment",
                limit=3
            )
            
            # Initialize MAB with these arms (empty if optimization hasn't run)
            if arms:
                await initialize_user_arms(user_id, arms)
            ```
        """
        try:
            response = await convergence_convex.get_top_configs(
                system_name=system_name,
                limit=limit,
                status="active"
            )
            
            if response.get("success") and response.get("data"):
                configs = response["data"]
                
                if not configs:
                    logger.warning(f"[CONVERGENCE] No active configs for {system_name}")
                    logger.info(f"[CONVERGENCE] System needs convergence optimization")
                    return []
                
                params_list = [c.get("params", {}) for c in configs]
                
                logger.info(
                    f"[CONVERGENCE] Loaded {len(params_list)} optimized configs "
                    f"for {system_name}"
                )
                
                return params_list
            else:
                logger.warning(f"[CONVERGENCE] No configs for {system_name}")
                logger.info(f"[CONVERGENCE] System needs convergence optimization")
                return []
                
        except Exception as e:
            logger.error(
                f"[CONVERGENCE] Error loading top configs for {system_name}: {e}",
                exc_info=True
            )
            logger.warning(f"[CONVERGENCE] System needs convergence optimization")
            return []
    
    async def get_system_stats(self, system_name: str) -> Optional[Dict[str, Any]]:
        """
        Get statistics for a system's configs.
        
        Args:
            system_name: System identifier
        
        Returns:
            Stats dict or None
        """
        try:
            response = await convergence_convex.get_system_stats(system_name)
            
            if response.get("success"):
                return response.get("data")
            else:
                logger.error(
                    f"[CONVERGENCE] Failed to get stats for {system_name}: "
                    f"{response.get('error')}"
                )
                return None
                
        except Exception as e:
            logger.error(
                f"[CONVERGENCE] Error getting stats for {system_name}: {e}",
                exc_info=True
            )
            return None


# Global instance (singleton pattern)
convergence_service = ConvergenceService()

