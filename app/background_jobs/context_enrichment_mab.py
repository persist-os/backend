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
# Two-pronged search strategy:
# 1. Vector search for: crystals, notes, conversations (semantic similarity)
# 2. Convex search for: shards (keyword/dimension/tag matching)
# Each arm can customize both strategies independently

CONTEXT_STRATEGY_ARMS = [
    {
        "arm_id": "shard_heavy_broad",
        "arm_name": "Shard-Heavy Broad (20 shards + 5 vector)",
        "params": {
            "threshold": 0.4,
            "limit": 5,
            "content_types": ["crystal", "note"],  # Vector search
            "shard_params": {
                "limit": 20,
                "dimensions": None,  # All dimensions
                "min_confidence": None  # All confidence levels
            }
        },
        "description": "Broad shard search with minimal vector context"
    },
    {
        "arm_id": "balanced_mixed",
        "arm_name": "Balanced Mix (12 shards + 10 vector)",
        "params": {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 12,
                "dimensions": None,
                "min_confidence": "medium"  # Higher quality shards
            }
        },
        "description": "Balanced approach with quality shards"
    },
    {
        "arm_id": "comprehensive_all",
        "arm_name": "Comprehensive (15 shards + 15 vector)",
        "params": {
            "threshold": 0.25,
            "limit": 15,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 15,
                "dimensions": None,
                "min_confidence": None
            }
        },
        "description": "Maximum context from both searches"
    },
    {
        "arm_id": "minimal_focused",
        "arm_name": "Minimal Focused (5 shards + 5 vector)",
        "params": {
            "threshold": 0.5,
            "limit": 5,
            "content_types": ["crystal"],
            "shard_params": {
                "limit": 5,
                "dimensions": None,
                "min_confidence": "high"  # Only high-confidence shards
            }
        },
        "description": "Quick, high-quality context only"
    },
    {
        "arm_id": "shard_only_rich",
        "arm_name": "Shards Only (25 shards, no vector)",
        "params": {
            "threshold": 0.5,
            "limit": 0,  # No vector search
            "content_types": [],
            "shard_params": {
                "limit": 25,
                "dimensions": None,
                "min_confidence": None
            }
        },
        "description": "Pure shard context, no vector search"
    },
    {
        "arm_id": "vector_heavy",
        "arm_name": "Vector-Heavy (5 shards + 15 vector)",
        "params": {
            "threshold": 0.3,
            "limit": 15,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 5,
                "dimensions": None,
                "min_confidence": "high"
            }
        },
        "description": "Prioritize vector search with shard supplements"
    },
    {
        "arm_id": "conversation_focused",
        "arm_name": "Conversation Focus (10 shards + 12 conversations)",
        "params": {
            "threshold": 0.35,
            "limit": 12,
            "content_types": ["conversation", "note"],
            "shard_params": {
                "limit": 10,
                "dimensions": None,
                "min_confidence": "medium"
            }
        },
        "description": "Chat history plus recent shards"
    },
    {
        "arm_id": "high_confidence_only",
        "arm_name": "High Confidence (8 high shards + 8 vector)",
        "params": {
            "threshold": 0.45,
            "limit": 8,
            "content_types": ["crystal", "note"],
            "shard_params": {
                "limit": 8,
                "dimensions": None,
                "min_confidence": "high"  # Only high-confidence shards
            }
        },
        "description": "Quality over quantity"
    },
    {
        "arm_id": "permissive_all",
        "arm_name": "Permissive All (20 shards + 12 vector, low thresholds)",
        "params": {
            "threshold": 0.2,
            "limit": 12,
            "content_types": ["crystal", "note", "conversation"],
            "shard_params": {
                "limit": 20,
                "dimensions": None,
                "min_confidence": None  # All shards
            }
        },
        "description": "Cast wide net, lower quality filters"
    },
    {
        "arm_id": "crystal_control",
        "arm_name": "Crystal Control (0 shards + 6 crystals only)",
        "params": {
            "threshold": 0.4,
            "limit": 6,
            "content_types": ["crystal"],
            "shard_params": {
                "limit": 0,  # No shards
                "dimensions": None,
                "min_confidence": None
            }
        },
        "description": "Control: high-level insights only, no granular data"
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
        
    except Exception as e:
        logger.error(f"[ContextMAB:Reward] Error recording outcome: {str(e)}", exc_info=True)

