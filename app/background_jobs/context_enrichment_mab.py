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

logger = logging.getLogger(__name__)


# ===== CONTEXT STRATEGY ARM DEFINITIONS =====
# Shards are prioritized in most strategies - they're granular, recent, and specific
# Order matters: vector search returns results in the order of content_types

CONTEXT_STRATEGY_ARMS = [
    {
        "arm_id": "shard_heavy",
        "arm_name": "Shard-Heavy (10 items: shards + crystals + notes)",
        "params": {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["shard", "crystal", "note"]  # Shards first, then crystals, then notes
        },
        "description": "Prioritize granular shards with crystal + note context"
    },
    {
        "arm_id": "shard_only_recent",
        "arm_name": "Recent Shards Only (8 items)",
        "params": {
            "threshold": 0.3,
            "limit": 8,
            "content_types": ["shard"]  # Only shards, most recent
        },
        "description": "Latest user knowledge - freshest insights, pure shards"
    },
    {
        "arm_id": "balanced_shards_first",
        "arm_name": "Balanced - Shards First (12 items, all types)",
        "params": {
            "threshold": 0.35,
            "limit": 12,
            "content_types": ["shard", "crystal", "note", "conversation"]  # Order matters
        },
        "description": "Shards prioritized, comprehensive context"
    },
    {
        "arm_id": "comprehensive_with_shards",
        "arm_name": "Comprehensive + Shards (15 items, all types)",
        "params": {
            "threshold": 0.25,
            "limit": 15,
            "content_types": ["shard", "crystal", "note", "conversation"]
        },
        "description": "Maximum context with shard priority"
    },
    {
        "arm_id": "shard_dimension_match",
        "arm_name": "Dimension-Matched Shards (7 items)",
        "params": {
            "threshold": 0.4,
            "limit": 7,
            "content_types": ["shard", "crystal", "note"]  # Shards from same dimension
        },
        "description": "Shards matching query dimension/topic with supporting context"
    },
    {
        "arm_id": "minimal_shards",
        "arm_name": "Minimal Shards (5 items: shards + crystals)",
        "params": {
            "threshold": 0.5,
            "limit": 5,
            "content_types": ["shard", "crystal"]
        },
        "description": "Quick context with top shards and insights"
    },
    {
        "arm_id": "shard_conversation_mix",
        "arm_name": "Shards + Conversations (10 items)",
        "params": {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["shard", "conversation", "note"]  # Recent context + chat history + notes
        },
        "description": "Recent shards with conversation and note context"
    },
    {
        "arm_id": "shard_note_rich",
        "arm_name": "Shard + Note Rich (12 items)",
        "params": {
            "threshold": 0.3,
            "limit": 12,
            "content_types": ["shard", "note", "crystal"]
        },
        "description": "Heavy on shards and detailed notes"
    },
    {
        "arm_id": "shard_permissive",
        "arm_name": "Permissive Shards (15 items, low threshold)",
        "params": {
            "threshold": 0.2,  # Very permissive
            "limit": 15,
            "content_types": ["shard", "crystal", "note", "conversation"]
        },
        "description": "Cast wide net for potentially relevant shards + all context"
    },
    {
        "arm_id": "crystal_focused_control",
        "arm_name": "Crystal-Only Control (4 items)",
        "params": {
            "threshold": 0.4,
            "limit": 4,
            "content_types": ["crystal", "note"]
        },
        "description": "Control arm: high-level insights without shards"
    },
]


async def select_enrichment_strategy(
    user_id: str,
    agent_type: str = "chat"
) -> Dict[str, Any]:
    """
    Use Thompson Sampling to select best enrichment strategy for this user + agent type.
    
    Args:
        user_id: User ID
        agent_type: Type of agent ("chat", "widget", "discovery")
    
    Returns:
        Dict with:
        - arm_id: Selected arm ID
        - threshold: Vector search threshold
        - limit: Max results
        - content_types: Content types to search
        - decision_id: Convex decision record ID (for reward feedback)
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
            # Initialize with uniform priors (alpha=1, beta=1)
            logger.info(f"[ContextMAB] Initializing arms for user {user_id}, agent {agent_type}")
            await initialize_user_arms(user_id, agent_type, CONTEXT_STRATEGY_ARMS)
            arms = await get_user_arms(user_id, agent_type)
        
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
        
        return {
            "arm_id": arm_id,
            "decision_id": decision_id,
            **strategy_params  # threshold, limit, content_types
        }
        
    except Exception as e:
        logger.error(f"[ContextMAB] Error selecting strategy: {str(e)}", exc_info=True)
        # Fallback to balanced strategy
        return {
            "arm_id": "balanced",
            "decision_id": None,
            "threshold": 0.35,
            "limit": 5,
            "content_types": ["note", "crystal", "conversation"]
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
        
    except Exception as e:
        logger.error(f"[ContextMAB:Reward] Error recording outcome: {str(e)}", exc_info=True)

