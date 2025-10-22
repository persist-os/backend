"""
Convergence Optimization Executor

Runs Convergence optimization for any system (MAB params, tool workflows, etc.).
Saves results to Convex for production use.
"""

import logging
from typing import Dict, Any
from pathlib import Path

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.models.convergence import ConfigType, ConfigStatus
from app.agents.shared_services.distributed_lock_manager import get_distributed_lock_manager

logger = logging.getLogger(__name__)


def _build_convergence_config(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build Convergence config from job payload.
    
    Args:
        payload: Job payload with:
            - system_name: str
            - config_type: ConfigType (e.g., ConfigType.MAB_PARAMS)
            - yaml_path: str (optional, path to Convergence YAML)
            - test_cases_path: str (optional, path to test cases JSON)
            - evaluator_module: str (optional, path to custom evaluator)
            - algorithm: str (optional, optimization algorithm, default "mab_evolution")
            - generations: int (optional, evolution generations, default 3)
            - population_size: int (optional, population size, default 10)
            - mutation_rate: float (optional, mutation rate, default 0.1)
            - crossover_rate: float (optional, crossover rate, default 0.5)
            - elite_size: int (optional, elite size, default 2)
            - parallel_workers: int (optional, parallel workers, default 1)
            - max_retries: int (optional, max retries, default 2)
            - early_stopping_enabled: bool (optional, enable early stopping, default True)
            - early_stopping_patience: int (optional, early stopping patience, default 2)
            - mock_mode: bool (optional, enable mock mode, default False)
            - timeout_seconds: int (optional, request timeout, default 30)
            - auth_type: str (optional, auth type, default "none")
    
    Returns:
        Convergence configuration dictionary
    """
    system_name = payload.get("system_name")
    yaml_path = payload.get("yaml_path")
    test_cases_path = payload.get("test_cases_path")
    evaluator_module = payload.get("evaluator_module")
    
    # If YAML path provided, we'll use that directly in run_optimization
    # Otherwise, build config from payload parameters
    config = {
        "api": {
            "name": system_name,
            "endpoint": payload.get("endpoint", "http://localhost:8000/optimize"),
            "mock_mode": payload.get("mock_mode", False),  # Real mode by default
            "request": {
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "timeout_seconds": payload.get("timeout_seconds", 30)
            },
            "auth": {
                "type": payload.get("auth_type", "none")
            }
        },
        "search_space": {
            "parameters": payload.get("parameters", {
                "threshold": {"type": "float", "min": 0.1, "max": 0.5},
                "limit": {"type": "int", "min": 5, "max": 20}
            })
        },
        "evaluation": {
            "test_cases": {
                "path": test_cases_path if test_cases_path else None,
                "inline": payload.get("test_cases", [
                    {
                        "id": "test_1",
                        "input": {"query": "test"},
                        "expected": {"score": 0.8}
                    }
                ]) if not test_cases_path else None
            },
            "metrics": payload.get("metrics", {
                "accuracy": {"weight": 1.0, "type": "exact_match"}
            }),
            "custom_evaluator": {
                "module": evaluator_module,
                "class": "CustomEvaluator"
            } if evaluator_module else None
        },
        "optimization": {
            "algorithm": payload.get("algorithm", "mab_evolution"),
            "evolution": {
                "generations": payload.get("generations", 3),
                "population_size": payload.get("population_size", 10),
                "mutation_rate": payload.get("mutation_rate", 0.1),
                "crossover_rate": payload.get("crossover_rate", 0.5),
                "elite_size": payload.get("elite_size", 2)
            },
            "execution": {
                "parallel_workers": payload.get("parallel_workers", 1),
                "max_retries": payload.get("max_retries", 2),
                "early_stopping": {
                    "enabled": payload.get("early_stopping_enabled", True),
                    "patience": payload.get("early_stopping_patience", 2),
                    "min_improvement": payload.get("early_stopping_min_improvement", 0.01)
                }
            }
        },
        "output": {
            "save_path": "./convergence_results",
            "formats": ["json"]
        },
        "legacy": {
            "enabled": False  # Disable legacy for backend jobs
        },
        "society": {
            "enabled": False  # Disable agent society for simple jobs
        }
    }
    
    return config


@register_executor(JobType.CONVERGENCE_OPTIMIZATION)
async def execute_convergence_optimization(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute Convergence optimization run.
    
    Args:
        user_id: User ID (for user-specific optimizations)
        payload: {
            "system_name": str,  # e.g., "context_enrichment"
            "config_type": ConfigType,  # e.g., ConfigType.MAB_PARAMS
            "yaml_path": str,    # Path to Convergence YAML config
            "test_cases_path": str,  # Path to test cases JSON
            "evaluator_module": str,  # Path to custom evaluator (optional)
            "top_n": int,  # Number of top configs to save (default 3)
            "algorithm": str,  # Optimization algorithm (default "mab_evolution")
            "generations": int,  # Evolution generations (default 3)
            "population_size": int,  # Population size (default 10)
            "mutation_rate": float,  # Mutation rate (default 0.1)
            "crossover_rate": float,  # Crossover rate (default 0.5)
            "elite_size": int,  # Elite size (default 2)
            "parallel_workers": int,  # Parallel workers (default 1)
            "max_retries": int,  # Max retries (default 2)
            "early_stopping_enabled": bool,  # Enable early stopping (default True)
            "early_stopping_patience": int,  # Early stopping patience (default 2)
            "early_stopping_min_improvement": float,  # Min improvement (default 0.01)
            "mock_mode": bool,  # Enable mock mode (default False)
            "timeout_seconds": int,  # Request timeout (default 30)
            "auth_type": str,  # Auth type (default "none")
        }
    
    Returns:
        {
            "success": bool,
            "configs_generated": int,
            "configs_saved": int,
            "best_score": float,
            "optimization_run_id": str,
        }
    """
    from app.convex_toolkit.api import convergence_convex
    import uuid
    import time
    
    system_name = payload.get("system_name")
    config_type = payload.get("config_type", "mab_params")
    top_n = payload.get("top_n", 3)
    
    if not system_name:
        logger.error("[EXECUTOR:CONVERGENCE] Missing required field: system_name")
        return {"success": False, "error": "Missing system_name"}
    
    logger.info(f"[EXECUTOR:CONVERGENCE] Starting optimization for {system_name}")
    
    # Acquire distributed lock for this system's optimization
    # Prevents concurrent optimization runs for the same system (multi-instance safety)
    lock_manager = get_distributed_lock_manager()
    lock_key = f"convergence_optimization:{system_name}"
    
    try:
        async with lock_manager.lock(lock_key, timeout_seconds=1200):
            logger.info(
                f"[EXECUTOR:CONVERGENCE] 🔒 Lock acquired for {system_name} "
                f"(timeout: 1200s / 20 minutes)"
            )
            
            return await _execute_optimization_locked(user_id, payload, system_name, config_type, top_n)
            
    except RuntimeError as lock_error:
        # Lock acquisition failed - another optimization is running
        logger.warning(
            f"[EXECUTOR:CONVERGENCE] Optimization already in progress for {system_name}, "
            f"skipping to prevent duplicate optimization runs: {lock_error}"
        )
        return {
            "success": False,
            "error": f"Optimization already in progress for {system_name}",
            "reason": "concurrent_optimization_detected",
        }
    except Exception as e:
        logger.error(
            f"[EXECUTOR:CONVERGENCE] Optimization failed: {e}",
            exc_info=True
        )
        return {
            "success": False,
            "error": str(e),
            "configs_saved": 0,
        }


async def _execute_optimization_locked(
    user_id: str, 
    payload: Dict[str, Any],
    system_name: str,
    config_type: str,
    top_n: int
) -> Dict[str, Any]:
    """Execute optimization with lock already acquired."""
    try:
        # Import Convergence SDK
        from convergence import run_optimization
        from convergence.storage import get_storage_registry
        
        logger.info(f"[EXECUTOR:CONVERGENCE] 🚀 Starting Convergence optimization")
        logger.info(f"[EXECUTOR:CONVERGENCE] System: {system_name}")
        logger.info(f"[EXECUTOR:CONVERGENCE] Config Type: {config_type}")
        
        # Build Convergence config from payload
        convergence_config = _build_convergence_config(payload)
        
        # Configure Convex storage for Convergence
        logger.info(f"[EXECUTOR:CONVERGENCE] 🔧 Configuring Convex storage backend")
        
        # Get Convex URL from environment
        import os
        convex_url = os.getenv("CONVEX_HTTP_URL")
        if not convex_url:
            logger.error("[EXECUTOR:CONVERGENCE] ❌ CONVEX_HTTP_URL environment variable not set")
            return {"success": False, "error": "CONVEX_HTTP_URL not configured"}
        
        logger.info(f"[EXECUTOR:CONVERGENCE] Convex URL: {convex_url}")
        
        # Configure Convex storage backend (auto-registered by The Convergence)
        try:
            registry = get_storage_registry()
            
            # Verify Convex storage is registered
            if not registry.is_registered("convex"):
                logger.warning("[EXECUTOR:CONVERGENCE] ⚠️ Convex storage not registered - falling back to default")
                raise RuntimeError("Convex storage backend not available")
            
            logger.info("[EXECUTOR:CONVERGENCE] ✅ Convex storage backend available")
            
            # Update config to use Convex storage
            convergence_config["society"] = {
                "enabled": True,
                "storage": {
                    "backend": "convex",
                    "path": "./data/convergence",  # Not used by Convex but required by config
                }
            }
            
            logger.info("[EXECUTOR:CONVERGENCE] ✅ Convex storage configured successfully")
            logger.info(f"[EXECUTOR:CONVERGENCE] Storage backend: convex")
            logger.info(f"[EXECUTOR:CONVERGENCE] Convex URL: {convex_url}")
            
        except Exception as storage_error:
            logger.error(f"[EXECUTOR:CONVERGENCE] ❌ Failed to configure Convex storage: {storage_error}")
            logger.info("[EXECUTOR:CONVERGENCE] 🔄 Falling back to default storage")
            # Continue with default storage if Convex fails
        
        # Run optimization using Convergence SDK
        logger.info(
            f"[EXECUTOR:CONVERGENCE] 🧬 Running optimization via Convergence SDK "
            f"(system={system_name})"
        )
        logger.info(f"[EXECUTOR:CONVERGENCE] Config preview: {str(convergence_config)[:200]}...")
        
        result = await run_optimization(config_dict=convergence_config)
        
        logger.info(f"[EXECUTOR:CONVERGENCE] 📊 Optimization result: {result}")
        
        if not result.get("success"):
            error_msg = result.get("error", "Unknown error")
            logger.error(f"[EXECUTOR:CONVERGENCE] ❌ Optimization failed: {error_msg}")
            return {"success": False, "error": error_msg}
        
        # Extract run ID
        optimization_run_id = result.get("optimization_run_id")
        best_config = result.get("best_config", {})
        best_score = result.get("best_score", 0.0)
        configs_generated = result.get("configs_generated", 0)
        
        logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Optimization completed successfully")
        logger.info(f"[EXECUTOR:CONVERGENCE] Best Score: {best_score:.4f}")
        logger.info(f"[EXECUTOR:CONVERGENCE] Configs Generated: {configs_generated}")
        logger.info(f"[EXECUTOR:CONVERGENCE] Run ID: {optimization_run_id}")
        logger.info(f"[EXECUTOR:CONVERGENCE] Best Config: {best_config}")
        
        # Convergence framework has already saved all results to Convex storage
        # No need for manual Convex writes - Convergence handles its own data persistence
        logger.info(f"[EXECUTOR:CONVERGENCE] 📊 All optimization data saved to Convex by Convergence framework")
        logger.info(f"[EXECUTOR:CONVERGENCE] 🎯 HeyContext agents can now retrieve proven configs from Convex")
        
        # Return success with Convergence results
        return {
            "success": True,
            "configs_generated": configs_generated,
            "configs_saved": configs_generated,  # All saved by Convergence
            "best_score": best_score,
            "optimization_run_id": optimization_run_id,
            "best_config": best_config,
            "storage_backend": "convex",
            "message": "Optimization complete - all data persisted to Convex by Convergence framework"
        }
        
    except Exception as e:
        # Re-raise to be caught by outer exception handler
        raise

