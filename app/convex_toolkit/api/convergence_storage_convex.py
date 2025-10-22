"""
Convergence Storage Convex API - Storage for RL Data and Optimization Results

Toolkit for storing and retrieving:
- RL training data (episodes, trajectories, agent legacies)
- Optimization experiments (config testing results)
- Optimization runs (high-level run metadata)

Universal interface for The Convergence framework's storage layer.
"""

import logging
from typing import Dict, Any, List, Optional

from app.convex_toolkit.api.base import call_convex_api, format_api_response
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.models.convergence_storage import (
    RLTrainingData,
    OptimizationExperiment,
    OptimizationRun,
    BatchSaveRLResult,
    BatchSaveExperimentsResult,
    SystemOptimizationStats,
)

logger = logging.getLogger(__name__)


# ============================================================================
# RL TRAINING DATA API
# ============================================================================

async def save_rl_data(
    rl_key: str,
    rl_record_type: str,
    agent_id: str,
    episode_timestamp: float,
    rl_episode_data: Dict[str, Any],
    civilization_id: Optional[str] = None,
    station: Optional[str] = None,
    reward_score: Optional[float] = None,
    fitness_score: Optional[float] = None,
    success: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Save RL training data (episode, trajectory, legacy, or training run).
    
    Args:
        rl_key: Unique key (e.g., "episode:agent_123:station_web_001")
        rl_record_type: Type of record ("episode", "trajectory", "agent_legacy", "training_run")
        agent_id: Agent identifier
        episode_timestamp: When this episode occurred
        rl_episode_data: Complete episode data
        civilization_id: Multi-agent evolution group (optional)
        station: Station/environment identifier (optional)
        reward_score: RL reward score 0-1 (optional)
        fitness_score: Overall fitness score (optional)
        success: Did episode succeed? (optional)
    
    Returns:
        Dict with success flag and record ID
    """
    try:
        # Build data using Pydantic model for validation
        data = {
            "rl_key": rl_key,
            "rl_record_type": rl_record_type,
            "agent_id": agent_id,
            "episode_timestamp": episode_timestamp,
            "rl_episode_data": rl_episode_data,
            "civilization_id": civilization_id,
            "station": station,
            "reward_score": reward_score,
            "fitness_score": fitness_score,
            "success": success,
        }
        
        # Validate using Pydantic model
        rl_data = RLTrainingData(**data)
        
        # Convert to dict for API call
        args = rl_data.model_dump(exclude_none=True, by_alias=False)
        
        response = await call_convex_api(
            path="api/convergence/storage/rl-data",
            method="POST",
            args=args,
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="save_rl_data")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap RL data save response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to save RL data: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception saving RL data: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def batch_save_rl_data(
    records: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Batch save multiple RL records.
    
    Args:
        records: List of RL data dictionaries with all required fields
    
    Returns:
        Dict with success flag, record IDs, and count
    """
    try:
        response = await call_convex_api(
            path="api/convergence/storage/rl-data/batch",
            method="POST",
            args={"records": records},
            timeout=30
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="batch_save_rl_data")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap batch RL save response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to batch save RL data: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception batch saving RL data: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_rl_data_by_key(rl_key: str) -> Dict[str, Any]:
    """
    Get RL data by key.
    
    Args:
        rl_key: Unique RL key
    
    Returns:
        Dict with success flag and RL data
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/storage/rl-data/{rl_key}",
            method="GET",
            timeout=10
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_rl_data_by_key")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap RL data response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get RL data: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting RL data: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def query_rl_episodes_for_training(
    agent_id: str,
    record_type: Optional[str] = None,
    station: Optional[str] = None,
    min_reward_score: Optional[float] = None,
    limit: int = 100
) -> Dict[str, Any]:
    """
    Query RL episodes for training.
    
    Args:
        agent_id: Agent identifier
        record_type: Filter by type (optional)
        station: Filter by station (optional)
        min_reward_score: Minimum reward score (optional)
        limit: Maximum number of results
    
    Returns:
        Dict with success flag and episode data
    """
    try:
        params = {
            "agent_id": agent_id,
            "limit": limit,
        }
        if record_type:
            params["record_type"] = record_type
        if station:
            params["station"] = station
        if min_reward_score is not None:
            params["min_reward_score"] = min_reward_score
        
        response = await call_convex_api(
            path="api/convergence/storage/rl-data/query",
            method="GET",
            args=params,
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="query_rl_episodes_for_training")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data or [])
            else:
                logger.error(f"Failed to unwrap RL query response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to query RL episodes: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception querying RL episodes: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_top_rl_performers(
    agent_id: str,
    limit: int = 10
) -> Dict[str, Any]:
    """
    Get top RL performers for an agent.
    
    Args:
        agent_id: Agent identifier
        limit: Maximum number of results
    
    Returns:
        Dict with success flag and top performers
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/storage/rl-data/top-performers/{agent_id}",
            method="GET",
            args={"limit": limit},
            timeout=10
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_top_rl_performers")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data or [])
            else:
                logger.error(f"Failed to unwrap top performers response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get top RL performers: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting top RL performers: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


# ============================================================================
# OPTIMIZATION EXPERIMENT API
# ============================================================================

async def save_experiment(
    experiment_id: str,
    optimization_run_id: str,
    system_name: str,
    algorithm_name: str,
    test_case_id: str,
    tested_config: Dict[str, Any],
    experiment_score: float,
    test_passed: bool,
    experiment_timestamp: float,
    generation_number: Optional[int] = None,
    latency_ms: Optional[float] = None,
    cost_usd: Optional[float] = None,
    full_metrics: Optional[Dict[str, Any]] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Save optimization experiment result.
    
    Args:
        experiment_id: Unique experiment identifier
        optimization_run_id: Parent run identifier
        system_name: System being optimized
        algorithm_name: Algorithm used
        test_case_id: Test case identifier
        tested_config: Configuration tested
        experiment_score: Performance score (0-1)
        test_passed: Did test pass?
        experiment_timestamp: When experiment ran
        generation_number: Generation (for evolutionary algorithms)
        latency_ms: Performance timing
        cost_usd: API/compute cost
        full_metrics: Additional metrics
        session_id: Session identifier
    
    Returns:
        Dict with success flag and experiment ID
    """
    try:
        # Build data using Pydantic model for validation
        data = {
            "experiment_id": experiment_id,
            "optimization_run_id": optimization_run_id,
            "system_name": system_name,
            "algorithm_name": algorithm_name,
            "test_case_id": test_case_id,
            "tested_config": tested_config,
            "experiment_score": experiment_score,
            "test_passed": test_passed,
            "experiment_timestamp": experiment_timestamp,
            "generation_number": generation_number,
            "latency_ms": latency_ms,
            "cost_usd": cost_usd,
            "full_metrics": full_metrics,
            "session_id": session_id,
        }
        
        # Validate using Pydantic model
        experiment = OptimizationExperiment(**data)
        
        # Convert to dict for API call
        args = experiment.model_dump(exclude_none=True, by_alias=False)
        
        response = await call_convex_api(
            path="api/convergence/storage/experiments",
            method="POST",
            args=args,
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="save_experiment")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap experiment save response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to save experiment: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception saving experiment: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def batch_save_experiments(
    experiments: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Batch save multiple experiments.
    
    Args:
        experiments: List of experiment dictionaries with all required fields
    
    Returns:
        Dict with success flag, experiment IDs, and count
    """
    try:
        response = await call_convex_api(
            path="api/convergence/storage/experiments/batch",
            method="POST",
            args={"experiments": experiments},
            timeout=30
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="batch_save_experiments")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap batch experiments save response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to batch save experiments: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception batch saving experiments: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_experiments_for_run(
    optimization_run_id: str,
    limit: int = 1000
) -> Dict[str, Any]:
    """
    Get experiments for optimization run.
    
    Args:
        optimization_run_id: Run identifier
        limit: Maximum number of results
    
    Returns:
        Dict with success flag and experiments
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/storage/experiments/run/{optimization_run_id}",
            method="GET",
            args={"limit": limit},
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_experiments_for_run")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data or [])
            else:
                logger.error(f"Failed to unwrap experiments response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get experiments for run: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting experiments for run: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_experiments_by_system(
    system_name: str,
    min_score: Optional[float] = None,
    limit: int = 100
) -> Dict[str, Any]:
    """
    Get experiments by system.
    
    Args:
        system_name: System identifier
        min_score: Minimum score filter
        limit: Maximum number of results
    
    Returns:
        Dict with success flag and experiments
    """
    try:
        params = {"limit": limit}
        if min_score is not None:
            params["min_score"] = min_score
        
        response = await call_convex_api(
            path=f"api/convergence/storage/experiments/system/{system_name}",
            method="GET",
            args=params,
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_experiments_by_system")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data or [])
            else:
                logger.error(f"Failed to unwrap experiments response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get experiments by system: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting experiments by system: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_evolution_progress(
    optimization_run_id: str,
    generation: Optional[int] = None
) -> Dict[str, Any]:
    """
    Get evolution progress for a run.
    
    Args:
        optimization_run_id: Run identifier
        generation: Specific generation to query (optional)
    
    Returns:
        Dict with success flag and evolution data
    """
    try:
        params = {}
        if generation is not None:
            params["generation"] = generation
        
        response = await call_convex_api(
            path=f"api/convergence/storage/experiments/evolution/{optimization_run_id}",
            method="GET",
            args=params,
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_evolution_progress")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data or [])
            else:
                logger.error(f"Failed to unwrap evolution progress response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get evolution progress: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting evolution progress: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


# ============================================================================
# OPTIMIZATION RUN API
# ============================================================================

async def start_optimization_run(
    run_id: str,
    system_name: str,
    algorithm_name: str
) -> Dict[str, Any]:
    """
    Start optimization run.
    
    Args:
        run_id: Unique run identifier
        system_name: System being optimized
        algorithm_name: Algorithm being used
    
    Returns:
        Dict with success flag and run ID
    """
    try:
        response = await call_convex_api(
            path="api/convergence/storage/runs/start",
            method="POST",
            args={
                "run_id": run_id,
                "system_name": system_name,
                "algorithm_name": algorithm_name,
            },
            timeout=10
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="start_optimization_run")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap start run response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to start optimization run: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception starting optimization run: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def complete_optimization_run(
    run_id: str,
    winning_config_id: Optional[str] = None,
    winning_config_snapshot: Optional[Dict[str, Any]] = None,
    total_generations: Optional[int] = None,
    convergence_achieved: Optional[bool] = None
) -> Dict[str, Any]:
    """
    Complete optimization run.
    
    Args:
        run_id: Run identifier
        winning_config_id: Winner config ID (optional)
        winning_config_snapshot: Winner config snapshot (optional)
        total_generations: Total generations (optional)
        convergence_achieved: Did it converge? (optional)
    
    Returns:
        Dict with success flag and run ID
    """
    try:
        response = await call_convex_api(
            path="api/convergence/storage/runs/complete",
            method="POST",
            args={
                "run_id": run_id,
                "winning_config_id": winning_config_id,
                "winning_config_snapshot": winning_config_snapshot,
                "total_generations": total_generations,
                "convergence_achieved": convergence_achieved,
            },
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="complete_optimization_run")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap complete run response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to complete optimization run: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception completing optimization run: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_optimization_run(run_id: str) -> Dict[str, Any]:
    """
    Get optimization run by ID.
    
    Args:
        run_id: Run identifier
    
    Returns:
        Dict with success flag and run data
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/storage/runs/{run_id}",
            method="GET",
            timeout=10
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_optimization_run")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap run response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get optimization run: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting optimization run: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_runs_for_system(
    system_name: str,
    limit: int = 50
) -> Dict[str, Any]:
    """
    Get optimization runs for system.
    
    Args:
        system_name: System identifier
        limit: Maximum number of results
    
    Returns:
        Dict with success flag and runs
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/storage/runs/system/{system_name}",
            method="GET",
            args={"limit": limit},
            timeout=10
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_runs_for_system")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data or [])
            else:
                logger.error(f"Failed to unwrap runs response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get runs for system: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting runs for system: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_system_optimization_stats(system_name: str) -> Dict[str, Any]:
    """
    Get optimization stats for system.
    
    Args:
        system_name: System identifier
    
    Returns:
        Dict with success flag and stats
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/storage/stats/{system_name}",
            method="GET",
            timeout=10
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="get_system_optimization_stats")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap stats response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get system optimization stats: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting system optimization stats: {e}", exc_info=True)
        return format_api_response(False, error=str(e))

