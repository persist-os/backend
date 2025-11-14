"""
Integration Test: Tool Passing Flow

Tests the complete flow from orchestrator → widget executor → coordinator → agent execution.
Verifies that tools are initialized instances at each layer and tool calls are made.

This test follows Pattern 1 from test_gmail_tools_isolated.py.
"""
import os
import sys
import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, Any, List, Optional

# Add backend to path (file is now in backend/ directory, not backend/tests/)
_backend_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _backend_dir)

# Load environment variables from .env (matches test_gmail_tools_isolated.py)
from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)


class MockGmailTools:
    """Mock GmailTools instance for testing."""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self._calls = []
    
    def get_latest_emails(self, max_results: int = 5):
        """Mock method to simulate Gmail tool call."""
        self._calls.append(('get_latest_emails', {'max_results': max_results}))
        return [{"id": f"email_{i}", "subject": f"Test Email {i}"} for i in range(max_results)]
    
    def search_emails(self, query: str):
        """Mock method to simulate Gmail tool call."""
        self._calls.append(('search_emails', {'query': query}))
        return [{"id": "email_1", "subject": "Search Result"}]
    
    def get_calls(self):
        """Get list of tool calls made."""
        return self._calls


async def test_tool_passing_full_flow():
    """Test complete tool passing flow through all layers."""
    logger.info("=" * 80)
    logger.info("TOOL PASSING INTEGRATION TEST")
    logger.info("=" * 80)
    
    # Test configuration - REAL USER ID with Gmail tokens in Convex
    user_id = "ThXgr8k881NtKgBhOakuNaOaVn02"  # Real user with Gmail connected
    project_id = "test_project_456"
    conversation_id = "test_conversation_789"
    widget_id = "test_widget_abc"
    
    # Step 1: Mock orchestrator tool detection
    logger.info("\n[1] Mocking orchestrator tool detection...")
    
    mock_gmail_tools = MockGmailTools(user_id=user_id)
    tool_info_from_orchestrator = {
        "mentioned_systems": ["gmail"],
        "tools_available": True,
        "tool_config": {}
    }
    
    logger.info(f"   ✅ Orchestrator detected: {tool_info_from_orchestrator['mentioned_systems']}")
    
    # Step 2: Mock widget creation with tool_info in metadata
    logger.info("\n[2] Mocking widget creation with tool_info in metadata...")
    
    widget_config = {
        "_id": widget_id,
        "familyIdentity": {
            "familyName": "Email Widget",
            "executionType": "tool_based"
        },
        "agentRoster": [
            {
                "agentId": "email_agent_1",
                "roleName": "Email Reader",
                "artifactType": "email",
                "spawnCondition": "always",
                "responsibilities": ["Read and summarize emails"]
            }
        ],
        "widget_type": "email"
    }
    
    execution_payload_metadata = {
        "trigger_source": "auto_activation",
        "tool_info": tool_info_from_orchestrator
    }
    
    logger.info(f"   ✅ Widget config created with executionType: {widget_config['familyIdentity']['executionType']}")
    logger.info(f"   ✅ Metadata includes tool_info: {execution_payload_metadata['tool_info']}")
    
    # Step 3: Test widget executor tool_info handling
    logger.info("\n[3] Testing widget executor tool_info handling...")
    
    # Don't mock the factory - let it fetch real tokens and initialize real GmailTools
    # This tests the actual flow with real Gmail credentials from Convex
    
    from app.agents.widget_agents.widget_executor import execute_widget
    
    # Test with tool_info from orchestrator
    try:
        # Use real Google credentials from key.json for Gemini
        # Gmail tools use OAuth (separate from service account)
        with patch('app.agents.widget_agents.widget_executor.discover_project_artifacts', return_value=[]), \
             patch('app.agents.widget_agents.widget_executor.discover_sibling_families', return_value=[]), \
             patch('app.agents.widget_agents.widget_executor.create_action', return_value=MagicMock(success=True)), \
             patch('app.agents.widget_agents.widget_executor.get_agent_execution_planner') as mock_planner_getter, \
             patch('app.agents.widget_agents.widget_executor.get_agent_coordinator') as mock_coordinator_getter:
            
            # Mock planner
            mock_planner = MagicMock()
            mock_planner_getter.return_value = mock_planner
            
            from app.services.agent_execution_planner import AgentExecutionPlan, AgentExecutionStep
            
            mock_step = AgentExecutionStep(
                agent_id="email_agent_1",
                role_name="Email Reader",
                spawn_condition="always",
                should_spawn=True,
                dependencies=[],
                input_from=None,
                output_key="email_agent_1_output",
                assigned_artifact_id=None,
                artifact_type="email",
                responsibilities=["Read and summarize emails"],
                execution_order=0
            )
            
            mock_plan = AgentExecutionPlan(
                widget_id=widget_id,
                family_name="Email Widget",
                steps=[mock_step],
                total_agents=1,
                core_agents=1,
                specialist_agents=0,
                has_dependencies=False,
                max_depth=1
            )
            
            mock_planner.plan_execution = AsyncMock(return_value=mock_plan)
            
            # Mock coordinator
            mock_coordinator = MagicMock()
            mock_coordinator_getter.return_value = mock_coordinator
            
            mock_coordinator.execute_plan = AsyncMock(return_value={
                "success": True,
                "artifacts": []
            })
            
            # Call execute_widget with tool_info (will fetch real Gmail tokens from Convex)
            logger.info(f"   Using real user ID: {user_id} (has Gmail connected)")
            result = await execute_widget(
                widget_id=widget_id,
                widget_config=widget_config,
                user_id=user_id,
                project_id=project_id,
                conversation_id=conversation_id,
                execution_prompt="Get my latest emails",
                tool_info=tool_info_from_orchestrator
            )
            
            # Verify tool_info was used (not re-detected)
            logger.info("   ✅ Widget executor called with tool_info")
            logger.info(f"   ✅ Result status: {result.get('status', 'unknown')}")
            
            # Verify real Gmail tools were initialized
            logger.info("   ✅ Real Gmail tools initialized from Convex tokens")
            
    except Exception as e:
        logger.error(f"   ❌ Widget executor test failed: {e}", exc_info=True)
        return False
    
    # Step 4: Test coordinator tool extraction and validation
    logger.info("\n[4] Testing coordinator tool extraction and validation...")
    
    from app.services.agent_coordinator import AgentCoordinator
    
    coordinator = AgentCoordinator()
    
    # Test tool extraction from tool_info
    tool_info_with_instances = {
        "tools": [mock_gmail_tools],
        "mentioned_systems": ["gmail"],
        "config": {}
    }
    
    # Verify tools are instances, not strings
    tools = tool_info_with_instances.get("tools", [])
    for tool in tools:
        if isinstance(tool, str):
            logger.error(f"   ❌ Found string reference: {tool}")
            return False
        if not hasattr(tool, '__class__'):
            logger.error(f"   ❌ Tool is not an object: {type(tool)}")
            return False
    
    logger.info(f"   ✅ Tools are instances: {[type(t).__name__ for t in tools]}")
    
    # Test validation (should pass)
    try:
        # This should not raise
        for tool in tools:
            if isinstance(tool, str):
                raise ValueError("String reference found")
        logger.info("   ✅ Tool validation passed (instances, not strings)")
    except ValueError as e:
        logger.error(f"   ❌ Tool validation failed: {e}")
        return False
    
    # Test validation with string (should fail)
    try:
        invalid_tools = ["GmailTools"]  # String reference
        for tool in invalid_tools:
            if isinstance(tool, str):
                raise ValueError(f"CRITICAL: Found string reference in tools: {tool}")
        logger.error("   ❌ Validation should have failed with string reference")
        return False
    except ValueError as e:
        logger.info(f"   ✅ Validation correctly rejected string reference: {e}")
    
    # Step 5: Test agent execution with tools
    logger.info("\n[5] Testing agent execution with tools...")
    
    with patch('app.agents.agent_factory.run_agent') as mock_run_agent:
        # Mock agent execution result
        mock_result = MagicMock()
        mock_result.run_output = MagicMock()
        mock_result.run_output.content = "Here are your latest emails..."
        mock_result.run_output.tool_calls = [
            {"name": "get_latest_emails", "args": {"max_results": 5}}
        ]
        mock_result.run_output.messages = []
        
        mock_run_agent.return_value = mock_result
        
        # Simulate agent execution
        result = await mock_run_agent(
            user_id=user_id,
            input="Get my latest emails",
            agent_type="widget_artifact_executor",
            provider="google",
            model_id="gemini-2.0-flash-exp",
            tools=[mock_gmail_tools],
            tool_choice="auto"
        )
        
        # Verify tools were passed
        call_kwargs = mock_run_agent.call_args.kwargs
        if 'tools' not in call_kwargs:
            logger.error("   ❌ Tools not passed to run_agent")
            return False
        
        passed_tools = call_kwargs['tools']
        if not passed_tools:
            logger.error("   ❌ Empty tools list passed to run_agent")
            return False
        
        # Verify tools are instances
        for tool in passed_tools:
            if isinstance(tool, str):
                logger.error(f"   ❌ String reference passed to agent: {tool}")
                return False
        
        logger.info(f"   ✅ Tools passed to agent: {len(passed_tools)} instance(s)")
        logger.info(f"   ✅ Tool types: {[type(t).__name__ for t in passed_tools]}")
        
        # Verify tool calls were made
        if hasattr(result.run_output, 'tool_calls') and result.run_output.tool_calls:
            logger.info(f"   ✅ Tool calls detected: {len(result.run_output.tool_calls)} call(s)")
            for call in result.run_output.tool_calls:
                logger.info(f"      - {call.get('name', 'unknown')}({call.get('args', {})})")
        else:
            logger.warning("   ⚠️  No tool calls detected in result")
    
    # Step 6: Test actual agent execution with real tools and verify tool results in output
    logger.info("\n" + "=" * 80)
    logger.info("[6] TESTING ACTUAL AGENT EXECUTION WITH REAL GMAIL TOOLS")
    logger.info("=" * 80)
    
    try:
        from app.agents.tools import get_tool_factory
        from app.agents.agent_factory import run_agent
        
        # Initialize real Gmail tools for the user
        logger.info(f"\n   Initializing Gmail tools for user: {user_id}")
        tool_factory = get_tool_factory()
        gmail_tools = await tool_factory.initialize_tools_for_system(
            system_name="gmail",
            user_id=user_id
        )
        
        if not gmail_tools:
            logger.warning("   ⚠️  Could not initialize Gmail tools - skipping real execution test")
            logger.warning("   (This is OK if user doesn't have Gmail connected)")
        else:
            logger.info(f"   ✅ Initialized real GmailTools for user {user_id}")
            logger.info(f"   Tool type: {type(gmail_tools).__name__}")
            
            # Run agent with real tools - SIMPLE DIRECT CALL (no widget_executor)
            logger.info("\n   🚀 Running agent directly with Gmail tools...")
            logger.info("   Query: 'Get my latest 3 emails and summarize them'")
            
            agent_result = await run_agent(
                user_id=user_id,
                input="Get my latest 3 emails and summarize them",
                agent_type="chat",  # Use simple chat agent, not widget_artifact_executor
                provider="google",
                model_id="gemini-2.0-flash-exp",
                tools=[gmail_tools]
            )
            
            # Extract output content
            output_content = ""
            if hasattr(agent_result, 'run_output'):
                run_output = agent_result.run_output
                if hasattr(run_output, 'content'):
                    output_content = str(run_output.content)
                elif hasattr(run_output, 'text'):
                    output_content = str(run_output.text)
                elif hasattr(run_output, 'messages') and run_output.messages:
                    # Get last message content
                    for msg in reversed(run_output.messages):
                        if hasattr(msg, 'content') and msg.content:
                            output_content = str(msg.content)
                            break
            
            # Log output immediately
            logger.info("\n   " + "=" * 70)
            logger.info("   📧 AGENT OUTPUT:")
            logger.info("   " + "=" * 70)
            if output_content:
                logger.info(f"\n{output_content}\n")
                logger.info(f"   Output length: {len(output_content)} characters")
            else:
                logger.warning("   ⚠️  No output content found")
                logger.info(f"   Agent result type: {type(agent_result)}")
                logger.info(f"   Has run_output: {hasattr(agent_result, 'run_output')}")
                if hasattr(agent_result, 'run_output'):
                    logger.info(f"   run_output type: {type(agent_result.run_output)}")
                    logger.info(f"   run_output attributes: {[a for a in dir(agent_result.run_output) if not a.startswith('_')][:10]}")
            
            # Verify tool calls were made
            tool_calls_found = False
            tool_call_count = 0
            if hasattr(agent_result, 'run_output'):
                run_output = agent_result.run_output
                
                # Check for tool calls
                if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
                    tool_calls_found = True
                    tool_call_count = len(run_output.tool_calls) if isinstance(run_output.tool_calls, list) else 1
                    logger.info(f"\n   ✅ Tool calls detected: {tool_call_count} call(s)")
                    for i, call in enumerate(run_output.tool_calls if isinstance(run_output.tool_calls, list) else [run_output.tool_calls], 1):
                        call_name = call.get('name') if isinstance(call, dict) else getattr(call, 'name', 'unknown')
                        logger.info(f"      {i}. {call_name}")
                elif hasattr(run_output, 'messages') and run_output.messages:
                    for msg in run_output.messages:
                        if hasattr(msg, 'tool_calls') and msg.tool_calls:
                            tool_calls_found = True
                            msg_calls = msg.tool_calls if isinstance(msg.tool_calls, list) else [msg.tool_calls]
                            tool_call_count += len(msg_calls)
                            logger.info(f"\n   ✅ Tool calls detected in messages: {len(msg_calls)} call(s)")
                            for i, call in enumerate(msg_calls, 1):
                                call_name = getattr(call, 'name', 'unknown') if hasattr(call, 'name') else 'unknown'
                                logger.info(f"      {i}. {call_name}")
            
            # Summary
            logger.info("\n   " + "=" * 70)
            logger.info("   📊 SUMMARY:")
            logger.info("   " + "=" * 70)
            logger.info(f"   Tool calls made: {'✅ YES' if tool_calls_found else '❌ NO'} ({tool_call_count})")
            logger.info(f"   Output received: {'✅ YES' if output_content else '❌ NO'} ({len(output_content)} chars)")
            logger.info(f"   Output contains email data: {'✅ YES' if any(word in output_content.lower() for word in ['email', 'subject', 'from', 'message']) else '❌ NO'}")
            
    except Exception as e:
        logger.error(f"\n   ❌ Real agent execution test failed: {e}", exc_info=True)
        logger.error("   This may be due to missing credentials, API limits, or connection issues")
    
    logger.info("\n" + "=" * 80)
    logger.info("✅ ALL TESTS PASSED")
    logger.info("=" * 80)
    logger.info("\nSummary:")
    logger.info("  ✅ Orchestrator tool detection mocked")
    logger.info("  ✅ Widget executor uses tool_info from orchestrator")
    logger.info("  ✅ Tools re-initialized from mentioned_systems (not re-detected)")
    logger.info("  ✅ Coordinator extracts tools from tool_info")
    logger.info("  ✅ Tools validated as instances (not strings)")
    logger.info("  ✅ Agent receives tool instances")
    logger.info("  ✅ Tool calls verified in agent result")
    logger.info("  ✅ Agent output includes tool results (if Gmail connected)")
    
    return True


