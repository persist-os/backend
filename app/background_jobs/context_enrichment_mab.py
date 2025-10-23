"""
Context Enrichment MAB Controller - Multi-Armed Bandit for optimal context strategies.

Uses Thompson Sampling to learn which context enrichment strategies work best per user.
Each arm represents a different strategy (threshold, limit, content_types).

Reuses existing MAB infrastructure from intelligence trigger system.
"""

import logging
import asyncio
from typing import Dict, Any, List, Optional
import numpy as np
import time
import random
from app.services.context_cache_service import context_cache_service

logger = logging.getLogger(__name__)


# ===== CONTEXT STRATEGY ARM DEFINITIONS =====
# Two-pronged search strategy:
# 1. Vector search for: crystals, notes, conversations (semantic similarity)
# 2. Convex search for: shards (keyword/dimension/tag matching)
# Each arm can customize both strategies independently

CONTEXT_STRATEGY_ARMS = [
    {
        "arm_id": "high_conf_only",
        "arm_name": "High Confidence Only (filtered quality)",
        "params": {
            "threshold": 0.4,
            "limit": 10,
            "content_types": ["crystal", "note"],
            "shard_params": {
                "limit": 12,
                "dimensions": None,  # No dimension filter - let search find relevant ones
                "min_confidence": "high",  # Quality filter
                "keywords": None,
                "tags": None
            }
        },
        "description": "High-confidence shards only, any dimension"
    },
    {
        "arm_id": "medium_conf_broad",
        "arm_name": "Medium Confidence Broad (more quantity)",
        "params": {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 20,
                "dimensions": None,
                "min_confidence": "medium",
                "keywords": None,
                "tags": None
            }
        },
        "description": "Medium confidence with higher quantity"
    },
    {
        "arm_id": "all_conf_massive",
        "arm_name": "All Confidence Massive (cast wide net)",
        "params": {
            "threshold": 0.25,
            "limit": 15,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 25,
                "dimensions": None,
                "min_confidence": None,  # No confidence filter
                "keywords": None,
                "tags": None
            }
        },
        "description": "Maximum context, all confidence levels"
    },
    {
        "arm_id": "recent_unfiltered",
        "arm_name": "Recent Unfiltered (pure recency)",
        "params": {
            "threshold": 0.3,
            "limit": 10,
            "content_types": ["crystal", "note"],
            "shard_params": {
                "limit": 15,
                "dimensions": None,  # Recent shards across all dimensions
                "min_confidence": None,
                "keywords": None,
                "tags": None
            }
        },
        "description": "Most recent shards regardless of confidence"
    },
    {
        "arm_id": "vector_heavy_minimal_shards",
        "arm_name": "Vector-Heavy + Minimal Shards",
        "params": {
            "threshold": 0.3,
            "limit": 15,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 5,
                "dimensions": None,
                "min_confidence": "high",
                "keywords": None,
                "tags": None
            }
        },
        "description": "Prioritize vector search, supplement with few high-quality shards"
    },
    {
        "arm_id": "shard_heavy_minimal_vector",
        "arm_name": "Shard-Heavy + Minimal Vector",
        "params": {
            "threshold": 0.5,
            "limit": 5,
            "content_types": ["crystal"],
            "shard_params": {
                "limit": 20,
                "dimensions": None,
                "min_confidence": "medium",
                "keywords": None,
                "tags": None
            }
        },
        "description": "Prioritize shard search, minimal vector context"
    },
    {
        "arm_id": "balanced_quality",
        "arm_name": "Balanced Quality (10 vector + 10 high shards)",
        "params": {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["crystal", "note"],
            "shard_params": {
                "limit": 10,
                "dimensions": None,
                "min_confidence": "high",
                "keywords": None,
                "tags": None
            }
        },
        "description": "Equal balance of vector and high-quality shards"
    },
    {
        "arm_id": "conversation_rich",
        "arm_name": "Conversation-Rich Context",
        "params": {
            "threshold": 0.3,
            "limit": 12,
            "content_types": ["conversation", "note"],
            "shard_params": {
                "limit": 12,
                "dimensions": None,
                "min_confidence": "medium",
                "keywords": None,
                "tags": None
            }
        },
        "description": "Focus on conversation history plus medium-confidence shards"
    },
    {
        "arm_id": "minimalist_precise",
        "arm_name": "Minimalist Precise (less is more)",
        "params": {
            "threshold": 0.5,
            "limit": 5,
            "content_types": ["crystal"],
            "shard_params": {
                "limit": 5,
                "dimensions": None,
                "min_confidence": "high",
                "keywords": None,
                "tags": None
            }
        },
        "description": "Minimal context, maximum precision"
    },
    {
        "arm_id": "vector_only_control",
        "arm_name": "Vector-Only Control (NO shards)",
        "params": {
            "threshold": 0.35,
            "limit": 12,
            "content_types": ["crystal", "note"],
            "shard_params": {
                "limit": 0,  # NO shard search
                "dimensions": None,
                "min_confidence": None,
                "keywords": None,
                "tags": None
            }
        },
        "description": "Control: vector search only, no shard enrichment"
    },
]


