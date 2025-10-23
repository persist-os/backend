"""
Convergence Convex API - Configuration Management

Toolkit for loading and saving Convergence-optimized configurations.
Universal interface for MAB parameters, tool workflows, and agent configs.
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


def _generate_context_tag(params: Dict[str, Any]) -> str:
    """
    Generate hybrid context tag: deterministic hash + semantic label.
    
    Args:
        params: Configuration parameters
        
    Returns:
        Context tag string (e.g., "ctx_abc123_high_confidence")
    """
    # Deterministic hash from params
    param_str = json.dumps(params, sort_keys=True)
    param_hash = hashlib.md5(param_str.encode()).hexdigest()[:8]
    
    # Simple semantic label based on params
    semantic_label = "config"
    if isinstance(params, dict):
        if "threshold" in params:
            threshold = params.get("threshold", 0.0)
            if threshold >= 0.4:
                semantic_label = "high_confidence"
            elif threshold >= 0.3:
                semantic_label = "medium_confidence"
            else:
                semantic_label = "low_confidence"
        elif "tools" in params:
            # Tool workflow
            tools = params.get("tools", [])
            semantic_label = f"{len(tools)}_tools" if tools else "workflow"
    
    return f"ctx_{param_hash}_{semantic_label}"


async def get_top_configs(
    system_name: str,
    limit: int = 3,
    status: str = "active"
) -> Dict[str, Any]:
    """
    Get top N configs for a system (ranked by score).
    
    Args:
        system_name: System identifier (e.g., "context_enrichment")
        limit: Number of configs to return (default 3)
        status: Config status filter ("candidate", "active", "archived")
    
    Returns:
        Dict with success flag and configs data
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/configs/{system_name}",
            method="GET",
            args={"limit": limit, "status": status},
            timeout=10
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="get_top_configs")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data or [])
            else:
                logger.error(f"Failed to unwrap configs response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get configs for {system_name}: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting configs: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_config_by_rank(
    system_name: str,
    rank: int = 1,
    status: str = "active"
) -> Dict[str, Any]:
    """
    Get a specific config by rank.
    
    Args:
        system_name: System identifier
        rank: Config rank (1 = best)
        status: Config status filter
    
    Returns:
        Dict with success flag and config data
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/configs/{system_name}/rank/{rank}",
            method="GET",
            args={"status": status},
            timeout=10
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="get_config_by_rank")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap config response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get config rank {rank} for {system_name}: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting config by rank: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def get_system_stats(system_name: str) -> Dict[str, Any]:
    """
    Get statistics for a system's configs.
    
    Args:
        system_name: System identifier
    
    Returns:
        Dict with success flag and stats data
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/stats/{system_name}",
            method="GET",
            timeout=10
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="get_system_stats")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap stats response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to get stats for {system_name}: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception getting system stats: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def save_config(
    system_name: str,
    config_type: str,
    params: Dict[str, Any],
    score: float,
    rank: int,
    test_cases_passed: int,
    test_cases_total: int,
    optimization_run_id: str,
    algorithm_used: str,
    version: str,
    generation: Optional[int] = None,
    metrics: Optional[Dict[str, Any]] = None,
    status: str = "candidate",
    replaces_config_id: Optional[str] = None,
    generate_embedding: bool = True
) -> Dict[str, Any]:
    """
    Save a new Convergence config to Convex.
    
    Uses Pydantic model for type validation and schema alignment.
    
    Args:
        system_name: System identifier
        config_type: Type of config ("mab_params", "tool_workflow", etc.)
        params: The actual configuration parameters
        score: Performance score (0-1)
        rank: Rank among configs (1 = best)
        test_cases_passed: Number of test cases passed
        test_cases_total: Total test cases evaluated
        optimization_run_id: ID of the optimization run
        algorithm_used: Algorithm used ("mab_evolution", etc.)
        version: Config version
        generation: Generation number (for evolutionary algorithms)
        metrics: Detailed metrics breakdown
        status: Config status ("candidate", "active", "archived")
        replaces_config_id: ID of config being replaced
        generate_embedding: Whether to generate embedding for vector search
    
    Returns:
        Dict with success flag and config ID
    """
    try:
        # Build config using Pydantic model for validation
        config_data = {
            "system_name": system_name,
            "config_type": config_type,
            "params": params,
            "score": score,
            "rank": rank,
            "test_cases_passed": test_cases_passed,
            "test_cases_total": test_cases_total,
            "optimization_run_id": optimization_run_id,
            "algorithm_used": algorithm_used,
            "version": version,
            "generation": generation,
            "metrics": metrics,
            "status": status,
            "replaces_config_id": replaces_config_id,
        }
        
        # Generate embedding if requested
        if generate_embedding:
            try:
                # Generate context tag
                context_tag = _generate_context_tag(params)
                config_data["contextTag"] = context_tag
                
                # Generate embedding
                param_text = f"{system_name}: {json.dumps(params)}"
                embedding_result = await embedding_service.generate_embedding(
                    EmbeddingRequest(
                        text=param_text,
                        content_type="convergence_config",
                        content_id=context_tag
                    )
                )
                
                if embedding_result.success:
                    config_data["embedding"] = embedding_result.embedding
                    logger.info(f"Generated embedding for config: {context_tag}")
                else:
                    logger.warning(f"Failed to generate embedding: {embedding_result.error}")
            except Exception as e:
                logger.warning(f"Embedding generation failed, continuing without it: {e}")
        
        # Validate using Pydantic model
        config = ConvergenceConfig(**config_data)
        
        # Convert to dict for API call (exclude None values)
        args = config.model_dump(exclude_none=True, by_alias=False)
        
        response = await call_convex_api(
            path="api/convergence/configs",
            method="POST",
            args=args,
            timeout=15
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="save_config")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap save response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to save config for {system_name}: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception saving config: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def batch_save_configs(
    configs: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Batch save multiple configs (for optimization runs).
    
    Args:
        configs: List of config dictionaries with all required fields
    
    Returns:
        Dict with success flag, config IDs, and count
    """
    try:
        response = await call_convex_api(
            path="api/convergence/configs/batch",
            method="POST",
            args={"configs": configs},
            timeout=30
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="batch_save_configs")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap batch save response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to batch save configs: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception batch saving configs: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def update_config_status(
    config_id: str,
    status: str
) -> Dict[str, Any]:
    """
    Update a config's status.
    
    Args:
        config_id: Convex config ID
        status: New status ("candidate", "active", "archived")
    
    Returns:
        Dict with success flag
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/configs/{config_id}/status",
            method="PATCH",
            args={"status": status},
            timeout=10
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="update_config_status")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap update status response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to update config status: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception updating config status: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def record_config_usage(
    config_id: str,
    success: bool
) -> Dict[str, Any]:
    """
    Record usage of a config and track success rate.
    
    Args:
        config_id: Convex config ID
        success: Whether the config usage was successful
    
    Returns:
        Dict with success flag
    """
    try:
        response = await call_convex_api(
            path=f"api/convergence/configs/{config_id}/usage",
            method="POST",
            args={"success": success},
            timeout=10
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="record_config_usage")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap usage response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to record config usage: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception recording config usage: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


