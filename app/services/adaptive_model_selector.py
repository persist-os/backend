"""
Adaptive Model Selector - Thin wrapper around Convergence SDK.

This service extracts domain-specific signals and delegates all MAB logic to the SDK.
Backend is responsible only for:
- Signal extraction (message length, token count, user rating)
- Signal normalization (domain knowledge)
- Storage adapter (platform-specific)
"""

import logging
from typing import Dict, Any, Optional, List

from convergence import (
    configure_runtime,
    runtime_select,
    runtime_update,
    RuntimeConfigSDK,
    RuntimeSelection,
    SelectionStrategyConfig,
    RewardEvaluatorConfig,
    RewardMetricConfig,
    RuntimeArmTemplate,
)
from convergence.storage.runtime_protocol import RuntimeStorageProtocol

from app.convex_toolkit.api import chat_model_selection_convex
from app.agents.agent_registry import AGENT_REGISTRY

logger = logging.getLogger(__name__)


# Default arms for chat model selection
# Default arms are now fetched from AGENT_REGISTRY


class ModelSelectionStorageAdapter(RuntimeStorageProtocol):
    """Adapter implementing RuntimeStorageProtocol for model selection MAB."""
    
    async def get_arms(self, *, user_id: str, agent_type: str) -> List[Any]:
        """Return current arm snapshots."""
        return await chat_model_selection_convex.get_user_arms(user_id, agent_type)
    
    async def initialize_arms(
        self,
        *,
        user_id: str,
        agent_type: str,
        arms: List[Dict[str, Any]],
    ) -> Any:
        """
        Initialize arms for cold-start users.
        
        Each user gets 4 default arms (same for everyone).
        No global table needed - just initialize directly.
        """
        # Check if user already has arms (idempotent check)
        existing_arms = await chat_model_selection_convex.get_user_arms(user_id, agent_type)
        if existing_arms:
            logger.debug(
                f"[CHAT_MAB_FLOW] ✅ ARMS ALREADY EXIST | user={user_id} | "
                f"agent={agent_type} | count={len(existing_arms)} | skipping initialization"
            )
            return {"success": True, "message": "Arms already initialized"}
        
        # Use default arms from registry
        # These are the same for all users - no need for global table
        # Use the same arms as defined for system configuration
        
        # Fetch variants from registry
        agent_def = AGENT_REGISTRY.get(agent_type)
        if not agent_def or not agent_def.variants:
             logger.warning(f"[AdaptiveModelSelector] No variants found for agent {agent_type} in registry")
             return {"success": False, "message": "No variants found"}
             
        initial_arms = []
        for variant_id, variant in agent_def.variants.items():
            initial_arms.append({
                "arm_id": variant_id,
                "name": variant.name,
                "params": {
                    "provider": variant.provider,
                    "model_id": variant.model_id,
                    "temperature": variant.model_settings.temperature if variant.model_settings else 0.7,
                    "max_tokens": variant.model_settings.max_tokens if variant.model_settings else 2048,
                    "top_p": variant.model_settings.top_p if variant.model_settings else 0.95,
                },
                "description": variant.description
            })

        return await chat_model_selection_convex.initialize_arms(user_id, agent_type, initial_arms)
    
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
        """Create decision record and return decision_id.
        
        conversation_id and message_index are now required (must be in metadata).
        """
        if not metadata:
            logger.error(
                f"[AdaptiveModelSelector] create_decision called without metadata - "
                f"conversation_id and message_index required | user={user_id} | agent={agent_type}"
            )
            raise ValueError("metadata is required and must contain conversation_id and message_index")
        
        conversation_id = metadata.get("conversation_id")
        message_index = metadata.get("message_index")
        
        if not conversation_id:
            logger.error(
                f"[AdaptiveModelSelector] create_decision called without conversation_id in metadata | "
                f"user={user_id} | agent={agent_type} | metadata_keys={list(metadata.keys())}"
            )
            raise ValueError("conversation_id is required in metadata")
        
        if message_index is None:
            logger.error(
                f"[AdaptiveModelSelector] create_decision called without message_index in metadata | "
                f"user={user_id} | agent={agent_type} | conversation={conversation_id}"
            )
            raise ValueError("message_index is required in metadata")
        
        # Transform arms_snapshot to Convex format (camelCase)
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
        
        decision_id = await chat_model_selection_convex.create_decision_record(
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
        Update arm performance with computed values from SDK.
        
        Simplified: Extracts rating from metadata or signals.
        Only passes rating and final_reward to Convex (no engagement_score, grading_score).
        """
        if not computed_update:
            raise ValueError("computed_update is required - SDK should compute this")
        
        convex_update = {
            "alpha": computed_update["alpha"],
            "beta": computed_update["beta"],
            "total_pulls": computed_update["total_pulls"],
            "total_reward": computed_update["total_reward"],
            "avg_reward": computed_update["avg_reward"],
            "mean_estimate": computed_update["mean_estimate"],
            "confidence_interval": computed_update["confidence_interval"],
        }
        
        # Extract rating from metadata if available (passed from feedback executor)
        # Otherwise, compute it from reward (reverse normalization: reward * 4 + 1)
        rating: Optional[int] = None
        if metadata:
            rating = metadata.get("rating")  # Direct rating from feedback
        
        # If no rating in metadata, try to extract from signals (backward compatibility)
        if rating is None and metadata:
            signals = metadata.get("signals", {})
            explicit_rating_value = signals.get("explicit_rating")
            if explicit_rating_value is not None:
                # Reverse normalize: (rating - 1) / 4.0 = explicit_rating_value
                # So: rating = explicit_rating_value * 4.0 + 1
                rating = int(round(explicit_rating_value * 4.0 + 1))
                rating = max(1, min(5, rating))  # Clamp to 1-5
        
        # final_reward is the reward passed from SDK (already normalized 0.0-1.0)
        final_reward = reward
        
        # Extract feedback_id and feedback_text from metadata
        feedback_id = metadata.get("feedback_id") if metadata else None
        feedback_text = metadata.get("feedback_text") if metadata else None
        
        return await chat_model_selection_convex.update_arm_performance(
            user_id=user_id,
            agent_type=agent_type,
            decision_id=decision_id,
            rating=rating,
            final_reward=final_reward,
            computed_update=convex_update,
            feedback_id=feedback_id,
            feedback_text=feedback_text,
        )
    
    async def get_decision(
        self,
        *,
        user_id: str,
        decision_id: str,
    ) -> Dict[str, Any]:
        """Get decision record."""
        result = await chat_model_selection_convex.get_decision_by_id(user_id, decision_id)
        if result.get("success"):
            decision = result.get("decision") or result.get("data", {})
            
            # Log decision structure for debugging
            if decision:
                logger.debug(
                    f"[CHAT_MAB_FLOW] 🔍 DECISION RETRIEVED | "
                    f"decision_id={decision_id} | "
                    f"arm_id={decision.get('arm_id')} | "
                    f"has_arm_id={bool(decision.get('arm_id'))} | "
                    f"keys={list(decision.keys())[:10] if isinstance(decision, dict) else 'not_dict'}"
                )
            else:
                logger.warning(
                    f"[CHAT_MAB_FLOW] ⚠️ EMPTY DECISION | decision_id={decision_id}"
                )
            
            return decision
        return {}


class AdaptiveModelSelector:
    """
    Adaptive model selector using Convergence SDK.
    
    Thin wrapper that extracts domain signals and delegates MAB logic to SDK.
    """
    
    _instance: Optional['AdaptiveModelSelector'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(AdaptiveModelSelector, cls).__new__(cls)
            cls._instance._configured_systems: Dict[str, bool] = {}
            cls._instance._iteration_counters: Dict[tuple, int] = {}
        return cls._instance
    
    async def configure_system(self, agent_type: str, initial_arms: List[Dict[str, Any]]) -> None:
        """Configure SDK with initial arms and strategy config."""
        system_name = f"chat_model_selection_{agent_type}"
        
        if system_name in self._configured_systems:
            logger.debug(f"[AdaptiveModelSelector] System {system_name} already configured")
            return
        
        # Transform arm templates
        arm_templates = [
            RuntimeArmTemplate(
                arm_id=arm["arm_id"],
                name=arm.get("name"),
                params=arm.get("params", {}),
                description=arm.get("description"),
            )
            for arm in initial_arms
        ]
        
        # Configure SDK with selection strategy and reward evaluator
        config = RuntimeConfigSDK(
            system=system_name,
            agent_type=agent_type,
            default_arms=arm_templates,
            cache_ttl_seconds=30,
            selection_strategy=SelectionStrategyConfig(
                exploration_bonus=0.1,
                exploration_min_pulls=5,
                stability_confidence_threshold=0.2,
                stability_improvement_threshold=0.1,
                stability_min_pulls=10,
                use_stability=True,
            ),
            reward_evaluator=RewardEvaluatorConfig(
                metrics={
                    "explicit_rating": RewardMetricConfig(name="explicit_rating", weight=0.50),
                    "engagement_score": RewardMetricConfig(name="engagement_score", weight=0.30),
                    "latency_score": RewardMetricConfig(name="latency_score", weight=0.10),
                    "cost_efficiency": RewardMetricConfig(name="cost_efficiency", weight=0.10),
                }
            ),
        )
        
        storage = ModelSelectionStorageAdapter()
        
        await configure_runtime(system=system_name, config=config, storage=storage)
        
        self._configured_systems[system_name] = True
        logger.info(
            f"[AdaptiveModelSelector] Configured system | system={system_name} | "
            f"agent_type={agent_type} | arms={len(initial_arms)}"
        )
    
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
        system_name = f"chat_model_selection_{agent_type}"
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
            f"[AdaptiveModelSelector] ITERATIVE SELECT | user={user_id} | agent={agent_type} | "
            f"arm_index={arm_index} | arm={selected_arm.get('arm_id')} | "
            f"counter={self._iteration_counters[counter_key]}"
        )
        
        return selected_arm
    
    async def select_model_config(
        self,
        user_id: str,
        agent_type: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Select model config using SDK (no MAB logic here).
        
        Args:
            user_id: User ID
            agent_type: Agent type
            context: Optional context (message_length, token_count, etc.)
        
        Returns:
            Dict with provider, model_id, model_settings, decision_id
        """
        system_name = f"chat_model_selection_{agent_type}"
        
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
            agent_def = AGENT_REGISTRY.get(agent_type)
            arms_list = []
            if agent_def and agent_def.variants:
                for variant_id, variant in agent_def.variants.items():
                    arms_list.append({
                        "arm_id": variant_id,
                        "name": variant.name,
                        "params": {
                            "provider": variant.provider,
                            "model_id": variant.model_id,
                            "temperature": variant.model_settings.temperature if variant.model_settings else 0.7,
                            "max_tokens": variant.model_settings.max_tokens if variant.model_settings else 2048,
                            "top_p": variant.model_settings.top_p if variant.model_settings else 0.95,
                        },
                        "description": variant.description
                    })
            
            if not arms_list:
                # Fallback if no variants defined
                 arms_list = [{
                    "arm_id": "default",
                    "name": "Default",
                    "params": {
                        "provider": agent_def.default_provider if agent_def else "google",
                        "model_id": agent_def.default_model if agent_def else "gemini-2.0-flash",
                        "temperature": 0.7,
                        "max_tokens": 2048,
                        "top_p": 0.95
                    },
                    "description": "Default fallback"
                 }]
            
            # Select arm using round-robin iteration
            selected_arm = self._get_next_arm_iterative(
                user_id=user_id,
                agent_type=agent_type,
                arms_list=arms_list
            )
            
            # Extract conversation_id and message_index from context (required for decision creation)
            conversation_id = context.get("conversation_id") if context else None
            message_index = context.get("message_index") if context else None
            
            if not conversation_id or message_index is None:
                logger.warning(
                    f"[AdaptiveModelSelector] Missing conversation_id or message_index in context | "
                    f"user={user_id} | agent={agent_type} | "
                    f"conversation_id={conversation_id} | message_index={message_index}"
                )
                # Continue without decision_id - system will still work but feedback may fail
            
            # Create decision record via storage adapter (required for feedback loop)
            decision_id = None
            if conversation_id is not None and message_index is not None:
                try:
                    storage_adapter = ModelSelectionStorageAdapter()
                    
                    # Create minimal arms_state snapshot (just selected arm)
                    arms_state = [
                        {
                            "arm_id": selected_arm["arm_id"],
                            "name": selected_arm.get("name", ""),
                            "alpha": 1.0,
                            "beta": 1.0,
                            "sampled_value": 0.0,
                        }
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
                        f"[AdaptiveModelSelector] ITERATIVE SELECT | user={user_id} | agent={agent_type} | "
                        f"arm={selected_arm.get('arm_id')} | decision={decision_id} | "
                        f"provider={selected_arm.get('params', {}).get('provider')} | "
                        f"model={selected_arm.get('params', {}).get('model_id')}"
                    )
                except Exception as e:
                    logger.error(
                        f"[AdaptiveModelSelector] Failed to create decision record | "
                        f"user={user_id} | agent={agent_type} | error={e}",
                        exc_info=True
                    )
                    # Continue without decision_id - system will still work but feedback may fail
            
            return {
                "provider": selected_arm.get("params", {}).get("provider"),
                "model_id": selected_arm.get("params", {}).get("model_id"),
                "model_settings": {
                    "temperature": selected_arm.get("params", {}).get("temperature", 0.7),
                    "max_tokens": selected_arm.get("params", {}).get("max_tokens", 2048),
                    "top_p": selected_arm.get("params", {}).get("top_p", 0.95),
                },
                "decision_id": decision_id,
            }
        except Exception as e:
            logger.error(
                f"[AdaptiveModelSelector] SELECT FAILED | user={user_id} | agent={agent_type} | error={e}",
                exc_info=True
            )
            # Fallback to first arm if iteration fails
            logger.warning(
                f"[AdaptiveModelSelector] Falling back to first arm | user={user_id} | agent={agent_type}"
            )
            
            # Re-fetch arms list for fallback
            agent_def = AGENT_REGISTRY.get(agent_type)
            fallback_arm = None
            if agent_def and agent_def.variants:
                 first_variant_key = list(agent_def.variants.keys())[0]
                 variant = agent_def.variants[first_variant_key]
                 fallback_arm = {
                    "arm_id": first_variant_key,
                    "params": {
                        "provider": variant.provider,
                        "model_id": variant.model_id,
                        "temperature": variant.model_settings.temperature if variant.model_settings else 0.7,
                        "max_tokens": variant.model_settings.max_tokens if variant.model_settings else 2048,
                        "top_p": variant.model_settings.top_p if variant.model_settings else 0.95,
                    }
                 }
            if fallback_arm:
                return {
                    "provider": fallback_arm.get("params", {}).get("provider", "google"),
                    "model_id": fallback_arm.get("params", {}).get("model_id", "gemini-2.5-pro"),
                    "model_settings": {
                        "temperature": fallback_arm.get("params", {}).get("temperature", 0.7),
                        "max_tokens": fallback_arm.get("params", {}).get("max_tokens", 2048),
                        "top_p": fallback_arm.get("params", {}).get("top_p", 0.95),
                    },
                    "decision_id": None,  # No decision_id on fallback
                }
            raise RuntimeError(
                f"Model selection failed for user {user_id}, agent {agent_type}. "
                f"Error: {str(e)}"
            )
    
    async def update_reward(
        self,
        decision_id: str,
        signals: Dict[str, float],  # Still accepts signals for backward compatibility, but simplified
        user_id: str,
        agent_type: str,
        metadata: Optional[Dict[str, Any]] = None,  # NEW: For passing feedback_id and feedback_text
    ) -> bool:
        """
        Update reward using SDK.
        
        Simplified: Only uses explicit_rating from signals (if present).
        No signal aggregation - user rating is the only signal.
        
        Args:
            decision_id: Decision ID
            signals: Signals dict (only explicit_rating is used, others ignored)
            user_id: User ID
            agent_type: Agent type
        """
        system_name = f"chat_model_selection_{agent_type}"
        
        try:
            # Extract explicit_rating from signals (the only signal we use)
            explicit_rating_value = signals.get("explicit_rating")
            
            if explicit_rating_value is None:
                logger.warning(
                    f"[CHAT_MAB_FLOW] ⚠️ No explicit_rating in signals - skipping reward update | "
                    f"user={user_id} | decision={decision_id} | signal_keys={list(signals.keys())}"
                )
                return False
            
            # explicit_rating_value is already normalized (0.0-1.0)
            final_reward = explicit_rating_value
            
            logger.info(
                f"[CHAT_MAB_FLOW] 📊 REWARD UPDATE START | user={user_id} | "
                f"agent={agent_type} | decision={decision_id} | "
                f"explicit_rating={explicit_rating_value:.3f} | final_reward={final_reward:.3f}"
            )
            
            # SDK handles Bayesian update computation
            # Pass reward directly (not signals) - SDK will compute Bayesian update
            # Merge metadata with rating (preserve feedback_id and feedback_text if provided)
            update_metadata = metadata or {}
            update_metadata["rating"] = int(round(explicit_rating_value * 4.0 + 1))
            
            result = await runtime_update(
                system=system_name,
                user_id=user_id,
                decision_id=decision_id,
                reward=final_reward,  # Pass reward directly (simplified - no signal aggregation)
                metadata=update_metadata,  # Include rating + feedback_id + feedback_text
            )
            
            success = bool(result.get("success", True))
            
            reward_value = result.get('reward', final_reward)
            logger.info(
                f"[CHAT_MAB_FLOW] 📊 REWARD UPDATED | user={user_id} | agent={agent_type} | "
                f"decision={decision_id} | reward={reward_value:.3f} | success={success}"
            )
            
            return success
        except Exception as e:
            logger.error(
                f"[AdaptiveModelSelector] UPDATE FAILED | user={user_id} | agent={agent_type} | "
                f"decision={decision_id} | error={e}",
                exc_info=True
            )
            return False


# Singleton instance
adaptive_model_selector = AdaptiveModelSelector()

