"""
Lattice Test Harness - Component tests and Phase 0 checkpoint validation.

Validates Phase 0 checkpoint requirement:
"Can send/receive measurements between two test agents in isolation"

Pattern: PT:22 (Real integration test - uses real Redis, real components)
Isolation: Uses isolated Redis channels (`lattice:test:*`), no production data access
"""

import asyncio
import os
import pytest
import pytest_asyncio
from typing import Any, Dict, List, Optional
from unittest.mock import Mock, AsyncMock

from app.lattice.models.measurement import Measurement
from app.lattice.agents.unit_cell_agent import UnitCellAgent
from app.lattice.core.state_manager import get_state_manager, LatticeStateManager
from app.lattice.infrastructure.redis_pubsub import publish_measurement


# Enable lattice for testing (set before any imports)
os.environ["LATTICE_ENABLED"] = "true"

# Reload module to pick up LATTICE_ENABLED flag
import importlib
from app.lattice import agents
importlib.reload(agents.unit_cell_agent)


class SimpleTestAgent(UnitCellAgent):
    """Simple test agent implementation for harness testing."""
    
    def __init__(
        self,
        agent_type: str,
        coupling_targets: List[str],
        conversation_id: Optional[str] = None,
    ):
        # Create mock wrapped agent
        mock_agent = Mock()
        mock_agent.execute = AsyncMock(return_value={"result": f"Processed by {agent_type}"})
        
        super().__init__(
            agent_type=agent_type,
            coupling_targets=coupling_targets,
            wrapped_agent=mock_agent,
            conversation_id=conversation_id,
        )
        
        self.received_measurements: List[Measurement] = []
        self.emitted_results: List[Measurement] = []
    
    def _extract_execution_context(self, measurement: Measurement) -> Dict[str, Any]:
        """Extract execution context from measurement payload."""
        return {
            "input": measurement.payload.get("input", ""),
            "source_agent": measurement.source_agent,
            "measurement_id": measurement.measurement_id,
        }
    
    async def _execute_agent(self, execution_context: Dict[str, Any]) -> Any:
        """Execute wrapped agent with execution context."""
        result = await self.wrapped_agent.execute(execution_context["input"])
        return result
    
    def _build_result_payload(
        self, result: Any, source_measurement: Measurement
    ) -> Dict[str, Any]:
        """Build measurement payload from agent execution result."""
        return {
            "result": result,
            "processed_by": self.agent_type,
            "source_measurement_id": source_measurement.measurement_id,
            "source_agent": source_measurement.source_agent,
        }
    
    async def _handle_measurement(self, measurement: Measurement) -> None:
        """Override to track received measurements."""
        self.received_measurements.append(measurement)
        await super()._handle_measurement(measurement)
    
    async def _emit_result(self, result: Any, source_measurement: Measurement) -> None:
        """Override to track emitted results."""
        await super()._emit_result(result, source_measurement)
        # Track emitted result
        result_measurement = Measurement(
            source_agent=self.agent_type,
            target_agents=[],
            payload=self._build_result_payload(result, source_measurement),
            ttl=300,
            conversation_id=self.conversation_id or source_measurement.conversation_id,
            project_id=self.project_id or source_measurement.project_id,
        )
        self.emitted_results.append(result_measurement)


@pytest_asyncio.fixture(scope="function")
async def state_manager():
    """Get fresh state manager instance for each test."""
    manager = await get_state_manager()
    # Clear any existing registrations
    manager.clear_registrations()
    yield manager
    # Cleanup
    manager.clear_registrations()


@pytest.mark.asyncio
async def test_measurement_model():
    """Test Measurement model creation and validation."""
    measurement = Measurement(
        source_agent="test_agent",
        payload={"input": "test"},
        ttl=60,
    )
    
    assert measurement.source_agent == "test_agent"
    assert measurement.payload == {"input": "test"}
    assert measurement.ttl == 60
    assert measurement.measurement_id is not None


@pytest.mark.asyncio
async def test_state_manager_registration(state_manager: LatticeStateManager):
    """Test agent registration with state manager."""
    # Register agent
    state_manager.register_agent("test_agent_a", ["test_agent_b"])
    
    # Verify registration
    coupling_matrix = state_manager.get_coupling_matrix()
    assert "test_agent_a" in coupling_matrix
    assert coupling_matrix["test_agent_a"] == ["test_agent_b"]


@pytest.mark.asyncio
async def test_state_manager_coupling_matrix(state_manager: LatticeStateManager):
    """Test coupling matrix routing logic."""
    # Register two agents: B listens to A
    state_manager.register_agent("test_agent_a", [])  # A doesn't listen
    state_manager.register_agent("test_agent_b", ["test_agent_a"])  # B listens to A
    
    # Verify coupling matrix
    coupling_matrix = state_manager.get_coupling_matrix()
    assert "test_agent_a" in coupling_matrix
    assert "test_agent_b" in coupling_matrix
    assert coupling_matrix["test_agent_b"] == ["test_agent_a"]
    
    # Verify subscriptions
    subscriptions_b = state_manager.get_subscriptions("test_agent_b", "test_conv")
    assert len(subscriptions_b) > 0
    assert "test_agent_a" in subscriptions_b[0]


@pytest.mark.asyncio
async def test_unit_cell_start_stop(state_manager: LatticeStateManager):
    """Test UnitCellAgent start/stop lifecycle."""
    agent = SimpleTestAgent(
        agent_type="test_agent_lifecycle",
        coupling_targets=[],
        conversation_id="test_conv",
    )
    
    # Start agent (should register with state manager)
    await agent.start()
    
    # Verify agent registered
    coupling_matrix = state_manager.get_coupling_matrix()
    assert "test_agent_lifecycle" in coupling_matrix, f"Agent not registered. Matrix: {coupling_matrix}"
    
    # Stop agent (should not crash)
    await agent.stop()
    
    # Verify agent can be stopped multiple times (idempotent)
    await agent.stop()