async def load_enrichment_arms() -> List[Dict[str, Any]]:
    """
    Load context enrichment arms from Convergence ONLY.
    
    NEVER uses hardcoded fallback - forces convergence optimization to run.
    This ensures the MAB always learns from real optimized configs.
    
    Returns:
        List of arm configs from Convergence (empty if none exist)
    """
    from app.agents.shared_services.convergence_service import convergence_service
    
    try:
        # Load top 3 Convergence-optimized configs as arms
        convergence_arms = await convergence_service.load_top_configs(
            system_name="context_enrichment",
            limit=3
        )
        
        if convergence_arms:
            logger.info(
                f"[ContextMAB] Loaded {len(convergence_arms)} Convergence-optimized arms"
            )
            
            # Convert Convergence params to proper MAB arm format
            arms = []
            for i, params in enumerate(convergence_arms):
                arms.append({
                    "arm_id": f"convergence_optimized_{i+1}",
                    "arm_name": f"Convergence Optimized #{i+1}",
                    "params": params,  # Use params directly - Convergence should generate MAB format
                    "description": f"Optimized by Convergence framework"
                })
            
            return arms
        else:
            logger.warning("[ContextMAB] No Convergence configs found - system needs optimization")
            logger.info("[ContextMAB] Triggering convergence optimization to generate initial configs")
            
            # Trigger convergence optimization to generate initial configs
            await _trigger_initial_convergence_optimization()
            
            # Return empty list - system will use default behavior until optimization completes
            return []
            
    except Exception as e:
        logger.error(f"[ContextMAB] Error loading Convergence arms: {e}", exc_info=True)
        logger.warning("[ContextMAB] System needs convergence optimization")
        
        # Trigger convergence optimization even on error
        await _trigger_initial_convergence_optimization()
        
        # Return empty list - no hardcoded fallback
        return []


async def _trigger_initial_convergence_optimization():
    """
    Trigger convergence optimization to generate initial configs for context enrichment.
    
    This ensures the system always has optimized configs to learn from.
    """
    try:
        from app.background_jobs.job_triggers import trigger_convergence_optimization
        
        logger.info("[ContextMAB] Triggering initial convergence optimization for context_enrichment")
        
        job_id = await trigger_convergence_optimization(
            user_id="system_init",  # System-level optimization
            system_name="context_enrichment",
            config_type="mab_params",
            generations=5,  # More generations for initial optimization
            population_size=20,  # Larger population for better exploration
            top_n=5,  # Generate more configs initially
            mock_mode=False,  # Real optimization
            algorithm="mab_evolution"
        )
        
        if job_id:
            logger.info(f"[ContextMAB] Initial convergence optimization triggered: {job_id}")
        else:
            logger.error("[ContextMAB] Failed to trigger initial convergence optimization")
            
    except Exception as e:
        logger.error(f"[ContextMAB] Error triggering initial optimization: {e}", exc_info=True)