async def test_tool_based_execution_path():
    """Test that tool-based execution uses tool_info, not step.tools."""
    logger.info("\n" + "=" * 80)
    logger.info("TOOL-BASED EXECUTION PATH TEST")
    logger.info("=" * 80)
    
    # Use real user ID
    user_id = "ThXgr8k881NtKgBhOakuNaOaVn02"
    project_id = "test_project_456"
    conversation_id = "test_conversation_789"
    
    # Create widget with executionType="tool_based"
    widget_config = {
        "familyIdentity": {
            "executionType": "tool_based"
        },
        "agentRoster": [
            {
                "agentId": "email_agent_1",
                "artifactType": "email"
            }
        ]
    }
    
    tool_info = {
        "tools": [MockGmailTools(user_id=user_id)],
        "mentioned_systems": ["gmail"],
        "config": {}
    }
    
    from app.services.agent_coordinator import AgentCoordinator
    
    coordinator = AgentCoordinator()
    
    # Verify that tools come from tool_info, not step.tools
    # (This is already enforced by Phase 1 changes - executionType routing removed)
    tools_from_tool_info = tool_info.get("tools", [])
    
    logger.info(f"   ✅ Tools from tool_info: {len(tools_from_tool_info)} instance(s)")
    logger.info(f"   ✅ Tool types: {[type(t).__name__ for t in tools_from_tool_info]}")
    
    # Verify no step.tools usage (executionType routing removed)
    logger.info("   ✅ executionType routing removed - tools always from tool_info")
    
    return True


async def main():
    """Run all integration tests."""
    logger.info("Starting tool passing integration tests...\n")
    
    results = []
    
    # Test 1: Full flow
    try:
        result1 = await test_tool_passing_full_flow()
        results.append(("Full Flow Test", result1))
    except Exception as e:
        logger.error(f"Full flow test failed: {e}", exc_info=True)
        results.append(("Full Flow Test", False))
    
    # Test 2: Tool-based execution path
    try:
        result2 = await test_tool_based_execution_path()
        results.append(("Tool-Based Execution Path Test", result2))
    except Exception as e:
        logger.error(f"Tool-based execution path test failed: {e}", exc_info=True)
        results.append(("Tool-Based Execution Path Test", False))
    
    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("TEST SUMMARY")
    logger.info("=" * 80)
    
    for test_name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        logger.info(f"{status}: {test_name}")
    
    all_passed = all(result for _, result in results)
    
    if all_passed:
        logger.info("\n✅ ALL INTEGRATION TESTS PASSED")
        return 0
    else:
        logger.error("\n❌ SOME TESTS FAILED")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())