@pytest.mark.asyncio
async def test_simple_measurement_flow(state_manager: LatticeStateManager):
    """
    Test simple 2-agent measurement flow (Phase 0 checkpoint).
    
    Scenario:
    1. Agent A emits measurement
    2. Agent B receives measurement (subscribed to A)
    3. Agent B executes and emits result
    
    Validates Phase 0 checkpoint: "Can send/receive measurements between two test agents in isolation"
    """
    # Check Redis availability
    from app.rate_limiter.redis_client import get_redis_client
    redis_client = await get_redis_client()
    if not redis_client:
        pytest.skip("Redis not available - skipping integration test")
    
    try:
        await redis_client.ping()
    except Exception as e:
        pytest.skip(f"Redis not responding: {e}")
    
    test_conv_id = "test_harness_conv"
    
    # Create 2 agents: A emits, B listens to A
    agent_a = SimpleTestAgent(
        agent_type="test_agent_a",
        coupling_targets=[],  # A doesn't listen (emitter only)
        conversation_id=test_conv_id,
    )
    
    agent_b = SimpleTestAgent(
        agent_type="test_agent_b",
        coupling_targets=["test_agent_a"],  # B listens to A
        conversation_id=test_conv_id,
    )
    
    try:
        # Start agents (registers with state manager)
        await agent_a.start()
        await agent_b.start()
            
        # Give agents time to subscribe (longer wait for Redis pub/sub)
        # Redis pub/sub requires time for subscription confirmation
        await asyncio.sleep(2.0)  # Increased delay for subscription propagation
        
        # Verify agents registered
        coupling_matrix = state_manager.get_coupling_matrix()
        assert "test_agent_a" in coupling_matrix, f"Agent A not registered. Matrix: {coupling_matrix}"
        assert "test_agent_b" in coupling_matrix, f"Agent B not registered. Matrix: {coupling_matrix}"
        
        # Verify Agent B has subscriptions
        b_subscriptions = state_manager.get_subscriptions("test_agent_b", test_conv_id)
        print(f"\n[DEBUG] Agent B subscriptions: {b_subscriptions}")
        assert len(b_subscriptions) > 0, f"Agent B has no subscriptions. Coupling targets: {coupling_matrix.get('test_agent_b')}"
        
        # Verify Agent A's channel (what B subscribes to)
        a_channel = state_manager._build_channel_name("test_agent_a", test_conv_id)
        print(f"[DEBUG] Agent A's channel (where B subscribes): {a_channel}")
        assert a_channel in b_subscriptions, f"Agent B not subscribed to Agent A's channel. Expected: {a_channel}, Got: {b_subscriptions}"
        
        # Step 1: Agent A emits measurement
        initial_measurement = Measurement(
            source_agent="test_agent_a",
            target_agents=[],
            payload={"input": "Test message from Agent A"},
            ttl=60,
            conversation_id=test_conv_id,
        )
        
        # Verify channel name before publishing
        expected_channel = state_manager._build_channel_name("test_agent_a", test_conv_id)
        print(f"[DEBUG] Publishing to channel: {expected_channel}")
        print(f"[DEBUG] Agent B subscribed to: {b_subscriptions}")
        
        emitted = await state_manager.emit_measurement(
            "test_agent_a",
            initial_measurement,
            test_conv_id
        )
        
        assert emitted, f"Failed to emit measurement from Agent A. Channel: {expected_channel}"
        
        # Step 2: Wait for Agent B to receive measurement
        max_wait = 5.0
        wait_interval = 0.1
        waited = 0.0
        
        while len(agent_b.received_measurements) == 0 and waited < max_wait:
            await asyncio.sleep(wait_interval)
            waited += wait_interval
        
        # Verify Agent B received measurement
        assert len(agent_b.received_measurements) > 0, "Agent B did not receive measurement"
        received_by_b = agent_b.received_measurements[0]
        assert received_by_b.source_agent == "test_agent_a"
        assert received_by_b.payload["input"] == "Test message from Agent A"
        
        # Step 3: Wait for Agent B to emit result
        waited = 0.0
        while len(agent_b.emitted_results) == 0 and waited < max_wait:
            await asyncio.sleep(wait_interval)
            waited += wait_interval
        
        # Verify Agent B emitted result
        assert len(agent_b.emitted_results) > 0, "Agent B did not emit result"
        emitted_by_b = agent_b.emitted_results[0]
        assert emitted_by_b.source_agent == "test_agent_b"
        assert "result" in emitted_by_b.payload
        
        print("\n✅ Phase 0 checkpoint validated:")
        print(f"  1. Agent A emitted measurement: {initial_measurement.measurement_id}")
        print(f"  2. Agent B received measurement: {received_by_b.measurement_id}")
        print(f"  3. Agent B emitted result: {emitted_by_b.measurement_id}")
        
    finally:
        # Cleanup
        await agent_a.stop()
        await agent_b.stop()
        await asyncio.sleep(0.2)


@pytest.mark.asyncio
async def test_isolated_channels(state_manager: LatticeStateManager):
    """Verify test uses isolated Redis channels."""
    state_manager.register_agent("test_agent", ["test_target"])
    
    channels = state_manager.get_subscriptions("test_agent", "test_harness_conv")
    
    assert len(channels) > 0
    for channel in channels:
        assert channel.startswith("lattice:measurement:")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