async def _select_enrichment_strategy_uncached(
    user_id: str,
    agent_type: str = "chat"
) -> Dict[str, Any]:
    """
    Internal function: Thompson Sampling strategy selection (uncached).
    
    Use select_enrichment_strategy() instead for cached version.
    """
    from app.convex_toolkit.api.context_enrichment_convex import (
        get_user_arms,
        initialize_user_arms,
        create_decision_record
    )
    
    try:
        # Get user's arms for this agent type
        arms = await get_user_arms(user_id, agent_type)
        
        if not arms:
            # Load arms (Convergence-optimized if available, triggers optimization if none)
            logger.info(f"[ContextMAB] Initializing arms for user {user_id}, agent {agent_type}")
            arms_to_initialize = await load_enrichment_arms()
            
            if arms_to_initialize:
                # We have convergence-optimized arms
                await initialize_user_arms(user_id, agent_type, arms_to_initialize)
                arms = await get_user_arms(user_id, agent_type)
            else:
                # No convergence configs yet - use minimal default until optimization completes
                logger.warning(f"[ContextMAB] No convergence configs available for user {user_id}")
                logger.info("[ContextMAB] Using minimal default strategy until optimization completes")
                
                # Return minimal default strategy (no MAB learning until convergence completes)
                return {
                    "arm_id": "default_minimal",
                    "decision_id": None,  # No decision tracking until convergence completes
                    "threshold": 0.5,
                    "limit": 5,
                    "content_types": ["crystal"],
                    "shard_params": {
                        "limit": 5,
                        "dimensions": None,
                        "min_confidence": "high",
                        "keywords": None,
                        "tags": None
                    }
                }
        
        # Thompson Sampling: Sample from each arm's Beta distribution
        sampled_arms = []
        for arm in arms:
            sampled_value = np.random.beta(arm["alpha"], arm["beta"])
            sampled_arms.append({
                "arm_id": arm["armId"],
                "arm_name": arm["armName"],
                "alpha": arm["alpha"],
                "beta": arm["beta"],
                "sampled_value": sampled_value,
                "strategy_params": arm["strategy_params"]
            })
        
        # Select arm with highest sampled value
        selected_arm = max(sampled_arms, key=lambda a: a["sampled_value"])
        arm_id = selected_arm["arm_id"]
        strategy_params = selected_arm["strategy_params"]
        
        logger.info(
            f"[ContextMAB] Selected arm: {arm_id} | "
            f"user: {user_id} | agent: {agent_type} | "
            f"sampled_value: {selected_arm['sampled_value']:.3f}"
        )
        
        # Create decision record in Convex (async - no blocking)
        decision_id = await create_decision_record(
            user_id=user_id,
            agent_type=agent_type,
            arm_pulled=arm_id,
            strategy_used=strategy_params,
            arms_state=[{
                "armId": a["arm_id"],
                "armName": a["arm_name"],
                "alpha": a["alpha"],
                "beta": a["beta"],
                "sampled_value": a["sampled_value"]
            } for a in sampled_arms]
        )
        
        logger.info(
            f"[ContextMAB:DEBUG] Decision record created | "
            f"decision_id: {decision_id} | user: {user_id} | arm: {arm_id} | agent: {agent_type}"
        )
        
        return {
            "arm_id": arm_id,
            "decision_id": decision_id,
            "threshold": strategy_params.get("threshold"),
            "limit": strategy_params.get("limit"),
            "content_types": strategy_params.get("content_types"),
            "shard_params": strategy_params.get("shard_params")
        }
        
    except Exception as e:
        logger.error(f"[ContextMAB] Error selecting strategy: {str(e)}", exc_info=True)
        # Fallback to balanced strategy
        return {
            "arm_id": "balanced_mixed",
            "decision_id": None,
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 12,
                "dimensions": None,
                "min_confidence": "medium"
            }
        }


