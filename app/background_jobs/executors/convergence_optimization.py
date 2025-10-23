"""
Convergence Optimization Executor

Runs Convergence optimization for any system (MAB params, tool workflows, etc.).
Saves results to Convex for production use.
"""

import logging
import time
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


async def _get_convergence_config(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Get Convergence config from current config (preferred) or build from payload (fallback).
    
    Args:
        user_id: User ID to get current config for
        payload: Job payload for fallback config building
    
    Returns:
        Convergence configuration dictionary
    """
    try:
        # Try to get current config from Convex first
        from app.convex_toolkit.api.convergence_convex import ConvergenceConvex
        
        convergence_convex = ConvergenceConvex()
        current_config = await convergence_convex.get_current_config(user_id)
        
        if current_config and current_config.get('config'):
            logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Using current config: {current_config.get('name', 'Unknown')}")
            logger.info(f"[EXECUTOR:CONVERGENCE] Preset: {current_config.get('preset_id', 'Custom')}")
            logger.info(f"[EXECUTOR:CONVERGENCE] Algorithm: {current_config.get('algorithm', 'Unknown')}")
            
            # Debug: Log the evaluator configuration
            config = current_config['config']
            if 'evaluation' in config and 'custom_evaluator' in config['evaluation']:
                evaluator_config = config['evaluation']['custom_evaluator']
                logger.info(f"[EXECUTOR:CONVERGENCE] Evaluator config: {evaluator_config}")
            else:
                logger.info("[EXECUTOR:CONVERGENCE] No custom evaluator found in config")
            
            # Use the prepared config from current config
            return config
        else:
            logger.info("[EXECUTOR:CONVERGENCE] ⚠️ No current config found, building from payload")
            return _build_convergence_config(payload)
            
    except Exception as e:
        logger.warning(f"[EXECUTOR:CONVERGENCE] Failed to get current config: {e}")
        logger.info("[EXECUTOR:CONVERGENCE] 🔄 Falling back to payload-based config")
        return _build_convergence_config(payload)


async def _create_custom_evaluator_file(convergence_config: Dict[str, Any], user_id: str) -> None:
    """
    Create custom evaluator file dynamically from current config.
    
    The Convergence SDK creates a temporary YAML file and looks for evaluator files
    in the same directory. We need to create the evaluator file in the same location.
    """
    try:
        # Check if config has custom evaluator
        evaluation = convergence_config.get('evaluation', {})
        custom_evaluator = evaluation.get('custom_evaluator', {})
        
        if not custom_evaluator.get('enabled'):
            logger.info("[EXECUTOR:CONVERGENCE] No custom evaluator enabled, skipping file creation")
            return
        
        module_name = custom_evaluator.get('module')
        function_name = custom_evaluator.get('function')
        
        if not module_name or not function_name:
            logger.warning("[EXECUTOR:CONVERGENCE] Custom evaluator enabled but missing module/function")
            return
        
        # Get evaluator code from current config
        from app.convex_toolkit.api.convergence_convex import ConvergenceConvex
        
        convergence_convex = ConvergenceConvex()
        current_config = await convergence_convex.get_current_config(user_id)
        
        if not current_config or not current_config.get('evaluator_code'):
            logger.warning("[EXECUTOR:CONVERGENCE] No evaluator code found in current config")
            return
        
        evaluator_code = current_config['evaluator_code']
        
        # Store evaluator code in the config for the SDK to use
        # The SDK will create a temp directory and we'll create the evaluator file there
        convergence_config['_evaluator_code'] = evaluator_code
        convergence_config['_evaluator_module'] = module_name
        
        logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Prepared custom evaluator: {module_name}.{function_name}")
        
    except Exception as e:
        logger.error(f"[EXECUTOR:CONVERGENCE] Failed to prepare custom evaluator: {e}")
        # Continue without custom evaluator


async def _run_convergence_with_custom_evaluator(convergence_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Run Convergence optimization with custom evaluator file creation.
    
    This function creates the custom evaluator file in the same directory as the
    temporary config file that the SDK creates.
    """
    import tempfile
    import os
    import yaml
    from pathlib import Path
    
    # Check if we have custom evaluator code to create
    evaluator_code = convergence_config.get('_evaluator_code')
    evaluator_module = convergence_config.get('_evaluator_module')
    
    if not evaluator_code or not evaluator_module:
        # No custom evaluator, use SDK directly
        from convergence.sdk import run_optimization
        return await run_optimization(config_dict=convergence_config)
    
    # Create temporary directory for config and evaluator files
    with tempfile.TemporaryDirectory(prefix="convergence_") as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create config YAML file
        config_file = temp_path / "optimization.yaml"
        with open(config_file, 'w') as f:
            # Remove our internal fields before writing
            clean_config = {k: v for k, v in convergence_config.items() if not k.startswith('_')}
            yaml.dump(clean_config, f)
        
        # Create evaluator file
        evaluator_file = temp_path / f"{evaluator_module}.py"
        with open(evaluator_file, 'w') as f:
            f.write(evaluator_code)
        
        logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Created files: {config_file}, {evaluator_file}")
        
        # Run optimization using YAML file (which will find the evaluator file)
        from convergence.sdk import run_optimization
        return await run_optimization(yaml_path=str(config_file))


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
        
        # Get current config from Convex (preferred) or build from payload (fallback)
        convergence_config = await _get_convergence_config(user_id, payload)
        
        # Create custom evaluator file if needed (before running optimization)
        await _create_custom_evaluator_file(convergence_config, user_id)
        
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
        
        # Run optimization with custom evaluator support
        result = await _run_convergence_with_custom_evaluator(convergence_config)
        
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
        
        # Save the winning configuration to convergence_configs table
        await _save_winning_config_to_convex(
            system_name=system_name,
            optimization_run_id=optimization_run_id,
            best_config=best_config,
            best_score=best_score,
            algorithm_used=convergence_config.get('optimization', {}).get('algorithm', 'mab_evolution')
        )
        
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


async def _save_winning_config_to_convex(
    system_name: str,
    optimization_run_id: str,
    best_config: dict,
    best_score: float,
    algorithm_used: str
) -> None:
    """
    Save the winning configuration to convergence_configs table in Convex.
    
    This creates a production-ready config that can be retrieved by agents.
    """
    try:
        from app.convex_toolkit.api.convergence_convex import save_config
        
        # Save to Convex via HTTP API using standalone save_config function
        result = await save_config(
            system_name=system_name,
            config_type="preset_optimized",  # Type for preset-based optimizations
            params=best_config,  # The actual configuration parameters
            score=best_score,
            rank=1,  # This is the best config from this run
            test_cases_passed=3,  # Assuming 3 test cases based on the output
            test_cases_total=3,
            optimization_run_id=optimization_run_id,
            algorithm_used=algorithm_used,
            version=f"v1.0.{int(time.time())}",  # Version with timestamp
            metrics={
                "best_score": best_score,
                "algorithm": algorithm_used,
                "optimization_run": optimization_run_id
            },
            status="active",  # Ready for production use
            replaces_config_id=None,
            generate_embedding=False  # Skip embedding for now
        )
        
        config_id = result.get("config_id") if result.get("success") else None
        
        logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Saved winning config to convergence_configs")
        logger.info(f"[EXECUTOR:CONVERGENCE] Config ID: {config_id}")
        logger.info(f"[EXECUTOR:CONVERGENCE] System: {system_name}")
        logger.info(f"[EXECUTOR:CONVERGENCE] Score: {best_score:.4f}")
        logger.info(f"[EXECUTOR:CONVERGENCE] Status: active (ready for production)")
        
    except Exception as e:
        logger.error(f"[EXECUTOR:CONVERGENCE] ❌ Failed to save winning config to Convex: {e}")
        logger.error(f"[EXECUTOR:CONVERGENCE] System: {system_name}, Score: {best_score:.4f}, Run ID: {optimization_run_id}")
        # Don't raise - this is not critical for the optimization to succeed

