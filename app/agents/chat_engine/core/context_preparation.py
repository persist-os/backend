"""
Context preparation for chat processing.

Handles Convergence strategy selection and context enrichment for chat agents.
"""

import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

from app.agents.shared.context_enrichment_service import context_enrichment_service

logger = logging.getLogger(__name__)


async def _select_enrichment_strategy_with_convergence(user_id: str, agent_type: str) -> Dict[str, Any]:
    """
    Select optimal enrichment strategy using Convergence SDK optimization.
    
    Args:
        user_id: User identifier
        agent_type: Type of agent (chat, widget, etc.)
        
    Returns:
        Strategy configuration dictionary
    """
    try:
        from convergence import run_optimization
        
        # Use Convergence SDK for strategy selection optimization
        result = await run_optimization(
            config_dict={
                "api": {
                    "name": "context_enrichment_strategy",
                    "endpoint": "internal_strategy_selection",
                    "mock_mode": False
                },
                "search_space": {
                    "parameters": {
                        "threshold": {"type": "continuous", "min": 0.1, "max": 0.8},
                        "limit": {"type": "discrete", "values": [3, 5, 8, 10]},
                        "strategy_type": {"type": "categorical", "values": ["balanced_mixed", "quality_focused", "quantity_focused"]}
                    }
                },
                "evaluation": {
                    "test_cases": {"inline": [{"input": {"user_id": user_id, "agent_type": agent_type}, "expected": {"quality": 0.8}}]},
                    "metrics": {"quality": {"weight": 1.0}}
                }
            }
        )
        
        if result["success"]:
            config = result["best_config"]
            return {
                "arm_id": config["strategy_type"],
                "decision_id": result.get("optimization_run_id"),
                "threshold": config["threshold"],
                "limit": config["limit"],
                "strategy_type": config["strategy_type"],
                "content_types": ["crystal", "note", "conversation", "shard", "stardust"]
            }
        else:
            logger.warning(f"[ContextPreparation] Convergence strategy selection failed: {result.get('error', 'Unknown error')}")
            return None
            
    except Exception as e:
        logger.error(f"[ContextPreparation] Convergence strategy selection error: {e}")
        return None


@dataclass
class ContextEnrichmentResult:
    """Result of context enrichment process."""
    user_info: str
    enrichment_result: Optional[Dict[str, Any]]
    enrichment_metadata: Optional[Dict[str, Any]]
    strategy: Optional[Dict[str, Any]]


async def enrich_chat_context(
    user_id: str,
    user_message: str,
    user_info: Optional[str] = None
) -> ContextEnrichmentResult:
    """
    Enrich context with MAB-selected strategy.
    
    Args:
        user_id: User identifier
        user_message: User's message content
        user_info: Optional existing user info
        
    Returns:
        ContextEnrichmentResult with enriched context and metadata
    """
    enrichment_result = None
    enrichment_metadata = None
    strategy = None
    
    try:
        # SELECT CONVERGENCE STRATEGY (Thompson Sampling)
        logger.info(f"[ContextPreparation] Starting Convergence strategy selection for user {user_id}")
        strategy = await _select_enrichment_strategy_with_convergence(user_id, "chat")
        
        logger.info(f"[ContextPreparation] Convergence strategy selection completed: {strategy.get('arm_id') if strategy else 'None'}")
        
        # Safety check: ensure strategy is valid
        if not strategy or not isinstance(strategy, dict):
            logger.warning(f"[ContextPreparation:Convergence] Invalid strategy returned, using fallback")
            strategy = {
                "arm_id": "balanced_mixed",
                "decision_id": None,
                "threshold": 0.35,
                "limit": 5,
                "content_types": ["crystal", "note", "conversation", "shard", "stardust"]
            }
        
        logger.debug(
            f"[ContextPreparation:Convergence] Strategy: {strategy.get('arm_id')} | "
            f"vec_limit: {strategy.get('limit')}"
        )
        
        # Use context enrichment service with Convergence-selected params
        enrichment_result_temp = await context_enrichment_service.enrich_context(
            user_id=user_id,
            user_message=user_message,
            use_vector_search=True,
            vector_search_limit=strategy.get("limit", 5),
            vector_search_threshold=strategy.get("threshold", 0.35),
            content_types=strategy.get("content_types", ["cognitive_field", "note", "conversation", "shard", "stardust"]),
            include_user_info=True
        )
        
        # Build complete context using centralized formatting
        if isinstance(enrichment_result_temp, dict):
            # Store full enrichment result for context tracking
            enrichment_result = enrichment_result_temp
            
            # Extract user_info from enrichment result
            if not user_info:
                user_info = enrichment_result.get("user_info", "")
            
            # Build metadata for MAB learning and context tracking
            enrichment_metadata = {
                "strategy": strategy,
                "crystals": enrichment_result.get("crystals", {}),
                "stardust": enrichment_result.get("stardust", {}),
                "suggestions": enrichment_result.get("suggestions", {}),
                "timestamp": int(enrichment_result.get("timestamp", 0)),
                "cognitive_fields": {
                    "count": len(enrichment_result.get("cognitive_field_results", []))
                }
            }
            
            logger.debug(
                f"[ContextPreparation] Enrichment complete - "
                f"crystals: {enrichment_metadata['crystals'].get('count', 0)}, "
                f"stardust: {enrichment_metadata['stardust'].get('count', 0)}, "
                f"suggestions: {enrichment_metadata['suggestions'].get('count', 0)}"
            )
        else:
            logger.warning("[ContextPreparation] Enrichment returned non-dict result")
            
    except Exception as e:
        logger.error(f"[ContextPreparation] Enrichment failed: {e}", exc_info=True)
        # Continue with fallback - don't fail the entire chat process
    
    return ContextEnrichmentResult(
        user_info=user_info or "",
        enrichment_result=enrichment_result,
        enrichment_metadata=enrichment_metadata,
        strategy=strategy
    )
