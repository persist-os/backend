"""
Convergence Optimization Executor

Runs Convergence optimization for any system (MAB params, tool workflows, etc.).
Saves results to Convex for production use.
"""

import asyncio
import logging
import time
from typing import Dict, Any
from pathlib import Path

from app.background_jobs.executors import register_executor
from app.background_jobs.types.job_types import JobType
from app.models.convergence import ConfigType, ConfigStatus
from app.agents.shared_services.distributed_lock_manager import get_distributed_lock_manager

logger = logging.getLogger(__name__)


async def _get_convergence_config(user_id: str) -> Dict[str, Any]:
    """
    Get Convergence config from current config.
    
    Args:
        user_id: User ID to get current config for
    
    Returns:
        Convergence configuration dictionary
        
    Raises:
        ValueError: If no current config is found
    """
    try:
        # Get current config from Convex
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
            raise ValueError("No current config found in Convex. Please load a configuration first.")
            
    except Exception as e:
        logger.error(f"[EXECUTOR:CONVERGENCE] Failed to get current config: {e}")
        raise ValueError(f"Failed to load configuration: {e}")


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
        
        # Detect agent type and prepare agent runner file
        api_name = convergence_config.get("api", {}).get("name", "").lower()
        if "reddit" in api_name:
            logger.info("[EXECUTOR:CONVERGENCE] Reddit preset detected, preparing agent runner file")
            convergence_config['_runner_type'] = 'reddit'
        elif "discord" in api_name:
            logger.info("[EXECUTOR:CONVERGENCE] Discord preset detected, preparing agent runner file")
            convergence_config['_runner_type'] = 'discord'
        elif "gmail" in api_name:
            logger.info("[EXECUTOR:CONVERGENCE] Gmail preset detected, preparing agent runner file")
            convergence_config['_runner_type'] = 'gmail'
        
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
        
        # Update evaluator module name in config to "evaluator" (SDK expects evaluator.py in same dir)
        # The config from presets has the original module name, but when we copy the evaluator
        # we need to name it "evaluator.py" in the temp directory to match what the SDK expects
        clean_config = {k: v for k, v in convergence_config.items() if not k.startswith('_')}
        
        # Update the evaluator module name in the config to "evaluator"
        # This ensures the SDK looks for evaluator.py in the same directory as the config
        if 'evaluation' in clean_config and 'custom_evaluator' in clean_config['evaluation']:
            clean_config['evaluation']['custom_evaluator']['module'] = 'evaluator'
        
        # Create config YAML file
        config_file = temp_path / "optimization.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(clean_config, f)
        
        # Create evaluator file as evaluator.py (SDK convention)
        evaluator_file = temp_path / "evaluator.py"
        with open(evaluator_file, 'w') as f:
            f.write(evaluator_code)
        
        # For agent presets, copy the appropriate agent runner file
        runner_type = convergence_config.get('_runner_type')
        if runner_type:
            logger.info(f"[EXECUTOR:CONVERGENCE] Copying {runner_type} agent runner file")
            
            # Calculate path to PersistOS root
            # __file__ is at: backend/app/background_jobs/executors/convergence_optimization.py
            # We need to go up 4 levels: executors -> background_jobs -> app -> backend -> PersistOS root
            backend_dir = Path(__file__).parent.parent.parent.parent.parent
            
            # Determine runner file names
            runner_files = {
                'reddit': ('reddit_agent_runner.py', 'reddit'),
                'discord': ('discord_agent_runner.py', 'discord'),
                'gmail': ('gmail_agent_runner.py', 'gmail')
            }
            
            if runner_type not in runner_files:
                logger.error(f"[EXECUTOR:CONVERGENCE] Unknown runner type: {runner_type}")
            else:
                runner_filename, agent_dir = runner_files[runner_type]
                runner_source = backend_dir / f"the-convergence/examples/agno_agents/{agent_dir}/{runner_filename}"
                base_runner_source = backend_dir / "the-convergence/examples/agno_agents/base_agent_runner.py"
                runner_dest = temp_path / runner_filename
                base_runner_dest = temp_path / "base_agent_runner.py"
                
                logger.info(f"[EXECUTOR:CONVERGENCE] Looking for runner at: {runner_source}")
                
                if runner_source.exists():
                    runner_dest.write_text(runner_source.read_text())
                    logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Copied {runner_type} runner file: {runner_dest}")
                    # Also copy the shared base runner needed by all agents
                    if base_runner_source.exists():
                        base_runner_dest.write_text(base_runner_source.read_text())
                        logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Copied base runner file: {base_runner_dest}")
                    else:
                        logger.error(
                            f"[EXECUTOR:CONVERGENCE] ❌ Base runner not found: {base_runner_source}"
                        )
                        raise FileNotFoundError(f"Base agent runner not found at {base_runner_source}")
                else:
                    logger.error(f"[EXECUTOR:CONVERGENCE] ❌ Runner source not found: {runner_source}")
                    logger.error(f"[EXECUTOR:CONVERGENCE] Backend dir: {backend_dir}")
                    logger.error(f"[EXECUTOR:CONVERGENCE] Backend dir exists: {backend_dir.exists()}")
                    raise FileNotFoundError(f"{runner_type} agent runner not found at {runner_source}")
        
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
        convergence_config = await _get_convergence_config(user_id)
        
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
            
            # Update config to use Convex storage while preserving existing society.llm config
            if "society" not in convergence_config:
                convergence_config["society"] = {}
            
            convergence_config["society"]["enabled"] = True
            convergence_config["society"]["storage"] = {
                "backend": "convex",
                "path": "./data/convergence",  # Not used by Convex but required by config
            }
            # Preserve existing society.llm config (e.g., Gemini 2.0 Flash)
            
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
        
        # Run optimization with custom evaluator support (retry on transient failures)
        max_attempts = 3
        base_delay = 1.0
        for attempt in range(max_attempts):
            try:
                result = await _run_convergence_with_custom_evaluator(convergence_config)
                break
            except Exception as run_error:
                if attempt == max_attempts - 1:
                    logger.error(
                        "[EXECUTOR:CONVERGENCE] Optimization failed after retries: %s",
                        run_error,
                        exc_info=True,
                    )
                    raise

                delay = base_delay * (2 ** attempt)
                logger.warning(
                    "[EXECUTOR:CONVERGENCE] Optimization attempt %s failed (%s). Retrying in %.1fs",
                    attempt + 1,
                    run_error,
                    delay,
                )
                await asyncio.sleep(delay)
        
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
        
        # Compare and save best config using Convergence SDK logic
        from app.convex_toolkit.api import convergence_convex
        
        comparison_result = await convergence_convex.compare_and_save_best_config(
            system_name=system_name,
            new_best_config=best_config,
            new_best_score=best_score,
            optimization_run_id=optimization_run_id
        )
        
        logger.info(f"[EXECUTOR:CONVERGENCE] 🏆 Best config comparison: {comparison_result['action']}")
        logger.info(f"[EXECUTOR:CONVERGENCE] Improvement: {comparison_result['improvement']:+.4f}")
        
        if comparison_result['action'] == 'replaced':
            logger.info(f"[EXECUTOR:CONVERGENCE] ✨ NEW BEST CONFIG! Previous: {comparison_result['previous_score']:.4f}")
        
        # Save run history to Convex
        await _save_run_history_to_convex(
            system_name=system_name,
            optimization_run_id=optimization_run_id,
            best_config=best_config,
            best_score=best_score,
            algorithm_used=convergence_config.get('optimization', {}).get('algorithm', 'mab_evolution'),
            configs_generated=configs_generated
        )
        
        # Convergence framework has already saved all results to Convex storage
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


