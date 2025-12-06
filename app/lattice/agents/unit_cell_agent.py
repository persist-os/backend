"""UnitCellAgent base class for reactive agent coordination."""

import asyncio
import json
import logging
import os
from typing import Any, Callable, Dict, List, Literal, Optional
from abc import ABC, abstractmethod

from app.lattice.models.measurement import Measurement
from app.lattice.core.state_manager import get_state_manager

logger = logging.getLogger(__name__)

# Feature flag: LATTICE_ENABLED (default: False - disabled in production)
LATTICE_ENABLED = os.getenv("LATTICE_ENABLED", "false").lower() == "true"


class UnitCellAgent(ABC):
    """
    Base class for reactive agent coordination via lattice measurements.
    
    Wraps existing agents without modification, adding reactive measurement handling:
    - Subscribes to channels based on coupling matrix (channel mode)
    - Subscribes to patterns for listening to all channels of agent type (pattern mode)
    - Triggers agent execution on measurement receipt
    - Emits measurements after agent execution
    
    Pattern: Wrapper (no modification to wrapped agent), feature-flagged.
    """
    
    def __init__(
        self,
        agent_type: str,
        coupling_targets: List[str],
        wrapped_agent: Any,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None,
        subscription_mode: Literal["channel", "pattern"] = "channel",
        pattern: Optional[str] = None,
    ):
        """
        Initialize UnitCellAgent wrapper.
        
        Args:
            agent_type: Type/name of the agent
            coupling_targets: List of agent types this agent listens to
            wrapped_agent: Existing agent instance to wrap (no modification)
            conversation_id: Optional conversation ID for channel routing
            project_id: Optional project ID for context
            subscription_mode: "channel" for specific channels, "pattern" for pattern matching
            pattern: Redis pattern for pattern subscription (e.g., "lattice:measurement:chat:*")
        """
        self.agent_type = agent_type
        self.coupling_targets = coupling_targets
        self.wrapped_agent = wrapped_agent
        self.conversation_id = conversation_id
        self.project_id = project_id
        self.subscription_mode = subscription_mode
        self.pattern = pattern
        
        self._subscription_task: Optional[asyncio.Task] = None
        self._running = False
        self._state_manager = None
        self._pubsub = None
    
    async def start(self) -> None:
        """
        Start subscription loop and register agent with state manager.
        
        Only starts if LATTICE_ENABLED feature flag is True.
        Supports both channel-based and pattern-based subscription modes.
        """
        if not LATTICE_ENABLED:
            logger.debug(
                f"[UNITCELL] Lattice disabled, not starting subscription for '{self.agent_type}'"
            )
            return
        
        if self._running:
            logger.warning(f"[UNITCELL] Agent '{self.agent_type}' already running")
            return
        
        # Get state manager and register agent
        self._state_manager = await get_state_manager()
        try:
            self._state_manager.register_agent(self.agent_type, self.coupling_targets)
        except ValueError as e:
            logger.error(
                f"[UNITCELL] Failed to register agent '{self.agent_type}': {e}"
            )
            return
        
        # Start subscription loop based on mode
        self._running = True
        if self.subscription_mode == "pattern":
            if not self.pattern:
                logger.error(
                    f"[UNITCELL] Pattern subscription mode requires pattern parameter for '{self.agent_type}'"
                )
                return
            self._subscription_task = asyncio.create_task(self._pattern_subscription_loop())
            logger.info(
                f"[UNITCELL] Started pattern subscription loop for agent '{self.agent_type}' "
                f"(pattern: {self.pattern})"
            )
        else:
            self._subscription_task = asyncio.create_task(self._subscription_loop())
            logger.info(
                f"[UNITCELL] Started channel subscription loop for agent '{self.agent_type}' "
                f"(coupling targets: {self.coupling_targets})"
            )
    
    async def stop(self) -> None:
        """Stop subscription loop and cleanup."""
        if not self._running:
            return
        
        self._running = False
        
        if self._subscription_task:
            self._subscription_task.cancel()
            try:
                await self._subscription_task
            except asyncio.CancelledError:
                pass
        
        # Cleanup based on subscription mode
        if self.subscription_mode == "pattern":
            # Pattern subscription cleanup
            if self._pubsub and self.pattern:
                try:
                    await self._pubsub.punsubscribe(self.pattern)
                    await self._pubsub.close()
                except Exception as e:
                    logger.warning(f"[UNITCELL] Error closing pattern pub/sub: {e}")
                finally:
                    self._pubsub = None
        else:
            # Channel subscription cleanup
            if self._state_manager:
                channels = self._state_manager.get_subscriptions(
                    self.agent_type, self.conversation_id
                )
                if channels:
                    from app.lattice.infrastructure.redis_pubsub import unsubscribe_from_channels
                    await unsubscribe_from_channels(channels)
        
        logger.info(f"[UNITCELL] Stopped subscription loop for agent '{self.agent_type}'")
    
    async def _subscription_loop(self) -> None:
        """Channel-based subscription loop - listens for measurements and triggers agent execution."""
        if not self._state_manager:
            logger.error("[UNITCELL] State manager not initialized")
            return
        
        # Get channels to subscribe to
        channels = self._state_manager.get_subscriptions(
            self.agent_type, self.conversation_id
        )
        
        if not channels:
            logger.debug(
                f"[UNITCELL] No channels to subscribe to for agent '{self.agent_type}'"
            )
            return
        
        logger.info(
            f"[UNITCELL] Subscribing to channels: {channels} for agent '{self.agent_type}'"
        )
        
        # Subscribe and listen for measurements
        from app.lattice.infrastructure.redis_pubsub import subscribe_to_channels
        
        try:
            async for measurement in subscribe_to_channels(channels):
                if not self._running:
                    break
                
                # Handle measurement (triggers agent execution)
                await self._handle_measurement(measurement)
        except asyncio.CancelledError:
            logger.debug(f"[UNITCELL] Subscription loop cancelled for '{self.agent_type}'")
        except Exception as e:
            logger.error(
                f"[UNITCELL] Error in subscription loop for '{self.agent_type}': {e}",
                exc_info=True
            )
    
    async def _pattern_subscription_loop(self) -> None:
        """
        Pattern-based subscription loop using Redis PSUBSCRIBE.
        
        Listens to all channels matching the pattern (e.g., "lattice:measurement:chat:*").
        """
        from app.rate_limiter.redis_client import get_redis_client
        
        redis_client = await get_redis_client()
        if not redis_client:
            logger.error(
                f"[UNITCELL] Redis client unavailable, cannot start pattern subscription for '{self.agent_type}'"
            )
            return
        
        if not self.pattern:
            logger.error(f"[UNITCELL] Pattern not specified for '{self.agent_type}'")
            return
        
        # Create pub/sub client for pattern subscription
        self._pubsub = redis_client.pubsub()
        
        try:
            # Subscribe to pattern (listens to all matching channels)
            await self._pubsub.psubscribe(self.pattern)
            logger.info(f"[UNITCELL] Pattern subscribed: {self.pattern} for agent '{self.agent_type}'")
            
            # Listen for messages
            while self._running:
                try:
                    # Get message with timeout
                    message = await asyncio.wait_for(
                        self._pubsub.get_message(timeout=1.0), timeout=2.0
                    )
                    
                    if message is None:
                        continue
                    
                    # Handle subscription confirmation
                    if message["type"] == "psubscribe":
                        logger.debug(
                            f"[UNITCELL] Pattern subscription confirmed: {message['pattern']} "
                            f"for agent '{self.agent_type}'"
                        )
                        continue
                    
                    # Handle actual data messages
                    if message["type"] == "pmessage":
                        channel = (
                            message["channel"].decode()
                            if isinstance(message["channel"], bytes)
                            else message["channel"]
                        )
                        data = (
                            message["data"].decode()
                            if isinstance(message["data"], bytes)
                            else message["data"]
                        )
                        
                        try:
                            # Parse JSON and validate as Measurement
                            measurement_dict = json.loads(data)
                            measurement = Measurement.model_validate(measurement_dict)
                            logger.info(
                                f"[UNITCELL] Agent '{self.agent_type}' received measurement "
                                f"{measurement.measurement_id} from '{measurement.source_agent}' "
                                f"via channel '{channel}'"
                            )
                            
                            # Handle measurement (triggers agent execution)
                            await self._handle_measurement(measurement)
                            
                        except json.JSONDecodeError as e:
                            logger.error(
                                f"[UNITCELL] Invalid JSON in message from {channel} "
                                f"for agent '{self.agent_type}': {e}"
                            )
                            continue
                        except Exception as e:
                            logger.error(
                                f"[UNITCELL] Failed to parse measurement from {channel} "
                                f"for agent '{self.agent_type}': {e}",
                                exc_info=True
                            )
                            continue
                
                except asyncio.TimeoutError:
                    continue
                except Exception as e:
                    logger.error(
                        f"[UNITCELL] Error receiving message for agent '{self.agent_type}': {e}",
                        exc_info=True
                    )
                    await asyncio.sleep(1.0)
        
        except asyncio.CancelledError:
            logger.debug(f"[UNITCELL] Pattern subscription loop cancelled for '{self.agent_type}'")
        except Exception as e:
            logger.error(
                f"[UNITCELL] Fatal error in pattern subscription loop for '{self.agent_type}': {e}",
                exc_info=True
            )
        finally:
            try:
                if self._pubsub and self.pattern:
                    await self._pubsub.punsubscribe(self.pattern)
                    await self._pubsub.close()
            except Exception as e:
                logger.warning(f"[UNITCELL] Error closing pattern pub/sub for '{self.agent_type}': {e}")
            finally:
                self._pubsub = None
    
    async def _handle_measurement(self, measurement: Measurement) -> None:
        """
        Handle received measurement - triggers agent execution.
        
        Args:
            measurement: Received measurement from lattice
        """
        logger.info(
            f"[UNITCELL] Agent '{self.agent_type}' received measurement "
            f"{measurement.measurement_id} from '{measurement.source_agent}'"
        )
        
        try:
            # Extract execution context from measurement payload
            execution_context = self._extract_execution_context(measurement)
            
            # Execute wrapped agent
            result = await self._execute_agent(execution_context)
            
            # Emit result as measurement
            await self._emit_result(result, measurement)
            
        except Exception as e:
            logger.error(
                f"[UNITCELL] Error handling measurement {measurement.measurement_id}: {e}",
                exc_info=True
            )
    
    def _reconstruct_runoutput(self, run_output_data: Optional[Dict[str, Any]]) -> Any:
        """
        Reconstruct RunOutput-like object from serialized dict.
        
        Centralized utility for post-action agents that need to reconstruct
        RunOutput objects from measurement payloads.
        
        Args:
            run_output_data: Serialized RunOutput dict from measurement payload
            
        Returns:
            RunOutput-like object with .content attribute, or None if data is None
        """
        from app.utils.runoutput_utils import reconstruct_runoutput_from_dict
        return reconstruct_runoutput_from_dict(run_output_data)
    
    @abstractmethod
    def _extract_execution_context(self, measurement: Measurement) -> Dict[str, Any]:
        """
        Extract execution context from measurement payload.
        
        Subclasses must implement this to convert measurement payload
        into agent execution parameters.
        
        Args:
            measurement: Received measurement
            
        Returns:
            Dictionary of execution parameters for wrapped agent
        """
        pass
    
    @abstractmethod
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """
        Execute wrapped agent with execution context.
        
        Subclasses must implement this to call the wrapped agent
        with appropriate parameters.
        
        Args:
            execution_context: Execution parameters extracted from measurement
            
        Returns:
            Agent execution result
        """
        pass
    
    async def _emit_result(self, result: Any, source_measurement: Measurement) -> None:
        """
        Emit agent execution result as measurement to lattice.
        
        Args:
            result: Agent execution result
            source_measurement: Original measurement that triggered execution
        """
        if not self._state_manager:
            logger.warning("[UNITCELL] State manager not initialized, cannot emit result")
            return
        
        # Create measurement from result
        result_payload = self._build_result_payload(result, source_measurement)
        
        result_measurement = Measurement(
            source_agent=self.agent_type,
            target_agents=[],  # Broadcast (empty list)
            payload=result_payload,
            ttl=300,  # 5 minutes TTL
            conversation_id=self.conversation_id or source_measurement.conversation_id,
            project_id=self.project_id or source_measurement.project_id,
        )
        
        # Emit via state manager
        await self._state_manager.emit_measurement(
            self.agent_type,
            result_measurement,
            self.conversation_id or source_measurement.conversation_id
        )
        
        logger.debug(
            f"[UNITCELL] Emitted result measurement {result_measurement.measurement_id} "
            f"from agent '{self.agent_type}'"
        )
    
    @abstractmethod
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """
        Build measurement payload from agent execution result.
        
        Subclasses must implement this to convert agent result
        into measurement payload format.
        
        Args:
            result: Agent execution result
            source_measurement: Original measurement that triggered execution
            
        Returns:
            Dictionary payload for measurement
        """
        pass

