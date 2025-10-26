"""
Convergence Convex API - Configuration Management

Toolkit for loading and saving Convergence-optimized configurations.
Universal interface for MAB parameters, tool workflows, and agent configs.

ORGANIZATION:
=============
1. PRESET CONFIGURATIONS - Preset templates (ConvergenceConvex class)
2. CURRENT CONFIG - User's active configuration
3. BEST CONFIG MANAGEMENT - Single best config per system type
4. OPTIMIZATION RUN HISTORY - All optimization run records
"""

import logging
import json
import hashlib
from typing import Dict, Any, List, Optional

from app.convex_toolkit.api.base import call_convex_api, format_api_response
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.models.convergence import (
    ConfigType,
    ConfigStatus,
    ConvergenceConfig,
    BatchSaveResult,
    PromoteResult,
    SystemStats,
)
from app.agents.shared_services.embedding_service import embedding_service, EmbeddingRequest

logger = logging.getLogger(__name__)


# ============================================================================
# SECTION 1: PRESET CONFIGURATIONS
# ============================================================================
# Functions for managing preset configuration templates

class ConvergenceConvex:
    """Convergence Convex API client for preset configurations"""
    
    async def get_preset_config(self, preset_id: str) -> Optional[Dict[str, Any]]:
        """Get preset configuration by preset_id."""
        try:
            response = await call_convex_api(
                f"api/convergence/preset-configs/{preset_id}",
                method="GET"
            )
            
            if response.get("success"):
                # The HTTP endpoint returns {success: true, data: preset}
                # call_convex_api wraps it as {success: True, data: {success: true, data: preset}}
                inner_response = response.get("data", {})
                if inner_response.get("success"):
                    return inner_response.get("data")
                else:
                    logger.error(f"HTTP endpoint error: {inner_response.get('error')}")
                    return None
            else:
                logger.error(f"Failed to get preset config {preset_id}: {response.get('error')}")
                return None
            
        except Exception as e:
            logger.error(f"Failed to get preset config {preset_id}: {e}")
            raise

    async def get_all_preset_configs(self) -> List[Dict[str, Any]]:
        """Get all available preset configurations."""
        try:
            response = await call_convex_api(
                "api/convergence/preset-configs",
                method="GET"
            )
            
            if response.get("success"):
                # The HTTP endpoint returns {success: true, data: [presets]}
                # call_convex_api wraps it as {success: True, data: {success: true, data: [presets]}}
                inner_response = response.get("data", {})
                if inner_response.get("success"):
                    return inner_response.get("data", [])
                else:
                    logger.error(f"HTTP endpoint error: {inner_response.get('error')}")
                    return []
            else:
                logger.error(f"Failed to get all preset configs: {response.get('error')}")
                return []
            
        except Exception as e:
            logger.error(f"Failed to get all preset configs: {e}")
            raise

    async def create_preset_config(
        self,
        preset_id: str,
        name: str,
        description: str,
        config: Dict[str, Any],
        test_cases: Dict[str, Any],
        evaluator_code: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Create a new preset configuration in Convex."""
        try:
            response = await call_convex_api(
                "api/convergence/preset-configs",
                method="POST",
                args={
                    "preset_id": preset_id,
                    "name": name,
                    "description": description,
                    "config": config,
                    "test_cases": test_cases,
                    "evaluator_code": evaluator_code,
                    "metadata": metadata or {}
                }
            )
            
            if response.get("success"):
                return response.get("data")
            else:
                logger.error(f"Failed to create preset config {preset_id}: {response.get('error')}")
                raise Exception(f"Failed to create preset config: {response.get('error')}")
            
        except Exception as e:
            logger.error(f"Failed to create preset config {preset_id}: {e}")
            raise

# ============================================================================
# SECTION 2: CURRENT CONFIG
# ============================================================================
# Managed within ConvergenceConvex class (get_current_config, set_current_config, etc.)

    async def set_current_config(
        self,
        user_id: str,
        config_id: str,
        preset_id: Optional[str],
        name: str,
        description: str,
        config: Dict[str, Any],
        test_cases: Dict[str, Any],
        evaluator_code: Optional[str],
        system_name: str,
        algorithm: str,
        status: str
    ) -> str:
        """Set the current config for a user (replaces any existing current config)."""
        try:
            response = await call_convex_api(
                "api/convergence/current-config",
                method="POST",
                args={
                    "user_id": user_id,
                    "config_id": config_id,
                    "preset_id": preset_id,
                    "name": name,
                    "description": description,
                    "config": config,
                    "test_cases": test_cases,
                    "evaluator_code": evaluator_code,
                    "system_name": system_name,
                    "algorithm": algorithm,
                    "status": status
                }
            )
            
            if response.get("success"):
                return response.get("data")
            else:
                logger.error(f"Failed to set current config for user {user_id}: {response.get('error')}")
                raise Exception(f"Failed to set current config: {response.get('error')}")
            
        except Exception as e:
            logger.error(f"Failed to set current config for user {user_id}: {e}")
            raise

    async def get_current_config(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get the current config for a user."""
        try:
            response = await call_convex_api(
                f"api/convergence/current-config/{user_id}",
                method="GET"
            )
            
            if response.get("success"):
                # Handle double-wrapping like other methods
                inner_response = response.get("data", {})
                if inner_response.get("success"):
                    return inner_response.get("data")
                else:
                    logger.error(f"HTTP endpoint error: {inner_response.get('error')}")
                    return None
            else:
                logger.error(f"Failed to get current config for user {user_id}: {response.get('error')}")
                return None
            
        except Exception as e:
            logger.error(f"Failed to get current config for user {user_id}: {e}")
            raise

    async def update_current_config_status(self, user_id: str, status: str) -> None:
        """Update the status of the current config."""
        try:
            response = await call_convex_api(
                "api/convergence/current-config/status",
                method="PATCH",
                args={
                    "user_id": user_id,
                    "status": status
                }
            )
            
            if not response.get("success"):
                logger.error(f"Failed to update current config status: {response.get('error')}")
                raise Exception(f"Failed to update current config status: {response.get('error')}")
            
        except Exception as e:
            logger.error(f"Failed to update current config status for user {user_id}: {e}")
            raise



# ============================================================================
# SECTION 3: BEST CONFIG MANAGEMENT
# ============================================================================
# Functions for managing the single best configuration per system type
# Follows Convergence SDK logic for comparing and updating best configs

async def compare_and_save_best_config(
    system_name: str,
    new_best_config: Dict[str, Any],
    new_best_score: float,
    optimization_run_id: str
) -> Dict[str, Any]:
    """
    Compare new best config with current best and save if better.
    
    This follows the Convergence SDK pattern from store.py _update_winners():
    - Compare scores (higher is better)
    - Track improvement amount
    - Only replace if new score is better
    
    Args:
        system_name: The optimization system (e.g., "reddit_agent", "openai")
        new_best_config: The best config from current run
        new_best_score: The best score from current run
        optimization_run_id: ID of the run that produced this config
        
    Returns:
        Dict with comparison result and action taken
    """
    try:
        # Get current best config from Convex via HTTP
        response = await call_convex_api(
            path=f"api/convergence/best-configs/{system_name}",
            method="GET",
            timeout=10
        )
        
        current_best = None
        if response.get("success"):
            inner_response = response.get("data", {})
            if inner_response.get("success"):
                current_best = inner_response.get("data")
        
        improvement = 0.0
        action = "unchanged"
        
        if not current_best:
            # No existing best config - save the new one
            logger.info(f"No existing best config for {system_name}, saving new config")
            improvement = new_best_score
            action = "saved_new"
            
            await call_convex_api(
                path="api/convergence/best-configs",
                method="POST",
                args={
                    "system_name": system_name,
                    "config_params": new_best_config,
                    "score": new_best_score,
                    "optimization_run_id": optimization_run_id,
                },
                timeout=15
            )
            
        elif new_best_score > current_best.get("score", 0):
            # New config is better - replace existing
            logger.info(f"New best config for {system_name}: {new_best_score:.4f} > {current_best.get('score', 0):.4f}")
            improvement = new_best_score - current_best.get("score", 0)
            action = "replaced"
            
            await call_convex_api(
                path="api/convergence/best-configs",
                method="POST",
                args={
                    "system_name": system_name,
                    "config_params": new_best_config,
                    "score": new_best_score,
                    "optimization_run_id": optimization_run_id,
                },
                timeout=15
            )
        else:
            # Current best is still better
            logger.info(f"Current best config for {system_name} is still optimal: {current_best.get('score', 0):.4f}")
            improvement = new_best_score - current_best.get("score", 0)
            action = "unchanged"
        
        return {
            "action": action,
            "improvement": improvement,
            "new_score": new_best_score,
            "previous_score": current_best.get("score", 0) if current_best else None,
            "system_name": system_name
        }
        
    except Exception as e:
        logger.error(f"Exception comparing and saving best config: {e}", exc_info=True)
        return {
            "action": "error",
            "improvement": 0.0,
            "new_score": new_best_score,
            "previous_score": None,
            "system_name": system_name,
            "error": str(e)
        }


# ============================================================================
# SECTION 4: OPTIMIZATION RUN HISTORY
# ============================================================================
# Functions for storing all optimization run records

async def save_optimization_run_history(
    system_name: str,
    optimization_run_id: str,
    best_config: Dict[str, Any],
    best_score: float,
    algorithm_used: str,
    configs_generated: int,
    started_at: int,
    completed_at: int
) -> Dict[str, Any]:
    """
    Save optimization run history to Convex.
    
    This tracks all runs for historical analysis and filtering by system type.
    
    Args:
        system_name: The optimization system (e.g., "reddit_agent", "openai")
        optimization_run_id: ID of the optimization run
        best_config: The best configuration from the run
        best_score: The best score from the run
        algorithm_used: The optimization algorithm used
        configs_generated: Number of configurations generated
        started_at: Start timestamp (Unix epoch)
        completed_at: Completion timestamp (Unix epoch)
    
    Returns:
        Dict with success flag
    """
    try:
        response = await call_convex_api(
            path="api/convergence/optimization-runs",
            method="POST",
            args={
                "run_id": optimization_run_id,
                "system_name": system_name,
                "algorithm": algorithm_used,
                "best_score": best_score,
                "best_config": best_config,
                "total_experiments": configs_generated,
                "started_at": started_at,
                "completed_at": completed_at,
            },
            timeout=15
        )
        
        if response.get("success"):
            return format_api_response(True, data=response.get("data"))
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to save optimization run history: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception saving optimization run history: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_all_best_configs() -> Dict[str, Any]:
    """
    Get all best configs (one per system type).
    
    Returns:
        Dict with success flag and list of best configs
    """
    try:
        response = await call_convex_api(
            path="api/convergence/best-configs",
            method="GET",
            timeout=10
        )
        
        if response.get("success"):
            inner_response = response.get("data", {})
            if inner_response.get("success"):
                return format_api_response(True, data=inner_response.get("data", []))
            else:
                return format_api_response(False, error=inner_response.get("error"))
        else:
            return format_api_response(False, error=response.get("error"))
            
    except Exception as e:
        logger.error(f"Exception getting all best configs: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_best_config(system_name: str) -> Dict[str, Any]:
    """
    Get best config for a specific system.
    
    Args:
        system_name: The optimization system identifier
    
    Returns:
        Dict with success flag and best config data
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/best-configs/{system_name}",
            method="GET",
            timeout=10
        )
        
        if response.get("success"):
            inner_response = response.get("data", {})
            if inner_response.get("success"):
                return format_api_response(True, data=inner_response.get("data"))
            else:
                return format_api_response(False, error=inner_response.get("error"))
        else:
            return format_api_response(False, error=response.get("error"))
            
    except Exception as e:
        logger.error(f"Exception getting best config for {system_name}: {e}", exc_info=True)
        return format_api_response(False, error=str(e))

