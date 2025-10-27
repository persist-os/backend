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
# Single vector search strategy:
# Vector search for: crystals, notes, conversations, shards, stardust (semantic similarity)
# Each arm customizes content types and search parameters

CONTEXT_STRATEGY_ARMS = [
    {
        "arm_id": "all_content_types_high_conf",
        "arm_name": "All Content Types - High Confidence",
        "params": {
            "threshold": 0.4,
            "limit": 12,
            "content_types": ["crystal", "note", "conversation", "shard", "stardust"]
        },
        "description": "All content types with high confidence filters"
    },
    {
        "arm_id": "crystal_shard_focused",
        "arm_name": "Crystal + Shard Focused",
        "params": {
            "threshold": 0.35,
            "limit": 15,
            "content_types": ["crystal", "shard"]
        },
        "description": "Focus on crystals and shards for structured knowledge"
    },
    {
        "arm_id": "conversation_stardust_rich",
        "arm_name": "Conversation + Stardust Rich",
        "params": {
            "threshold": 0.3,
            "limit": 12,
            "content_types": ["conversation", "stardust", "note"]
        },
        "description": "Rich conversational context with stardust insights"
    },
    {
        "arm_id": "stardust_heavy_with_shards",
        "arm_name": "Stardust-Heavy + Shards",
        "params": {
            "threshold": 0.25,
            "limit": 20,
            "content_types": ["stardust", "shard"]
        },
        "description": "Prioritize stardust insights with shard support"
    },
    {
        "arm_id": "shard_stardust_balanced",
        "arm_name": "Shard + Stardust Balanced",
        "params": {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["shard", "stardust"]
        },
        "description": "Balanced shard and stardust content"
    },
    {
        "arm_id": "all_content_massive",
        "arm_name": "All Content Massive (cast wide net)",
        "params": {
            "threshold": 0.25,
            "limit": 18,
            "content_types": ["crystal", "note", "conversation", "shard", "stardust"]
        },
        "description": "Maximum context from all content types"
    },
    {
        "arm_id": "precision_crystal_shard_only",
        "arm_name": "Precision Crystal + Shard Only",
        "params": {
            "threshold": 0.5,
            "limit": 8,
            "content_types": ["crystal", "shard"]
        },
        "description": "High precision crystal and shard content only"
    },
    {
        "arm_id": "conversation_note_stardust",
        "arm_name": "Conversation + Note + Stardust",
        "params": {
            "threshold": 0.3,
            "limit": 12,
            "content_types": ["conversation", "note", "stardust"]
        },
        "description": "Conversational context with notes and stardust insights"
    },
    {
        "arm_id": "minimalist_all_types",
        "arm_name": "Minimalist All Types",
        "params": {
            "threshold": 0.45,
            "limit": 6,
            "content_types": ["crystal", "note", "conversation", "shard", "stardust"]
        },
        "description": "Minimal context from all types, maximum precision"
    },
    {
        "arm_id": "vector_only_all_types",
        "arm_name": "Vector-Only All Types",
        "params": {
            "threshold": 0.35,
            "limit": 15,
            "content_types": ["crystal", "note", "conversation", "shard", "stardust"]
        },
        "description": "Vector search only across all content types"
    },
    {
        "arm_id": "shard_stardust_heavy",
        "arm_name": "Shard + Stardust Heavy",
        "params": {
            "threshold": 0.4,
            "limit": 8,
            "content_types": ["shard", "stardust"]
        },
        "description": "Heavy shard and stardust content"
    },
    {
        "arm_id": "crystal_note_stardust_trio",
        "arm_name": "Crystal + Note + Stardust Trio",
        "params": {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["crystal", "note", "stardust"]
        },
        "description": "Balanced trio of crystal, note, and stardust content"
    },
]


async def load_enrichment_arms() -> List[Dict[str, Any]]:
    """
    Load context enrichment arms - always returns hardcoded arms.
    
    Returns:
        List of hardcoded arm configs from CONTEXT_STRATEGY_ARMS
    """
    logger.info(f"[ContextMAB] Loading {len(CONTEXT_STRATEGY_ARMS)} hardcoded arms")
    return CONTEXT_STRATEGY_ARMS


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
            # Load arms (always returns hardcoded arms)
            logger.info(f"[ContextMAB] Initializing arms for user {user_id}, agent {agent_type}")
            arms_to_initialize = await load_enrichment_arms()
            
            logger.info(f"[ContextMAB] Initializing {len(arms_to_initialize)} arms in Convex")
            await initialize_user_arms(user_id, agent_type, arms_to_initialize)
            arms = await get_user_arms(user_id, agent_type)
            logger.info(f"[ContextMAB] After initialization: {len(arms) if arms else 0} arms")
        else:
            # Check if existing arms match current hardcoded definitions
            current_arms = await load_enrichment_arms()
            existing_arm_ids = {arm.get("armId") for arm in arms}
            current_arm_ids = {arm.get("arm_id") for arm in current_arms}
            
            if existing_arm_ids != current_arm_ids:
                logger.info(f"[ContextMAB] Arms definitions changed - resetting arms for user {user_id}")
                from app.convex_toolkit.api.context_enrichment_convex import delete_user_arms
                
                # Delete old arms and create new ones
                await delete_user_arms(user_id, agent_type)
                await initialize_user_arms(user_id, agent_type, current_arms)
                arms = await get_user_arms(user_id, agent_type)
                logger.info(f"[ContextMAB] After reset: {len(arms) if arms else 0} arms")
        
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
            "content_types": strategy_params.get("content_types")
        }
        
    except Exception as e:
        logger.error(f"[ContextMAB] Error selecting strategy: {str(e)}", exc_info=True)
        # Fallback to balanced strategy
        return {
            "arm_id": "balanced_mixed",
            "decision_id": None,
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["crystal", "note", "conversation", "shard", "stardust"]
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
        
        # TODO: Future enhancement - store MAB rewards in convergence_optimization_experiments
        # for analysis and to improve future Convergence optimization runs
        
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
