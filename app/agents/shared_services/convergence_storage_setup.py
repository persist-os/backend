"""
Convergence Storage Setup for Backend

Simple helper to configure The Convergence framework to use Convex as its storage backend.
All optimization runs will automatically save to Convex tables instead of SQLite/files.

Usage:
    from app.agents.shared_services.convergence_storage_setup import get_convergence_storage
    
    # Get Convex storage (uses backend's existing toolkit)
    storage = get_convergence_storage()
    
    # Use with Convergence SDK
    from convergence import ConvergenceSDK
    
    sdk = ConvergenceSDK(
        storage=storage,  # All data goes to Convex
        ...
    )
"""

import logging

logger = logging.getLogger(__name__)


def get_convergence_storage():
    """
    Get Convex storage for The Convergence framework.
    
    Returns:
        ConvexStorage instance that routes all Convergence data to Convex
    
    Example:
        ```python
        storage = get_convergence_storage()
        
        # Now when Convergence runs optimizations:
        # - Episodes → convergence_rl_training_data table
        # - Experiments → convergence_optimization_experiments table
        # - Runs → convergence_optimization_runs table
        # - Winners → convergence_configs table (via promote_configs)
        ```
    """
    try:
        from convergence.storage import ConvexStorage
        
        storage = ConvexStorage()
        logger.info("[CONVERGENCE] Initialized Convex storage backend")
        return storage
        
    except ImportError as e:
        logger.error(
            "[CONVERGENCE] Failed to initialize Convex storage. "
            "Make sure The Convergence package is installed: "
            f"{e}"
        )
        raise RuntimeError(
            "ConvexStorage requires The Convergence package. "
            "Install it or fall back to legacy storage."
        ) from e


def get_legacy_storage():
    """
    Get legacy storage (SQLite + File) for backward compatibility.
    
    Use this if you want to keep the old dual-write system.
    """
    try:
        from convergence.storage import get_legacy_storage as _get_legacy
        
        storage = _get_legacy(cache_enabled=True)
        logger.info("[CONVERGENCE] Initialized legacy storage backend (SQLite + File)")
        return storage
        
    except ImportError as e:
        logger.error(f"[CONVERGENCE] Failed to initialize legacy storage: {e}")
        raise


# Example: How to run optimization with Convex storage
"""
from app.agents.shared_services.convergence_storage_setup import get_convergence_storage
from convergence import ConvergenceSDK

# Initialize SDK with Convex storage
storage = get_convergence_storage()
sdk = ConvergenceSDK(
    storage=storage,
    # Other config...
)

# Run optimization
results = await sdk.optimize(
    system_name="context_enrichment_mab",
    test_cases=test_cases,
    # ...
)

# Results automatically saved to:
# - convergence_optimization_runs (run metadata)
# - convergence_optimization_experiments (all experiments)
# - convergence_configs (winning configs, via promote_configs call)
# - convergence_rl_training_data (if using RL/agents)
"""

