"""
Convergence Runtime Service - Unified MAB strategy selection for all entity types.

Provides a centralized service for multi-armed bandit strategy selection using the
Convergence SDK runtime, eliminating hardcoded fallbacks and consolidating MAB logic.
"""

import logging
from typing import Any, Dict, List, Optional

from convergence import (
    configure_runtime,
    runtime_select,
    runtime_update,
    runtime_get_decision,
    RuntimeConfigSDK,
    RuntimeSelection,
)
from convergence.types import RuntimeArmTemplate
from convergence.storage.runtime_protocol import RuntimeStorageProtocol

from app.convex_toolkit.api import context_enrichment_convex

logger = logging.getLogger(__name__)


# Arm templates for chat context enrichment
CHAT_CONTEXT_ARMS = [
    {
        "arm_id": "balanced_mixed",
        "name": "Balanced Mixed",
        "params": {
            "threshold": 0.35,
            "limit": 5,
            "content_types": ["cognitive_field", "note", "conversation", "shard", "stardust"]
        },
        "description": "Balanced strategy with mixed content types"
    },
    {
        "arm_id": "conservative_precise",
        "name": "Conservative Precise",
        "params": {
            "threshold": 0.50,
            "limit": 3,
            "content_types": ["cognitive_field", "note", "conversation"]
        },
        "description": "Conservative strategy with higher threshold, fewer results"
    },
    {
        "arm_id": "aggressive_broad",
        "name": "Aggressive Broad",
        "params": {
            "threshold": 0.25,
            "limit": 8,
            "content_types": ["cognitive_field", "note", "conversation", "shard", "stardust"]
        },
        "description": "Aggressive strategy with lower threshold, more results"
    },
    {
        "arm_id": "focused_cognitive",
        "name": "Focused Cognitive",
        "params": {
            "threshold": 0.40,
            "limit": 4,
            "content_types": ["cognitive_field", "shard", "stardust"]
        },
        "description": "Focused on cognitive fields and insights"
    },
]


