"""Lattice state manager for coordinating inter-agent measurements."""

import asyncio
import logging
from typing import Dict, List, Optional, Set
from collections import defaultdict

from app.lattice.models.measurement import Measurement
from app.lattice.infrastructure.redis_pubsub import (
    publish_measurement,
    subscribe_to_channels,
    unsubscribe_from_channels,
)

logger = logging.getLogger(__name__)


class LatticeStateManager:
    """
    Manages lattice state and coordinates measurement publishing/subscribing.
    
    Maintains coupling matrix (agent -> list of agents it listens to) and
    routes measurements based on coupling relationships.
    
    Pattern: Singleton (one instance per process), thread-safe initialization.
    """
    
    def __init__(self):
        """Initialize state manager (lazy initialization)."""
        self._coupling_matrix: Dict[str, List[str]] = {}  # agent -> list of agents it listens to
        self._active_subscriptions: Dict[str, Set[str]] = defaultdict(set)  # agent -> set of subscribed channels
        self._initialization_lock = asyncio.Lock()
        self._initialized = False
    
    async def initialize(self) -> None:
        """Initialize state manager (thread-safe)."""
        if self._initialized:
            return
        
        async with self._initialization_lock:
            if self._initialized:
                return
            
            logger.info("[LATTICE_STATE] Initializing LatticeStateManager")
            self._initialized = True
    
    def register_agent(self, agent_type: str, coupling_targets: List[str]) -> None:
        """
        Register an agent with its coupling targets.
        
        Args:
            agent_type: Type/name of the agent
            coupling_targets: List of agent types this agent listens to (empty = no coupling)
        
        Raises:
            ValueError: If coupling matrix validation fails (cycle detected)
        """
        if not self._initialized:
            logger.warning(f"[LATTICE_STATE] State manager not initialized, auto-initializing")
            # Note: Can't await in sync method, but this is OK for registration
            # Actual initialization happens on first async operation
        
        # Update coupling matrix
        self._coupling_matrix[agent_type] = coupling_targets.copy()
        logger.info(
            f"[LATTICE_STATE] Registered agent '{agent_type}' with coupling targets: {coupling_targets}"
        )
        
        # Validate coupling matrix (detect cycles)
        if not self.validate_coupling_matrix():
            # Revert registration
            del self._coupling_matrix[agent_type]
            raise ValueError(
                f"Coupling matrix validation failed: cycle detected after registering '{agent_type}'"
            )
    
    async def emit_measurement(
        self,
        agent_type: str,
        measurement: Measurement,
        conversation_id: Optional[str] = None
    ) -> bool:
        """
        Emit measurement from an agent, routing to appropriate channels based on coupling matrix.
        
        Args:
            agent_type: Type/name of the agent emitting the measurement
            measurement: Measurement instance to emit
            conversation_id: Optional conversation ID for channel routing
        
        Returns:
            bool: True if measurement was published successfully, False otherwise
        """
        await self.initialize()
        
        # Determine target channel based on coupling matrix
        # Find all agents that listen to this agent type
        # CRITICAL: Publish to SOURCE agent's channel (not listener's channel)
        # Listeners subscribe to source's channel, so we publish to source's channel
        
        # Check if any agents listen to this agent type
        has_listeners = False
        for listener_agent, coupling_targets in self._coupling_matrix.items():
            if agent_type in coupling_targets:
                has_listeners = True
                break
        
        if not has_listeners:
            logger.debug(
                f"[LATTICE_STATE] No coupling targets found for agent '{agent_type}', "
                f"measurement not routed"
            )
            return False
        
        # Build channel name for SOURCE agent (not listener)
        # Listeners subscribe to source's channel, so publish to source's channel
        channel = self._build_channel_name(agent_type, conversation_id)
        
        logger.debug(
            f"[LATTICE_STATE] Publishing measurement {measurement.measurement_id} "
            f"from '{agent_type}' to channel '{channel}'"
        )
        
        # Publish to source agent's channel (listeners already subscribed)
        published = await publish_measurement(channel, measurement)
        if published:
            logger.info(
                f"[LATTICE_STATE] Published measurement {measurement.measurement_id} "
                f"from '{agent_type}' to channel '{channel}'"
            )
            return True
        else:
            logger.warning(
                f"[LATTICE_STATE] Failed to publish measurement {measurement.measurement_id} "
                f"to channel '{channel}'"
            )
            return False
    
    def get_subscriptions(self, agent_type: str, conversation_id: Optional[str] = None) -> List[str]:
        """
        Get list of channels an agent should subscribe to based on coupling matrix.
        
        Args:
            agent_type: Type/name of the agent
            conversation_id: Optional conversation ID for channel routing
        
        Returns:
            List of channel names the agent should subscribe to
        """
        if agent_type not in self._coupling_matrix:
            logger.debug(f"[LATTICE_STATE] Agent '{agent_type}' not registered, no subscriptions")
            return []
        
        coupling_targets = self._coupling_matrix[agent_type]
        if not coupling_targets:
            logger.debug(f"[LATTICE_STATE] Agent '{agent_type}' has no coupling targets")
            return []
        
        # Build channels for each coupling target
        channels = [
            self._build_channel_name(target_agent, conversation_id)
            for target_agent in coupling_targets
        ]
        
        logger.debug(
            f"[LATTICE_STATE] Agent '{agent_type}' should subscribe to channels: {channels}"
        )
        return channels
    
    def validate_coupling_matrix(self) -> bool:
        """
        Validate coupling matrix for cycles (deadlock prevention).
        
        Uses DFS to detect cycles in the coupling graph.
        
        Returns:
            bool: True if valid (no cycles), False if cycle detected
        """
        if not self._coupling_matrix:
            return True  # Empty matrix is valid
        
        # Build directed graph: agent -> list of agents it listens to
        graph: Dict[str, List[str]] = {}
        all_agents: Set[str] = set()
        
        for agent, targets in self._coupling_matrix.items():
            all_agents.add(agent)
            graph[agent] = targets.copy()
            all_agents.update(targets)
        
        # Initialize graph for agents with no outgoing edges
        for agent in all_agents:
            if agent not in graph:
                graph[agent] = []
        
        # DFS-based cycle detection
        visited: Set[str] = set()
        rec_stack: Set[str] = set()  # Recursion stack (currently visiting)
        
        def has_cycle(node: str) -> bool:
            """Check if there's a cycle starting from node."""
            visited.add(node)
            rec_stack.add(node)
            
            # Check all neighbors
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    if has_cycle(neighbor):
                        return True
                elif neighbor in rec_stack:
                    # Back edge detected - cycle found
                    logger.error(
                        f"[LATTICE_STATE] Cycle detected in coupling matrix: "
                        f"{node} -> {neighbor} (back edge)"
                    )
                    return True
            
            rec_stack.remove(node)
            return False
        
        # Check all components of the graph
        for agent in all_agents:
            if agent not in visited:
                if has_cycle(agent):
                    logger.error(
                        f"[LATTICE_STATE] Coupling matrix validation failed: cycle detected"
                    )
                    return False
        
        logger.debug("[LATTICE_STATE] Coupling matrix validation passed (no cycles)")
        return True
    
    def _build_channel_name(self, agent_type: str, conversation_id: Optional[str] = None) -> str:
        """
        Build Redis channel name for agent.
        
        Format: `lattice:measurement:{agent_type}:{conversation_id}`
        If conversation_id is None, uses 'default' as fallback.
        """
        conv_id = conversation_id or "default"
        return f"lattice:measurement:{agent_type}:{conv_id}"
    
    def get_coupling_matrix(self) -> Dict[str, List[str]]:
        """Get current coupling matrix (read-only copy)."""
        return {agent: targets.copy() for agent, targets in self._coupling_matrix.items()}
    
    def clear_registrations(self) -> None:
        """Clear all agent registrations (for testing)."""
        self._coupling_matrix.clear()
        self._active_subscriptions.clear()
        logger.info("[LATTICE_STATE] Cleared all agent registrations")


# Singleton instance
_state_manager: Optional[LatticeStateManager] = None
_state_manager_lock = asyncio.Lock()


async def get_state_manager() -> LatticeStateManager:
    """Get singleton state manager instance."""
    global _state_manager
    
    if _state_manager is not None:
        return _state_manager
    
    async with _state_manager_lock:
        if _state_manager is None:
            _state_manager = LatticeStateManager()
            await _state_manager.initialize()
        return _state_manager