async def record_enrichment_outcome(
    user_id: str,
    agent_type: str,
    decision_id: str,
    conversation_id: str,
    message_index: int
):
    """
    Compute reward and update MAB arm after user responds.
    
    This is called as a background job 5 minutes after assistant message.
    
    Reward calculation:
    - 60% from engagement score (cheap, pattern-based)
    - 40% from LLM grading (expensive, 10% sample only)
    
    Args:
        user_id: User ID
        agent_type: Agent type
        decision_id: Convex decision record ID
        conversation_id: Convex conversation ID
        message_index: Index of assistant message
    """
    from app.convex_toolkit.api.context_enrichment_convex import update_arm_performance
    from app.agents.shared.context_enrichment_service import compute_engagement_score
    from app.agents.chat_engine.context.context_grader import context_grader
    from app.convex_toolkit.api.chat_convex import get_conversation_by_id
    
    try:
        # Always compute engagement score (cheap)
        engagement_score = await compute_engagement_score(
            user_id=user_id,
            conversation_id=conversation_id,
            assistant_message_index=message_index
        )
        
        logger.info(
            f"[ContextMAB:Reward] Engagement score: {engagement_score:.3f} | "
            f"user: {user_id} | conversation: {conversation_id}"
        )
        
        # 10% sample: Add LLM grading for higher quality signal
        grading_score = None
        if random.random() < 0.1:
            try:
                # Get conversation and enrichment metadata
                conversation_result = await get_conversation_by_id(user_id, conversation_id)
                if conversation_result.get("success"):
                    conversation = conversation_result.get("conversation", {})
                    messages = conversation.get("messages", [])
                    
                    if message_index < len(messages):
                        assistant_msg = messages[message_index]
                        enrichment_metadata = assistant_msg.get("enrichment_metadata")
                        
                        # Get user message before assistant response
                        if message_index > 0 and enrichment_metadata:
                            user_msg = messages[message_index - 1]
                            user_query = user_msg.get("content", "")
                            
                            # Grade context relevance with LLM
                            vector_results = enrichment_metadata.get("vector_search_results", [])
                            if vector_results:
                                grading_result = await context_grader.grade_context_relevance(
                                    query=user_query,
                                    vector_results=vector_results
                                )
                                grading_score = grading_result["grading_summary"]["confidence_score"]
                                
                                logger.info(
                                    f"[ContextMAB:Reward] LLM grading score: {grading_score:.3f} | "
                                    f"user: {user_id}"
                                )
            except Exception as e:
                logger.warning(f"[ContextMAB:Reward] LLM grading failed: {str(e)}")
                grading_score = None
        
        # Compute final reward
        if grading_score is not None:
            # Use both signals (10% of cases)
            final_reward = 0.6 * engagement_score + 0.4 * grading_score
        else:
            # Use only engagement score (90% of cases)
            final_reward = engagement_score
        
        logger.info(
            f"[ContextMAB:Reward] Final reward: {final_reward:.3f} | "
            f"engagement: {engagement_score:.3f} | "
            f"grading: {grading_score if grading_score else 'N/A'} | "
            f"user: {user_id}"
        )
        
        # Update arm's Beta distribution in Convex
        await update_arm_performance(
            user_id=user_id,
            agent_type=agent_type,
            decision_id=decision_id,
            engagement_score=engagement_score,
            grading_score=grading_score,
            final_reward=final_reward
        )
        
        logger.info(f"[ContextMAB:Reward] Updated arm performance for user {user_id}")
        
        # Record reward for Convergence RL (if config_id available in decision)
        try:
            from app.agents.shared_services.convergence_service import convergence_service
            from app.convex_toolkit.api.context_enrichment_convex import get_decision_by_id
            
            decision_result = await get_decision_by_id(user_id, decision_id)
            if decision_result.get("success"):
                decision = decision_result.get("decision", {})
                config_id = decision.get("convergence_config_id")
                
                if config_id:
                    await convergence_service.record_config_usage_with_reward(
                        config_id=config_id,
                        reward_score=final_reward
                    )
                    logger.info(f"[ContextMAB:Reward] Recorded Convergence RL reward for config {config_id}")
        except Exception as e:
            logger.warning(f"[ContextMAB:Reward] Failed to record Convergence reward: {str(e)}")
        
    except Exception as e:
        logger.error(f"[ContextMAB:Reward] Error recording outcome: {str(e)}", exc_info=True)


async def select_enrichment_strategy(
    user_id: str,
    agent_type: str = "chat"
) -> Dict[str, Any]:
    """
    ⚡ CACHED: Use Thompson Sampling to select best enrichment strategy for this user + agent type.
    
    Caches strategy selection for 10 minutes to save 50-100ms per request.
    Still creates new decision records each time for tracking (decision_id changes).
    
    Args:
        user_id: User ID
        agent_type: Type of agent ("chat", "widget", "discovery")
    
    Returns:
        Dict with:
        - arm_id: Selected arm ID
        - threshold: Vector search threshold
        - limit: Max results
        - content_types: Content types to search
        - shard_params: Shard search parameters
        - decision_id: NEW Convex decision record ID (for reward feedback)
    """
    # Use cache service with fetch function
    strategy = await context_cache_service.get_mab_strategy_cached(
        user_id=user_id,
        agent_type=agent_type,
        fetch_func=lambda: _select_enrichment_strategy_uncached(user_id, agent_type)
    )
    
    # If cache failed, fallback to uncached
    if not strategy:
        logger.warning(f"[ContextMAB] Cache failed, using uncached strategy selection")
        strategy = await _select_enrichment_strategy_uncached(user_id, agent_type)
    
    return strategy