class ConvergenceRuntimeStorageAdapter(RuntimeStorageProtocol):
    """Adapter implementing RuntimeStorageProtocol using existing Convex toolkit functions."""

    async def get_arms(self, *, user_id: str, agent_type: str) -> List[Any]:
        """Return the current arm snapshots for the user/agent pair."""
        return await context_enrichment_convex.get_user_arms(user_id, agent_type)

    async def initialize_arms(
        self,
        *,
        user_id: str,
        agent_type: str,
        arms: List[Dict[str, Any]],
    ) -> Any:
        """Seed arms for cold-start users (idempotent)."""
        result = await context_enrichment_convex.initialize_user_arms(user_id, agent_type, arms)
        return result

    async def create_decision(
        self,
        *,
        user_id: str,
        agent_type: str,
        arm_pulled: str,
        strategy_params: Dict[str, Any],
        arms_snapshot: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """
        Persist a decision event and return its identifier.
        
        conversation_id and message_index are now required (must be in metadata).
        """
        # Extract conversation_id and message_index from metadata (required)
        if not metadata:
            logger.error(
                f"[ConvergenceRuntime] create_decision called without metadata - "
                f"conversation_id and message_index required | user={user_id} | agent={agent_type}"
            )
            raise ValueError("metadata is required and must contain conversation_id and message_index")
        
        conversation_id = metadata.get("conversation_id")
        message_index = metadata.get("message_index")
        
        if not conversation_id:
            logger.error(
                f"[ConvergenceRuntime] create_decision called without conversation_id in metadata | "
                f"user={user_id} | agent={agent_type} | metadata_keys={list(metadata.keys())}"
            )
            raise ValueError("conversation_id is required in metadata")
        
        if message_index is None:
            logger.error(
                f"[ConvergenceRuntime] create_decision called without message_index in metadata | "
                f"user={user_id} | agent={agent_type} | conversation={conversation_id}"
            )
            raise ValueError("message_index is required in metadata")
        
        # Transform arms_snapshot from SDK format (snake_case) to Convex format (camelCase)
        # SDK sends: arm_id, name → Convex expects: armId, armName
        transformed_arms_state = [
            {
                "armId": arm.get("arm_id") or arm.get("armId", ""),
                "armName": arm.get("name") or arm.get("armName", ""),
                "alpha": arm.get("alpha", 1.0),
                "beta": arm.get("beta", 1.0),
                "sampled_value": arm.get("sampled_value", 0.0),
            }
            for arm in arms_snapshot
        ]
        
        decision_id = await context_enrichment_convex.create_decision_record(
            user_id=user_id,
            agent_type=agent_type,
            arm_pulled=arm_pulled,
            strategy_used=strategy_params,
            arms_state=transformed_arms_state,
            conversation_id=conversation_id,
            message_index=message_index,
        )
        return decision_id

    async def update_performance(
        self,
        *,
        user_id: str,
        agent_type: str,
        decision_id: str,
        reward: float,
        engagement: Optional[float] = None,
        grading: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None,
        computed_update: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """
        Apply a reward update to the selected arm.
        
        Simplified: Extracts rating from metadata.
        Only passes rating and final_reward to Convex (no engagement_score, grading_score).
        """
        if not computed_update:
            raise ValueError("computed_update is required - SDK should compute this")
        
        # SDK has computed all values, map SDK format to Convex format
        convex_update = {
            "alpha": computed_update["alpha"],
            "beta": computed_update["beta"],
            "total_pulls": computed_update["total_pulls"],
            "total_reward": computed_update["total_reward"],
            "avg_reward": computed_update["avg_reward"],
            "mean_estimate": computed_update["mean_estimate"],
            "confidence_interval": computed_update["confidence_interval"],
        }
        
        # Extract rating from metadata (passed from update_reward)
        rating: Optional[int] = None
        if metadata:
            rating = metadata.get("rating")
        
        # final_reward is the reward passed from SDK (already normalized 0.0-1.0)
        final_reward = reward
        
        # Extract feedback_id and feedback_text from metadata
        feedback_id = metadata.get("feedback_id") if metadata else None
        feedback_text = metadata.get("feedback_text") if metadata else None
        
        # Call Convex with simplified values (no engagement_score, grading_score)
        result = await context_enrichment_convex.update_arm_performance(
            user_id=user_id,
            agent_type=agent_type,
            decision_id=decision_id,
            rating=rating,
            final_reward=final_reward,
            computed_update=convex_update,
            feedback_id=feedback_id,
            feedback_text=feedback_text,
        )
        return result

    async def get_decision(
        self,
        *,
        user_id: str,
        decision_id: str,
    ) -> Dict[str, Any]:
        """Fetch a recorded decision for auditing or reward calculation."""
        result = await context_enrichment_convex.get_decision_by_id(user_id, decision_id)
        if result.get("success"):
            return result.get("decision", result.get("data", {}))
        return {}


class ConvergenceRuntimeService:
    """
    Unified service for Convergence SDK runtime operations.
    
    Provides strategy selection and reward updates for all entity types,
    eliminating hardcoded fallbacks and consolidating MAB logic.
    """
    
    _instance: Optional['ConvergenceRuntimeService'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConvergenceRuntimeService, cls).__new__(cls)
            cls._instance._configured_systems: Dict[str, bool] = {}
            cls._instance._iteration_counters: Dict[tuple, int] = {}
        return cls._instance
    
    async def configure_system(self, agent_type: str, default_arms: List[Dict[str, Any]]) -> None:
        """
        Configure and initialize runtime for an agent type.
        
        Args:
            agent_type: Agent type identifier (e.g., "chat", "cognitive_field")
            default_arms: List of arm template dictionaries
        """
        system_name = f"context_enrichment_{agent_type}"
        
        if system_name in self._configured_systems:
            logger.debug(f"[ConvergenceRuntime] System {system_name} already configured")
            return
        
        try:
            # Transform arm templates to RuntimeArmTemplate objects
            arm_templates = [
                RuntimeArmTemplate(
                    arm_id=arm["arm_id"],
                    name=arm.get("name"),
                    params=arm.get("params", {}),
                    description=arm.get("description"),
                )
                for arm in default_arms
            ]
            
            # Create runtime config
            config = RuntimeConfigSDK(
                system=system_name,
                agent_type=agent_type,
                default_arms=arm_templates,
                cache_ttl_seconds=30,
            )
            
            # Create storage adapter
            storage = ConvergenceRuntimeStorageAdapter()
            
            # Configure runtime
            await configure_runtime(system=system_name, config=config, storage=storage)
            
            self._configured_systems[system_name] = True
            logger.info(
                f"[ConvergenceRuntime] Configured system | system={system_name} | "
                f"agent_type={agent_type} | arms={len(default_arms)}"
            )
        except Exception as e:
            logger.error(
                f"[ConvergenceRuntime] Failed to configure system | system={system_name} | error={e}",
                exc_info=True
            )
            raise RuntimeError(
                f"CRITICAL: Convergence runtime configuration failed for {system_name}. "
                f"Check logs for details. Error: {str(e)}"
            ) from e
    
    def _get_next_arm_iterative(
        self,
        user_id: str,
        agent_type: str,
        arms_list: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Select next arm using round-robin iteration for data collection.
        
        Args:
            user_id: User ID
            agent_type: Agent type
            arms_list: List of arm configurations
        
        Returns:
            Selected arm dict with arm_id, params, etc.
        """
        system_name = f"context_enrichment_{agent_type}"
        counter_key = (user_id, agent_type, system_name)
        
        # Get or initialize counter
        if counter_key not in self._iteration_counters:
            self._iteration_counters[counter_key] = 0
        
        # Calculate arm index using modulo
        arm_index = self._iteration_counters[counter_key] % len(arms_list)
        selected_arm = arms_list[arm_index]
        
        # Increment counter for next selection
        self._iteration_counters[counter_key] += 1
        
        logger.info(
            f"[ConvergenceRuntime] ITERATIVE SELECT | user={user_id} | agent={agent_type} | "
            f"arm_index={arm_index} | arm={selected_arm.get('arm_id')} | "
            f"counter={self._iteration_counters[counter_key]}"
        )
        
        return selected_arm
    
    async def select_strategy(
        self,
        user_id: str,
        agent_type: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> RuntimeSelection:
        """
        Select optimal strategy using MAB.
        
        Args:
            user_id: User identifier
            agent_type: Agent type (e.g., "chat")
            context: Optional context metadata
            
        Returns:
            RuntimeSelection with selected arm and decision_id
            
        Raises:
            RuntimeError: If SDK fails and no fallback available
        """
        system_name = f"context_enrichment_{agent_type}"
        
        try:
            # ITERATIVE MODE: Round-robin through arms for data collection
            # MAB logic commented out temporarily
            # selection = await runtime_select(
            #     system=system_name,
            #     user_id=user_id,
            #     agent_type=agent_type,
            #     context=context,
            # )
            
            # Get arms list for iteration
            default_arms = self._get_default_arms_for_agent(agent_type)
            if not default_arms:
                # Fallback to CHAT_CONTEXT_ARMS if agent_type is "chat"
                if agent_type == "chat":
                    default_arms = CHAT_CONTEXT_ARMS
                else:
                    raise RuntimeError(f"No default arms found for agent_type: {agent_type}")
            
            # Select arm using round-robin iteration
            selected_arm = self._get_next_arm_iterative(
                user_id=user_id,
                agent_type=agent_type,
                arms_list=default_arms
            )
            
            # Extract conversation_id and message_index from context (required for decision creation)
            conversation_id = context.get("conversation_id") if context else None
            message_index = context.get("message_index") if context else None
            
            if not conversation_id or message_index is None:
                logger.warning(
                    f"[ConvergenceRuntime] Missing conversation_id or message_index in context | "
                    f"user={user_id} | agent={agent_type} | "
                    f"conversation_id={conversation_id} | message_index={message_index}"
                )
                # Continue without decision_id - system will still work but feedback may fail
            
            # Create decision record via storage adapter (required for feedback loop)
            decision_id = None
            if conversation_id is not None and message_index is not None:
                try:
                    storage_adapter = ConvergenceRuntimeStorageAdapter()
                    
                    # Create minimal arms_state snapshot (all arms with same default state)
                    arms_state = [
                        {
                            "arm_id": arm["arm_id"],
                            "name": arm.get("name", ""),
                            "alpha": 1.0,
                            "beta": 1.0,
                            "sampled_value": 0.0,
                        }
                        for arm in default_arms
                    ]
                    
                    decision_id = await storage_adapter.create_decision(
                        user_id=user_id,
                        agent_type=agent_type,
                        arm_pulled=selected_arm["arm_id"],
                        strategy_params=selected_arm.get("params", {}),
                        arms_snapshot=arms_state,
                        metadata={
                            "conversation_id": conversation_id,
                            "message_index": message_index,
                            "iteration_mode": True,
                        }
                    )
                    
                    logger.info(
                        f"[ConvergenceRuntime] ITERATIVE SELECT | user={user_id} | agent={agent_type} | "
                        f"arm={selected_arm.get('arm_id')} | decision={decision_id}"
                    )
                except Exception as e:
                    logger.error(
                        f"[ConvergenceRuntime] Failed to create decision record | "
                        f"user={user_id} | agent={agent_type} | error={e}",
                        exc_info=True
                    )
                    # Continue without decision_id - system will still work but feedback may fail
            
            # Create RuntimeSelection object (same format as MAB selection)
            from convergence.types import RuntimeArmState
            arms_state_list = [
                RuntimeArmState(
                    arm_id=arm["arm_id"],
                    name=arm.get("name", ""),
                    alpha=1.0,
                    beta=1.0,
                    sampled_value=0.0,
                )
                for arm in default_arms
            ]
            
            return RuntimeSelection(
                decision_id=decision_id,
                arm_id=selected_arm["arm_id"],
                params=selected_arm.get("params", {}),
                sampled_value=0.5,  # Not used in iterative mode
                arms_state=arms_state_list,
                metadata={
                    "system": system_name,
                    "agent_type": agent_type,
                    "decision_id": decision_id,
                    "iteration_mode": True,
                }
            )
        except Exception as e:
            logger.error(
                f"[ConvergenceRuntime] SELECT FAILED | user={user_id} | agent={agent_type} | "
                f"system={system_name} | error={e}",
                exc_info=True
            )
            
            # Fallback to first arm if iteration fails
            default_arms = self._get_default_arms_for_agent(agent_type)
            if not default_arms and agent_type == "chat":
                default_arms = CHAT_CONTEXT_ARMS
            
            if default_arms:
                first_arm = default_arms[0]
                logger.warning(
                    f"[ConvergenceRuntime] Using fallback arm | user={user_id} | "
                    f"agent={agent_type} | arm={first_arm['arm_id']}"
                )
                # Return a minimal RuntimeSelection for fallback
                from convergence.types import RuntimeArmState
                return RuntimeSelection(
                    decision_id=None,
                    arm_id=first_arm["arm_id"],
                    params=first_arm.get("params", {}),
                    sampled_value=0.5,
                    arms_state=[
                        RuntimeArmState(
                            arm_id=first_arm["arm_id"],
                            name=first_arm.get("name"),
                            alpha=1.0,
                            beta=1.0,
                            sampled_value=0.5,
                        )
                    ],
                    metadata={"fallback": True, "error": str(e)},
                )
            
            # No fallback available - raise exception for debugging
            raise RuntimeError(
                f"CRITICAL: Convergence runtime selection failed for user {user_id}, "
                f"agent {agent_type}, system {system_name}. Original error: {str(e)}. "
                f"Check that system is configured via configure_system()."
            ) from e
    
    async def update_reward(
        self,
        decision_id: str,
        engagement: float,  # This is actually final_reward from rating (backward compatibility)
        grading: Optional[float] = None,  # Always None (not used)
        user_id: Optional[str] = None,
        agent_type: Optional[str] = None,
        rating: Optional[int] = None,  # NEW: Direct rating (1-5) if available
        metadata: Optional[Dict[str, Any]] = None,  # NEW: For passing feedback_id and feedback_text
    ) -> bool:
        """
        Update reward for a decision.
        
        Simplified: Only uses rating (1-5) to compute final_reward (0.0-1.0).
        No engagement_score or grading_score computation.
        
        Args:
            decision_id: Decision identifier
            engagement: Final reward (0-1) - computed from rating if rating provided
            grading: Always None (not used - kept for backward compatibility)
            user_id: Optional user ID (required if not in decision metadata)
            agent_type: Optional agent type (required if not in decision metadata)
            rating: Optional user rating (1-5) - if provided, overrides engagement
            
        Returns:
            True if update succeeded, False otherwise
        """
        if not user_id or not agent_type:
            # Try to get decision to extract user_id and agent_type
            try:
                system_name = "context_enrichment_chat"  # Default fallback
                decision = await runtime_get_decision(system=system_name, user_id=user_id or "", decision_id=decision_id)
                user_id = user_id or decision.user_id or ""
                agent_type = agent_type or decision.agent_type or "chat"
            except Exception as e:
                logger.error(
                    f"[ConvergenceRuntime] Cannot determine user/agent for decision | "
                    f"decision={decision_id} | error={e}"
                )
                return False
        
        system_name = f"context_enrichment_{agent_type}"
        
        # Compute final_reward from rating if provided, otherwise use engagement (backward compatibility)
        if rating is not None:
            final_reward = (rating - 1) / 4.0  # 1→0.0, 5→1.0
        else:
            final_reward = engagement  # Backward compatibility: use engagement as reward
        
        try:
            # Merge metadata with rating (preserve feedback_id and feedback_text if provided)
            update_metadata = metadata or {}
            if rating is not None:
                update_metadata["rating"] = rating
            
            result = await runtime_update(
                system=system_name,
                user_id=user_id,
                decision_id=decision_id,
                reward=final_reward,  # Pass reward directly (simplified)
                metadata=update_metadata if update_metadata else None,  # Include rating + feedback_id + feedback_text
            )
            
            success = bool(result.get("success", True))
            
            logger.info(
                f"[ConvergenceRuntime] UPDATE | user={user_id} | agent={agent_type} | "
                f"decision={decision_id} | rating={rating} | "
                f"reward={final_reward:.3f} | success={success}"
            )
            
            return success
        except Exception as e:
            logger.error(
                f"[ConvergenceRuntime] UPDATE FAILED | user={user_id} | agent={agent_type} | "
                f"decision={decision_id} | error={e}",
                exc_info=True
            )
            return False
    
    def _get_default_arms_for_agent(self, agent_type: str) -> List[Dict[str, Any]]:
        """Get default arm templates for an agent type."""
        if agent_type == "chat":
            return CHAT_CONTEXT_ARMS
        # Future: Add other agent types here
        return []


# Singleton instance
convergence_runtime_service = ConvergenceRuntimeService()