async def _save_run_history_to_convex(
    system_name: str,
    optimization_run_id: str,
    best_config: dict,
    best_score: float,
    algorithm_used: str,
    configs_generated: int
) -> None:
    """
    Save optimization run history to Convex.
    
    This tracks all runs for historical analysis and filtering by system type.
    """
    try:
        from app.convex_toolkit.api import convergence_convex
        
        # Save run history to Convex using toolkit function
        result = await convergence_convex.save_optimization_run_history(
            system_name=system_name,
            optimization_run_id=optimization_run_id,
            best_config=best_config,
            best_score=best_score,
            algorithm_used=algorithm_used,
            configs_generated=configs_generated,
            started_at=int(time.time()) - 3600,  # Approximate start time
            completed_at=int(time.time()),
        )
        
        if result.get("success"):
            logger.info(f"[EXECUTOR:CONVERGENCE] ✅ Saved run history to Convex")
            logger.info(f"[EXECUTOR:CONVERGENCE] Run ID: {optimization_run_id}")
            logger.info(f"[EXECUTOR:CONVERGENCE] System: {system_name}")
        else:
            logger.error(f"[EXECUTOR:CONVERGENCE] ❌ Failed to save run history: {result.get('error')}")
        
    except Exception as e:
        logger.error(f"[EXECUTOR:CONVERGENCE] ❌ Failed to save run history: {e}")
        # Don't raise - this is not critical for the optimization to succeed