async def promote_configs(
    system_name: str,
    new_config_ids: List[str],
    promotion_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Promote new configs to active (archives old active configs).
    
    IDEMPOTENT: Safe to call multiple times with same promotion_id.
    
    Args:
        system_name: System identifier
        new_config_ids: List of config IDs to promote
        promotion_id: Optional idempotency key (auto-generated if not provided)
    
    Returns:
        Dict with success flag and counts (includes already_promoted flag)
    """
    import uuid
    
    # Generate promotion_id if not provided
    if not promotion_id:
        promotion_id = f"promo_{uuid.uuid4().hex[:12]}"
    
    try:
        response = await call_convex_api(
            path="api/convergence/configs/promote",
            method="POST",
            args={
                "system_name": system_name,
                "new_config_ids": new_config_ids,
                "promotion_id": promotion_id,
            },
            timeout=15
        )
        
        if response.get("success"):
            # Use response handler to properly unwrap the data
            unwrapped = unwrap_convex_response(response, context="promote_configs")
            if unwrapped.success:
                # Log if this was an idempotent call
                if unwrapped.data and unwrapped.data.get("already_promoted"):
                    logger.info(
                        f"[CONVERGENCE] Promotion {promotion_id} already executed for {system_name} "
                        f"(idempotent - skipped duplicate)"
                    )
                
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap promote response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to promote configs for {system_name}: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception promoting configs: {e}", exc_info=True)
        return format_api_response(False, error=str(e))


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


async def search_configs_by_context(
    system_name: str,
    context_query: str,
    limit: int = 5
) -> Dict[str, Any]:
    """
    Search configs by context.
    
    Currently returns top configs by rank. Vector similarity search
    will be implemented when Convex vector search API is integrated.
    
    Args:
        system_name: System identifier
        context_query: Context query text (currently unused, ready for future vector search)
        limit: Number of results to return
    
    Returns:
        Dict with success flag and matching configs
    """
    try:
        # For now, just return top configs by rank
        # Vector search will be added once Convex vector search API is integrated
        response = await call_convex_api(
            path="api/convergence/configs/search-by-embedding",
            method="POST",
            args={
                "system_name": system_name,
                "contextTag": context_query,  # Use context_query as contextTag for filtering
                "limit": limit
            },
            timeout=15
        )
        
        if response.get("success"):
            unwrapped = unwrap_convex_response(response, context="search_configs_by_context")
            if unwrapped.success:
                return format_api_response(True, data=unwrapped.data)
            else:
                logger.error(f"Failed to unwrap search response: {unwrapped.error}")
                return format_api_response(False, error=unwrapped.error)
        else:
            error_msg = response.get("error", "Unknown error")
            logger.error(f"Failed to search configs for {system_name}: {error_msg}")
            return format_api_response(False, error=error_msg)
            
    except Exception as e:
        logger.error(f"Exception searching configs by context: {e}", exc_info=True)
        return format_api_response(False, error=str(e))

