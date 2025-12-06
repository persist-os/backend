"""UnitCellAgent base class for reactive agent coordination."""

import asyncio
import logging
import os
from typing import Any, Callable, Dict, List, Optional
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
    - Subscribes to channels based on coupling matrix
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
    ):
        """
        Initialize UnitCellAgent wrapper.
        
        Args:
            agent_type: Type/name of the agent
            coupling_targets: List of agent types this agent listens to
            wrapped_agent: Existing agent instance to wrap (no modification)
            conversation_id: Optional conversation ID for channel routing
            project_id: Optional project ID for context
        """
        self.agent_type = agent_type
        self.coupling_targets = coupling_targets
        self.wrapped_agent = wrapped_agent
        self.conversation_id = conversation_id
        self.project_id = project_id
        
        self._subscription_task: Optional[asyncio.Task] = None
        self._running = False
        self._state_manager = None
    
    async def start(self) -> None:
        """
        Start subscription loop and register agent with state manager.
        
        Only starts if LATTICE_ENABLED feature flag is True.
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
        
        # Start subscription loop
        self._running = True
        self._subscription_task = asyncio.create_task(self._subscription_loop())
        logger.info(
            f"[UNITCELL] Started subscription loop for agent '{self.agent_type}' "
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
        
        # Unsubscribe from channels
        if self._state_manager:
            channels = self._state_manager.get_subscriptions(
                self.agent_type, self.conversation_id
            )
            if channels:
                from app.lattice.infrastructure.redis_pubsub import unsubscribe_from_channels
                await unsubscribe_from_channels(channels)
        
        logger.info(f"[UNITCELL] Stopped subscription loop for agent '{self.agent_type}'")
    
    async def _subscription_loop(self) -> None:
        """Main subscription loop - listens for measurements and triggers agent execution."""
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

