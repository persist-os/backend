"""
Agent Coordinator

Executes multi-agent plans with dependency management.

Flow:
1. Receive execution plan (from planner)
2. Execute agents in dependency order
3. Pass outputs between dependent agents
4. Aggregate final results
"""

import logging
import asyncio
import threading
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.models.agent_coordination import (
    AgentExecutionPlan,
    AgentExecutionStep,
    AgentOutput
)
from app.models.agent_invocation_models import ContextProfile
from app.models.artifact_registry import ArtifactRegistry
from app.models.artifacts import ARTIFACT_LAYOUTS  # Centralized layout mappings
from app.services.prompt_formatters import PromptFormatters
from app.agents.widget_agents.artifact_generator import generate_single_artifact
from app.agents.widget_agents.conversational_entity_factory import get_conversational_factory
from app.services.widget_prompt_generator import get_widget_prompt_generator
from app.services.prompt_query_service import PromptQueryService
from app.services.widget_context_coordinator import get_widget_context_coordinator
from app.agents.tool_selector import get_tool_selector
from app.services.tool_execution_service import get_tool_execution_service
from agno.tools import Toolkit

# Optional import - tool_mapper may not exist (legacy code path)
try:
    from app.services.tool_mapper import get_tool_instance
except ImportError:
    # tool_mapper doesn't exist - tools are now selected automatically via tool_selector
    get_tool_instance = None
from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note, get_latest_a2a_notes

logger = logging.getLogger(__name__)


def _format_tool_result(tool_result: Any) -> str:
    """
    Format tool result for logging, with special handling for email results.
    Matches the detailed formatting from test_gmail_tools_isolated.py.
    
    Args:
        tool_result: Tool result (can be dict, list, str, etc.)
    
    Returns:
        Formatted string representation of the result
    """
    if tool_result is None:
        return "None"
    
    # Handle string results (might be JSON)
    if isinstance(tool_result, str):
        try:
            import json
            tool_result_parsed = json.loads(tool_result)
            # Recursively format the parsed result
            return _format_tool_result(tool_result_parsed)
        except:
            # Not JSON, return string preview
            return f"{tool_result[:500]}..." if len(tool_result) > 500 else tool_result
    
    # Handle list results (like email lists)
    elif isinstance(tool_result, list):
        result_str = f"List with {len(tool_result)} item(s)"
        if len(tool_result) > 0:
            # Special handling for email lists
            first_item = tool_result[0]
            if isinstance(first_item, dict):
                # Try to identify email structure
                if 'subject' in first_item or 'from' in first_item or 'snippet' in first_item:
                    result_str += f" (Emails)"
                    result_str += f"\n      First email: {str(first_item)[:200]}..."
                else:
                    result_str += f"\n      First item keys: {list(first_item.keys())[:10]}"
                    result_str += f"\n      First item: {str(first_item)[:200]}..."
            else:
                result_str += f"\n      First item: {str(first_item)[:200]}..."
        return result_str
    
    # Handle dict results
    elif isinstance(tool_result, dict):
        result_str = f"Dict with keys: {list(tool_result.keys())[:10]}"
        # Try to identify email structure
        if 'emails' in tool_result:
            emails = tool_result.get('emails', [])
            if isinstance(emails, list):
                result_str += f"\n      Emails: {len(emails)} email(s)"
                if emails:
                    result_str += f"\n      First email: {str(emails[0])[:200]}..."
        elif 'subject' in tool_result or 'from' in tool_result:
            result_str += f"\n      Email preview: {str(tool_result)[:300]}..."
        else:
            result_str += f"\n      Preview: {str(tool_result)[:300]}..."
        return result_str
    
    # Fallback for other types
    else:
        result_str = str(tool_result)
        return f"{result_str[:500]}..." if len(result_str) > 500 else result_str


async def _extract_and_log_tool_calls(
    run_output: Any,
    agent_id: str,
    conversation_id: Optional[str],
    project_id: str,
    skip_a2a_posting: bool = False  # Phase 3: Allow skipping A2A posting (coordinator posts with richer metadata)
) -> List[Dict[str, Any]]:
    """
    Extract tool calls from run_output and log prominently with detailed results.
    Matches the detailed logging pattern from test_gmail_tools_isolated.py.
    
    Args:
        run_output: Agent run output with tool_calls attribute and/or messages
        agent_id: Agent identifier
        conversation_id: Conversation context
        project_id: Project context
        skip_a2a_posting: If True, skip A2A note posting (coordinator will post with richer metadata)
    
    Returns:
        List of tool call data dictionaries for A2A note storage
    """
    tool_calls_data = []
    tool_calls_found = 0
    tool_call_names = []
    
    try:
        # Check 1: Direct tool_calls attribute (agno v2.1+)
        if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
            tool_calls_list = list(run_output.tool_calls) if not isinstance(run_output.tool_calls, list) else run_output.tool_calls
            tool_calls_found = len(tool_calls_list)
            
            logger.info(f"[AGENT_COORD] 🔧 Found {tool_calls_found} tool call(s) on run_output.tool_calls for agent {agent_id}")
            
            # Extract each tool call
            for idx, tool_call in enumerate(tool_calls_list, 1):
                try:
                    # Extract tool call attributes (handle different agno versions)
                    tool_name = getattr(tool_call, 'name', None) or getattr(tool_call, 'function', {}).get('name', 'unknown') if hasattr(tool_call, 'function') else 'unknown'
                    tool_args = getattr(tool_call, 'args', None) or getattr(tool_call, 'arguments', None) or getattr(tool_call, 'function', {}).get('arguments', {}) if hasattr(tool_call, 'function') else {}
                    tool_result = getattr(tool_call, 'result', None)
                    tool_error = getattr(tool_call, 'error', None)
                    
                    # Handle string arguments (JSON parse if needed)
                    if isinstance(tool_args, str):
                        try:
                            import json
                            tool_args = json.loads(tool_args)
                        except:
                            pass
                    
                    tool_call_names.append(tool_name)
                    
                    # Log tool call details
                    logger.info(f"[AGENT_COORD] 🔧 Tool call {idx}/{tool_calls_found}: {tool_name}")
                    logger.info(f"[AGENT_COORD]    Args: {tool_args}")
                    
                    # Determine success
                    success = tool_error is None
                    
                    # Store result in structured format (preserve original structure)
                    tool_result_data = tool_result
                    if tool_result is not None:
                        # Try to preserve structure if it's JSON-serializable
                        try:
                            import json
                            # Test if it's JSON-serializable
                            json.dumps(tool_result)
                            tool_result_data = tool_result  # Keep original structure
                        except (TypeError, ValueError):
                            # Fallback to string if not serializable
                            tool_result_data = str(tool_result)
                    else:
                        tool_result_data = None
                    
                    # Prepare tool call data for A2A note
                    tool_call_data = {
                        "name": tool_name,
                        "args": tool_args,
                        "result": tool_result_data,  # Structured data (dict/list) or string
                        "resultType": type(tool_result).__name__ if tool_result is not None else None,  # Type hint for context formatting
                        "success": success,
                        "error": str(tool_error) if tool_error else None,
                        "timestamp": int(datetime.now().timestamp() * 1000)  # Milliseconds
                    }
                    tool_calls_data.append(tool_call_data)
                    
                    # Log result preview
                    if success:
                        logger.info(f"[AGENT_COORD]    ✅ Result: {_format_tool_result(tool_result)}")
                    else:
                        logger.warning(f"[AGENT_COORD]    ❌ Error: {tool_error}")
                        
                except Exception as e:
                    logger.error(
                        f"[AGENT_COORD] Error extracting tool call {idx}: {e}",
                        exc_info=True
                    )
        
        # Check 2: Tool calls in messages (agno v2.0 pattern) - also check for tool results
        if hasattr(run_output, 'messages') and run_output.messages:
            logger.info(f"[AGENT_COORD] 🔍 Checking {len(run_output.messages)} messages for tool calls and results...")
            
            for i, msg in enumerate(run_output.messages):
                msg_role = getattr(msg, 'role', 'unknown')
                
                # Check for tool calls (assistant messages)
                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    msg_tool_calls = list(msg.tool_calls) if isinstance(msg.tool_calls, list) else [msg.tool_calls]
                    tool_calls_found += len(msg_tool_calls)
                    
                    logger.info(f"[AGENT_COORD] ✅ Found {len(msg_tool_calls)} tool call(s) in message {i} (role: {msg_role})")
                    
                    for j, tool_call in enumerate(msg_tool_calls):
                        try:
                            # Handle different tool_call structures (agno v2.0 vs v2.1+)
                            tool_name = 'unknown'
                            tool_args = {}
                            
                            # Pattern 1: tool_call.name (agno v2.1+)
                            if hasattr(tool_call, 'name'):
                                tool_name = tool_call.name
                                tool_args = getattr(tool_call, 'args', {}) or getattr(tool_call, 'arguments', {})
                            # Pattern 2: tool_call.function.name (agno v2.0)
                            elif hasattr(tool_call, 'function'):
                                if hasattr(tool_call.function, 'name'):
                                    tool_name = tool_call.function.name
                                if hasattr(tool_call.function, 'arguments'):
                                    import json
                                    try:
                                        tool_args = json.loads(tool_call.function.arguments) if isinstance(tool_call.function.arguments, str) else tool_call.function.arguments
                                    except:
                                        tool_args = {}
                            # Pattern 3: Check if tool_call is a dict (some structures)
                            elif isinstance(tool_call, dict):
                                tool_name = tool_call.get('name') or tool_call.get('function', {}).get('name', 'unknown')
                                tool_args = tool_call.get('args') or tool_call.get('arguments') or tool_call.get('function', {}).get('arguments', {})
                            
                            tool_call_names.append(tool_name)
                            logger.info(f"[AGENT_COORD]    Tool call {j+1}: {tool_name}({tool_args})")
                        except Exception as e:
                            logger.error(f"[AGENT_COORD] Error parsing tool call {j+1} in message {i}: {e}", exc_info=True)
                
                # Check for tool results (tool messages) - THIS IS WHERE EMAIL DATA APPEARS
                if msg_role == 'tool' and hasattr(msg, 'content'):
                    tool_result_content = msg.content
                    tool_name_from_msg = getattr(msg, 'name', None) or getattr(msg, 'tool_call_id', None) or 'unknown_tool'
                    
                    logger.info(f"[AGENT_COORD] 📧 TOOL RESULT in message {i} (tool: {tool_name_from_msg}):")
                    logger.info(f"[AGENT_COORD]    {_format_tool_result(tool_result_content)}")
                    
                    # Try to find matching tool call data and update it
                    found_match = False
                    for tool_call_data in tool_calls_data:
                        if tool_call_data.get('name') == tool_name_from_msg:
                            tool_call_data['result'] = tool_result_content
                            tool_call_data['resultType'] = type(tool_result_content).__name__
                            tool_call_data['success'] = True  # Assume success if we got a result
                            found_match = True
                            break
                    
                    # If no match found, create new entry for this tool result
                    if not found_match:
                        tool_call_data = {
                            "name": tool_name_from_msg,
                            "args": {},  # We don't have args from tool message
                            "result": tool_result_content,
                            "resultType": type(tool_result_content).__name__,
                            "success": True,
                            "error": None,
                            "timestamp": int(datetime.now().timestamp() * 1000)
                        }
                        tool_calls_data.append(tool_call_data)
                        tool_calls_found += 1
                        logger.info(f"[AGENT_COORD]    Created tool call entry for {tool_name_from_msg} from tool result")
                    
        # Summary logging
        if tool_calls_found > 0:
            logger.info(f"[AGENT_COORD] ✅✅✅ TOOL EXECUTION SUMMARY:")
            logger.info(f"[AGENT_COORD]    Total tool calls: {tool_calls_found}")
            logger.info(f"[AGENT_COORD]    Tools used: {', '.join(set(tool_call_names))}")
        else:
            logger.info(f"[AGENT_COORD] ⚠️ No tool calls detected in the response")
        
        # Store in A2A note if we have tool calls (unless skip_a2a_posting is True)
        if tool_calls_data and not skip_a2a_posting:
            try:
                a2a_report = {
                    "toolCalls": tool_calls_data
                }
                
                store_result = await store_a2a_note(
                    agent_id=agent_id,
                    report=a2a_report,
                    conversation_id=conversation_id,
                    project_id=project_id
                )
                
                if store_result.success:
                    logger.info(
                        f"[AGENT_COORD] 📝 Stored {len(tool_calls_data)} tool call(s) in A2A note for agent {agent_id}"
                    )
                else:
                    logger.warning(
                        f"[AGENT_COORD] Failed to store tool calls in A2A note: {store_result.error}"
                    )
            except Exception as e:
                logger.error(
                    f"[AGENT_COORD] Error storing tool calls in A2A note: {e}",
                    exc_info=True
                )
        
    except Exception as e:
        logger.error(
            f"[AGENT_COORD] Error extracting tool calls: {e}",
            exc_info=True
        )
    
    return tool_calls_data


# ============================================================================
# CENTRALIZED ARTIFACT HELPERS (Single Source of Truth)
# ============================================================================

def get_allowed_layouts(artifact_type: str) -> List[str]:
    """Get allowed layouts for an artifact type (from centralized ARTIFACT_LAYOUTS)."""
    return ARTIFACT_LAYOUTS.get(artifact_type, ["table"])


def get_default_layout(artifact_type: str) -> str:
    """Get default layout for an artifact type (first allowed layout)."""
    allowed = get_allowed_layouts(artifact_type)
    return allowed[0] if allowed else "table"


def get_type_label(artifact_type: str, widget_title: str = "") -> str:
    """Get human-readable label for artifact type (for fallback titles)."""
    type_labels = {
        "structured_list": f"{widget_title} List" if widget_title else "Structured List",
        "report": f"{widget_title} Report" if widget_title else "Report",
        "analysis": f"{widget_title} Analysis" if widget_title else "Analysis",
        "summary": f"{widget_title} Summary" if widget_title else "Summary",
        "tracker": f"{widget_title} Tracker" if widget_title else "Tracker",
        "timeline": f"{widget_title} Timeline" if widget_title else "Timeline",
        "email": f"{widget_title} Email" if widget_title else "Email"
    }
    return type_labels.get(artifact_type, f"{widget_title} Artifact" if widget_title else "Artifact")


class AgentCoordinator:
    """
    Coordinates multi-agent execution with dependency management.
    """
    
    async def execute_plan(
        self,
        plan: AgentExecutionPlan,
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: str,  # REQUIRED: Chat always provides conversation_id
        execution_prompt: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Execute multi-agent plan.
        
        Executes agents in dependency order, passing outputs between them.
        
        Args:
            plan: Execution plan with dependency-sorted steps
            widget_config: Widget configuration
            existing_artifacts: Existing artifacts (context)
            sibling_families: Sibling widget families (context)
            project_id: Project ID
            user_id: User ID
            execution_prompt: Optional execution context
        
        Returns:
            Dict with:
                - final_output: Aggregated output from all agents
                - agent_outputs: Individual agent outputs
                - execution_time_seconds: Total time
        """
        start_time = datetime.now()
        
        # Generate session ID if not provided (for tracking multi-agent conversation)
        if not session_id:
            widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
            session_id = f"multiagent_{widget_id}_{int(start_time.timestamp())}"
        
        # Generate execution_id (use session_id or create one)
        widget_id = widget_config.get("_id") or widget_config.get("widget_id", "unknown")
        execution_id = session_id or f"exec_{widget_id}_{int(start_time.timestamp())}"
        
        # Get coordinator instance
        coordinator = get_widget_context_coordinator()
        
        # Initialize context with existing artifacts
        await coordinator.initialize_context(
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id,
            initial_artifacts=existing_artifacts
        )
        
        logger.info(
            f"[AGENT_COORD] Executing plan for {plan.family_name}: "
            f"{plan.total_agents} agents, {plan.max_depth} depth, session={session_id}, execution={execution_id}"
        )
        
        # Storage for agent outputs (keyed by output_key)
        agent_outputs: Dict[str, AgentOutput] = {}
        
        # Track session summary across agent executions
        current_session_summary = None
        
        try:
            # Execute agents in dependency order
            for step in plan.steps:
                logger.info(
                    f"[AGENT_COORD] Executing agent {step.agent_id} ({step.role_name})"
                )
                
                # Get input from dependency (if exists)
                agent_input = None
                if step.input_from and step.input_from in agent_outputs:
                    dep_output = agent_outputs[step.input_from]
                    agent_input = dep_output.output_data
                    logger.info(
                        f"[AGENT_COORD] Agent {step.agent_id} receiving input from {step.input_from}"
                    )
                
                # Collect artifact IDs from dependencies
                dependency_artifact_ids = []
                for dep_key in step.dependencies:
                    if dep_key in agent_outputs:
                        dep_output = agent_outputs[dep_key]
                        # Check if dependency produced an artifact
                        if dep_output.artifact_id:
                            dependency_artifact_ids.append(dep_output.artifact_id)
                
                # CRITICAL: Use assigned artifact ID from plan (if exists)
                # This ensures agents UPDATE existing artifacts instead of creating duplicates
                assigned_artifact_id = step.assigned_artifact_id if hasattr(step, 'assigned_artifact_id') else None
                
                # Execute agent with artifact persistence (Phase 3: Use coordinator)
                execution_result = await self.execute_agent_with_artifact_persistence(
                    step=step,
                    agent_input=agent_input,
                    widget_config=widget_config,
                    coordinator=coordinator,
                    sibling_families=sibling_families,
                    project_id=project_id,
                    user_id=user_id,
                    conversation_id=conversation_id,  # REQUIRED: Chat always provides conversation_id
                    execution_prompt=execution_prompt,
                    session_id=session_id,
                    execution_id=execution_id,
                    session_summary=current_session_summary,
                    dependency_artifact_ids=dependency_artifact_ids,
                    assigned_artifact_id=assigned_artifact_id  # NEW: Pass assigned artifact ID from plan
                )
                
                # Extract agent output and artifact info
                # execution_result can be AgentOutput (tool executor) or dict (artifact agent)
                if isinstance(execution_result, dict):
                    # Artifact agent path returns dict with 'agent_output' key
                    agent_result = execution_result.get("agent_output")
                    artifact_id = execution_result.get("artifact_id")
                    artifact_type = execution_result.get("artifact_type")
                else:
                    # Tool executor path returns AgentOutput directly
                    agent_result = execution_result
                    artifact_id = getattr(execution_result, 'artifact_id', None)
                    artifact_type = getattr(execution_result, 'artifact_type', None)
                
                # Store artifact ID in agent output for dependency tracking (Phase 5)
                # Note: artifact_id and artifact_type are already set on execution_result, no need to reassign
                
                # Store output
                agent_outputs[step.output_key] = agent_result
                
                # Update session summary for next agent (if available)
                if hasattr(agent_result, 'session_summary') and agent_result.session_summary:
                    current_session_summary = agent_result.session_summary
                    logger.info(
                        f"[AGENT_COORD] Updated session summary from {step.agent_id}"
                    )
                
                if not agent_result.success:
                    logger.error(
                        f"[AGENT_COORD] Agent {step.agent_id} failed: {agent_result.error}"
                    )
                    # Continue with other agents (graceful degradation)
                elif artifact_id:
                    logger.info(
                        f"[AGENT_COORD] Agent {step.agent_id} completed with artifact {artifact_id} "
                        f"(type: {artifact_type})"
                    )
                    # Register artifact in coordinator
                    await coordinator.register_artifact(
                        artifact_id=artifact_id,
                        artifact_type=artifact_type,
                        agent_id=step.agent_id,
                        project_id=project_id,
                        execution_id=execution_id
                    )
                
                # Refresh artifacts after each agent
                await coordinator.refresh_artifacts(
                    project_id=project_id,
                    user_id=user_id,
                    execution_id=execution_id
                )
            
            # Aggregate final output (last agent's output)
            final_step = plan.steps[-1]
            final_output = agent_outputs.get(final_step.output_key)
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            logger.info(
                f"[AGENT_COORD] Plan execution complete: "
                f"{len(agent_outputs)} agents executed, {execution_time:.2f}s"
            )
            
            # Cleanup coordinator context
            await coordinator.cleanup(project_id=project_id, execution_id=execution_id)
            
            # Collect artifact IDs from all agents
            artifact_ids = []
            for output in agent_outputs.values():
                if output.artifact_id:
                    artifact_ids.append(output.artifact_id)
            
            return {
                "success": True,
                "final_output": final_output.output_data if final_output else {},
                "agent_outputs": {k: v.output_data for k, v in agent_outputs.items()},
                "artifact_ids": artifact_ids,  # Phase 5: Include artifact IDs
                "execution_time_seconds": execution_time,
                "agents_executed": len(agent_outputs),
                "plan": plan
            }
            
        except Exception as e:
            logger.error(f"[AGENT_COORD] Execution failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "agent_outputs": {k: v.output_data for k, v in agent_outputs.items()},
                "execution_time_seconds": (datetime.now() - start_time).total_seconds()
            }
    
    async def _execute_single_agent(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        existing_artifacts: List[Dict[str, Any]],
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        execution_prompt: Optional[str],
        session_id: Optional[str] = None,
        session_summary: Optional[Any] = None
    ) -> AgentOutput:
        """
        Execute a single agent.
        
        Generates role-specific prompt and calls run_agent.
        """
        start_time = datetime.now()
        
        try:
            # Build agent-specific prompt with session context
            # Note: Tool selection happens in execute_agent_with_artifact_persistence()
            # This method uses run_agent() which selects tools internally
            prompt = await self._build_agent_prompt(
                step=step,
                agent_input=agent_input,
                widget_config=widget_config,
                coordinator=None,  # Not used in this path
                sibling_families=sibling_families,
                execution_prompt=execution_prompt,
                session_summary=session_summary,
                selected_tools=None  # Tools selected by run_agent() in this path
            )
            
            # Infer operation from step responsibilities/role_name (before run_agent for tool selection)
            operation = "widget_execution"  # Default
            role_lower = step.role_name.lower()
            responsibilities_lower = " ".join(step.responsibilities).lower()
            
            if "plan" in role_lower or "plan" in responsibilities_lower:
                operation = "planning"
            elif "generate" in role_lower or "generate" in responsibilities_lower or "create" in responsibilities_lower:
                operation = "artifact_generation"
            elif "validate" in role_lower or "review" in role_lower or "check" in responsibilities_lower:
                operation = "validation"
            elif "information" in role_lower or "check" in role_lower:
                operation = "information_check"
            
            # Execute agent via unified run_agent with session tracking
            # Extract feedback signals automatically (NO NEW LLM CALLS - uses pattern matching)
            # CRITICAL: Include full context profile for widget execution (vector search, project items, A2A notes)
            logger.info(
                f"[AGENT_COORD] 🎯 Executing widget agent {step.agent_id} ({step.role_name}) "
                f"with operation={operation} and full context profile - project={project_id}, conversation={widget_config.get('conversation_id')}"
            )
            result = await run_agent(
                user_id=user_id,
                input=prompt,
                agent_type=f"widget_agent_{step.agent_id}",
                operation=operation,  # Pass operation for tool selection
                provider="azure",
                model_id="llama-4-scout-17b-16e",
                project_id=project_id,
                widget_id=widget_config.get("_id") or widget_config.get("widget_id"),
                session_id=session_id,  # Pass session ID for continuity
                context_profile=ContextProfile(
                    include_user_info=True,
                    include_shards=True,  # Vector search enabled
                    include_project_items=True,  # Project items prioritized
                    include_a2a_notes=True,  # Already default, but explicit
                    manual_overrides={
                        "project_id": project_id,
                        "conversation_id": widget_config.get("conversation_id"),  # Get from widget_config
                        "content_types": ["message", "note", "shard"],
                        "vector_search_limit": 10
                    }
                ),
                extract_feedback=True  # NEW: Extract feedback signals from widget execution
            )
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # Store feedback signals for prompt learning if available
            if hasattr(result, 'feedback_signals') and result.feedback_signals:
                widget_id = widget_config.get("_id") or widget_config.get("widget_id")
                
                # Operation already inferred above (before run_agent call)
                
                from app.services.unified_feedback_service import get_unified_feedback_service
                unified_feedback_service = get_unified_feedback_service()
                
                # Store general feedback (for any entity tracking)
                # Note: Widget execution doesn't have a specific entity_id, so we skip general feedback
                # General feedback is stored for artifacts/widgets with specific IDs
                
                # Store prompt learning feedback (widget-specific for prompt improvement)
                await unified_feedback_service.store_prompt_feedback(
                    widget_id=widget_id,
                    operation=operation,
                    feedback_signals=result.feedback_signals,
                    user_id=user_id
                )
                logger.info(
                    f"[AGENT_COORD] ✅ Stored feedback signals for prompt learning - "
                    f"widget={widget_id}, operation={operation}, sentiment={result.feedback_signals.sentiment}"
                )
            
            # Parse output
            output_data = result.run_output.content if hasattr(result.run_output, 'content') else {}
            
            # Extract session summary if available
            session_summary_value = None
            if hasattr(result, 'run_output') and hasattr(result.run_output, 'session_summary'):
                session_summary_value = result.run_output.session_summary
            
            return AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data=output_data if isinstance(output_data, dict) else {"content": output_data},
                execution_time_seconds=execution_time,
                success=True,
                session_summary=session_summary_value
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(f"[AGENT_COORD] Agent {step.agent_id} failed: {e}", exc_info=True)
            
            return AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data={},
                execution_time_seconds=execution_time,
                success=False,
                error=str(e),
                session_summary=None
            )
    
    @staticmethod
    def _generate_tool_instructions(toolkits: List[Toolkit]) -> str:
        """
        Generate actionable tool usage instructions for LLM based on selected toolkits.
        
        Phase 2: Maps toolkit types to explicit, actionable instructions that instruct
        LLM to use tools BEFORE generating output.
        
        Args:
            toolkits: List of Toolkit instances selected for the agent
            
        Returns:
            Formatted instruction block string to inject into prompt
        """
        if not toolkits or len(toolkits) == 0:
            return ""
        
        instruction_parts = []
        instruction_parts.append("**AVAILABLE TOOLS:**")
        instruction_parts.append("")
        
        # Map toolkit types to actionable instructions
        for toolkit in toolkits:
            toolkit_type = type(toolkit).__name__
            
            if toolkit_type == "GoogleSearchTools":
                instruction_parts.append(
                    "- **Google Search tools**: USE these tools to verify facts, gather current information, "
                    "and research topics before generating your output."
                )
            elif toolkit_type == "GmailTools":
                # Future: Gmail tools (Phase 4 - requires credential management)
                instruction_parts.append(
                    "- **Gmail tools**: USE these tools to fetch real email data from the user's inbox."
                )
            elif toolkit_type == "CalendarTools":
                # Future: Calendar tools (Phase 4 - requires credential management)
                instruction_parts.append(
                    "- **Calendar tools**: USE these tools to check availability and schedule events."
                )
            else:
                # Generic fallback for unknown toolkit types
                toolkit_name = getattr(toolkit, 'name', toolkit_type)
                instruction_parts.append(
                    f"- **{toolkit_name}**: USE these tools to assist with your task before generating output."
                )
        
        instruction_parts.append("")
        instruction_parts.append(
            "**CRITICAL:** You MUST use these tools BEFORE generating your output. "
            "Call tools first to gather information, then produce structured JSON."
        )
        
        return "\n".join(instruction_parts)
    
    async def _build_agent_prompt(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        coordinator: Optional[Any] = None,  # WidgetContextCoordinator (optional for legacy paths)
        sibling_families: List[Dict[str, Any]] = None,
        execution_prompt: Optional[str] = None,
        session_summary: Optional[Any] = None,
        artifact_type: str = "report",
        project_id: str = None,
        user_id: str = None,
        execution_id: str = None,
        dependency_artifact_ids: List[str] = [],
        selected_tools: Optional[List[Toolkit]] = None  # Phase 1: Tools selected for instruction injection
    ) -> str:
        """
        Build role-specific prompt for agent.
        
        Prompt includes:
        - Agent's role and responsibilities
        - Input from previous agent (if dependency)
        - Context (artifacts, siblings)
        - Execution instructions
        """
        family_identity = widget_config.get("familyIdentity", {})
        
        prompt_parts = []
        
        # Role identity
        prompt_parts.append(f"You are the **{step.role_name}**.")
        prompt_parts.append(f"\nYou are part of the **{family_identity.get('familyName')}** family.")
        prompt_parts.append(f"\n**Your Responsibilities:**")
        for resp in step.responsibilities:
            prompt_parts.append(f"- {resp}")
        
        # NOTE: Tool instructions are now injected early (0-10%) in Universal Prompt System composition
        # They are passed via AgentInvocationConfig.selected_tools and injected in prompt_query_service.compose_prompt()
        # after platform blocks, before agent-specific blocks for maximum LLM visibility
        
        # Session context from previous agents
        if session_summary:
            prompt_parts.append(f"\n**Multi-Agent Session Context:**")
            if hasattr(session_summary, 'summary') and session_summary.summary:
                prompt_parts.append(f"Previous agents accomplished: {session_summary.summary}")
            if hasattr(session_summary, 'topics') and session_summary.topics:
                prompt_parts.append(f"Topics covered: {', '.join(session_summary.topics)}")
            logger.info(f"[AGENT_COORD] Including session context for {step.agent_id}")
        
        # Input from previous agent
        if agent_input:
            prompt_parts.append(f"\n**Direct Input from Previous Agent:**")
            prompt_parts.append(f"```json\n{agent_input}\n```")
        
        # Context - Get artifacts from coordinator
        if coordinator:
            context = await coordinator.get_context_for_agent(
                agent_id=step.agent_id,
                step=step.role_name,
                dependencies=dependency_artifact_ids,
                project_id=project_id,
                user_id=user_id,
                execution_id=execution_id
            )
            existing_artifacts = context.get("existing_artifacts", [])
            prompt_parts.append(f"\n**Existing Artifacts:**")
            prompt_parts.append(PromptFormatters.format_artifacts_summary(existing_artifacts))
        else:
            # Fallback: No coordinator available (legacy path)
            prompt_parts.append(f"\n**Existing Artifacts:**")
            prompt_parts.append("No artifacts available (coordinator not provided)")
        
        if sibling_families:
            prompt_parts.append(f"\n**Sibling Families:**")
            prompt_parts.append(PromptFormatters.format_siblings(sibling_families))
        
        # Execution context
        if execution_prompt:
            prompt_parts.append(f"\n**Execution Context:**")
            prompt_parts.append(execution_prompt)
        
        # Artifact schema instructions with EXPLICIT layout requirements
        prompt_parts.append(f"\n**Artifact Type:** {artifact_type}")
        prompt_parts.append(f"\n**Output Schema Requirements:**")
        prompt_parts.append("Your output MUST match the artifact schema exactly.")
        prompt_parts.append("Generate STRUCTURED DATA ONLY - no prose, no explanations.")
        prompt_parts.append("Your output will be parsed as a Pydantic model - it MUST be valid JSON.")
        
        # CRITICAL: Explicit layout requirements with zero tolerance (using centralized helper)
        allowed_layouts = get_allowed_layouts(artifact_type)
        if len(allowed_layouts) == 1:
            required_layout = f'"{allowed_layouts[0]}" (ONLY - NO EXCEPTIONS)'
        else:
            required_layout = ' OR '.join(f'"{layout}"' for layout in allowed_layouts)
        prompt_parts.append(f"\n**CRITICAL LAYOUT REQUIREMENT:**")
        prompt_parts.append(f"The `dataModel.layout` field MUST be EXACTLY: {required_layout}")
        prompt_parts.append("FORBIDDEN layouts: 'standard', 'single_column', 'sections', 'grid', or any other value")
        prompt_parts.append("Using ANY other layout value will cause rendering failure - ZERO TOLERANCE")
        
        # Add artifact type-specific structure guidance (using centralized layout)
        default_layout = get_default_layout(artifact_type)
        if artifact_type == "structured_list":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: 'table'|'cards', fields}}, data: [{{...}}], tags}}")
        elif artifact_type == "report":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', sections}}, data: {{markdown, sections}}, tags}}")
        elif artifact_type == "analysis":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', showCharts, chartType}}, data: {{insights, chartData}}, tags}}")
        elif artifact_type == "summary":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', metrics}}, data: {{keyMetrics, summaryText}}, tags}}")
        elif artifact_type == "tracker":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', trackers}}, data: {{entries}}, tags}}")
        elif artifact_type == "timeline":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}', eventTypes, groupBy}}, data: {{events}}, tags}}")
        elif artifact_type == "email":
            prompt_parts.append(f"\nStructure: {{title, type, dataModel: {{layout: '{default_layout}'}}, data: {{to, subject, body, status}}, tags}}")
        
        # Instructions
        prompt_parts.append(f"\n**Your Task:**")
        prompt_parts.append(f"Execute your responsibilities and produce output for the next agent in the family.")
        prompt_parts.append(f"\nReturn your output as structured JSON matching the {artifact_type} schema.")
        prompt_parts.append(f"\n**REMEMBER:** `dataModel.layout` MUST be EXACTLY {required_layout} - NO OTHER VALUES")
        
        return "\n".join(prompt_parts)
    
    def _suggest_artifact_type_from_context(
        self,
        agent_responsibilities: List[str],
        existing_artifacts: List[Dict[str, Any]],
        widget_type: Optional[str] = None
    ) -> str:
        """
        Intelligently suggest artifact type based on agent responsibilities and context.
        
        Args:
            agent_responsibilities: List of agent responsibilities
            existing_artifacts: Existing artifacts in project
            widget_type: Widget type for fallback
        
        Returns:
            Suggested artifact type
        """
        # Analyze responsibilities for keywords
        responsibilities_text = " ".join(agent_responsibilities).lower()
        
        # Keyword-based type selection
        if any(word in responsibilities_text for word in ["track", "monitor", "progress", "milestone"]):
            return "tracker"
        elif any(word in responsibilities_text for word in ["timeline", "chronological", "history", "sequence"]):
            return "timeline"
        elif any(word in responsibilities_text for word in ["analyze", "insight", "compare", "evaluate"]):
            return "analysis"
        elif any(word in responsibilities_text for word in ["report", "summarize", "document"]):
            return "report"
        elif any(word in responsibilities_text for word in ["summary", "highlight", "key", "metric"]):
            return "summary"
        elif any(word in responsibilities_text for word in ["email", "compose", "draft", "outreach", "send", "message", "communication"]):
            return "email"
        elif any(word in responsibilities_text for word in ["list", "table", "inventory", "directory"]):
            return "structured_list"
        
        # Check existing artifacts for diversity
        existing_types = [a.get("type") for a in existing_artifacts if a.get("type")]
        type_counts = {}
        for art_type in existing_types:
            type_counts[art_type] = type_counts.get(art_type, 0) + 1
        
        # Prefer less common types for diversity
        if type_counts.get("structured_list", 0) > 2:
            # Too many structured lists, prefer other types
            if widget_type:
                from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
                suggested = get_default_artifact_type(widget_type)
                if suggested != "structured_list":
                    return suggested
        
        # Fallback to widget type default
        if widget_type:
            from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
            return get_default_artifact_type(widget_type)
        
        return "structured_list"  # Final fallback
    
    async def execute_agent_with_artifact_persistence(
        self,
        step: AgentExecutionStep,
        agent_input: Optional[Dict[str, Any]],
        widget_config: Dict[str, Any],
        coordinator: Any,  # WidgetContextCoordinator
        sibling_families: List[Dict[str, Any]],
        project_id: str,
        user_id: str,
        conversation_id: str,  # REQUIRED: Chat always provides conversation_id
        execution_prompt: Optional[str] = None,
        session_id: Optional[str] = None,
        execution_id: str = None,  # Execution ID for coordinator
        session_summary: Optional[Any] = None,
        dependency_artifact_ids: List[str] = [],
        assigned_artifact_id: Optional[str] = None  # NEW: Artifact ID assigned during planning
    ) -> Dict[str, Any]:
        """
        Execute agent with immediate artifact generation and persistence.
        
        PHASE 1: Creates new Gold Standard for per-agent artifact persistence.
        Follows pattern from generate_single_artifact() in artifact_generator.py.
        
        Steps:
        1. Generate prompt (manual for Phase 1, widget prompt generator in Phase 2)
        2. Execute agent via run_agent()
        3. Extract artifact type from agent output (with fallback chain)
        4. Check if artifact of this type already exists (for update vs create)
        5. Generate artifact using generate_single_artifact() pattern
        """
        start_time = datetime.now()
        
        # Get artifacts from coordinator
        context = await coordinator.get_context_for_agent(
            agent_id=step.agent_id,
            step=step.role_name,
            dependencies=dependency_artifact_ids,
            project_id=project_id,
            user_id=user_id,
            execution_id=execution_id
        )
        existing_artifacts = context.get("existing_artifacts", [])
        
        try:
            logger.info(
                f"[AGENT_COORD] Executing agent {step.agent_id} ({step.role_name}) "
                f"with artifact persistence"
            )
            
            # Step 1: Generate prompt using widget prompt generator (Phase 2 integration)
            # Try widget prompt generator first, fallback to manual prompt building
            prompt = None
            prompt_generator = get_widget_prompt_generator()
            
            # Infer operation from agent role/responsibilities
            # Phase 3: Tool executors use tool_execution operation
            # Check agent_type field first, then fallback to agent_id pattern
            is_tool_executor = (
                (hasattr(step, 'agent_type') and step.agent_type == "tool_executor") or
                (hasattr(step, 'agent_id') and step.agent_id.endswith("_tool_executor"))
            )
            if is_tool_executor:
                operation = "tool_execution"
            elif any("plan" in r.lower() for r in step.responsibilities):
                operation = "planning"
            elif any("validate" in r.lower() or "review" in r.lower() for r in step.responsibilities):
                operation = "validation"
            else:
                operation = "artifact_generation"
            
            try:
                # Try to generate prompt using widget prompt generator
                generated_prompt_id = await prompt_generator.generate_widget_prompt(
                    widget_config=widget_config,
                    operation=operation,
                    user_id=user_id
                )
                
                if generated_prompt_id:
                    logger.info(
                        f"[AGENT_COORD] Generated prompt ID {generated_prompt_id} "
                        f"for agent {step.agent_id} (operation: {operation})"
                    )
                    # Note: Prompt ID is stored, but we still need prompt content for execution
                    # Universal Prompt System will fetch prompt blocks during run_agent()
                    # For now, we'll use manual prompt as the actual input
                    # Future refinement: Fetch prompt content by ID and use it directly
            except Exception as e:
                logger.warning(
                    f"[AGENT_COORD] Prompt generation failed for agent {step.agent_id}: {e}. "
                    f"Using manual prompt fallback."
                )
            
            # Step 1.5: Extract artifact type BEFORE execution (for schema enforcement)
            # CRITICAL: Use artifact_type from step (assigned during planning) FIRST
            artifact_type = step.artifact_type if hasattr(step, 'artifact_type') and step.artifact_type else None
            
            # Fallback: Check agent config (from widget roster)
            if not artifact_type:
                agent_roster = widget_config.get("agentRoster", [])
                agent_config = next(
                    (a for a in agent_roster if a.get("agentId") == step.agent_id),
                    None
                )
                if agent_config:
                    artifact_type = agent_config.get("artifactType")
            
            # NEW: Context-aware type selection if still missing
            if not artifact_type and agent_config:
                agent_responsibilities = agent_config.get("responsibilities", [])
                widget_type = widget_config.get("widget_type") or widget_config.get("widgetType")
                artifact_type = self._suggest_artifact_type_from_context(
                    agent_responsibilities=agent_responsibilities,
                    existing_artifacts=existing_artifacts,
                    widget_type=widget_type
                )
                logger.info(
                    f"[AGENT_COORD] Context-suggested artifact type '{artifact_type}' "
                    f"for agent {step.agent_id}"
                )

            # Fallback: Check widget config
            if not artifact_type:
                artifact_type = widget_config.get("defaultArtifactType")

            # NEW: Use intelligent default based on widget type
            if not artifact_type:
                widget_type = widget_config.get("widget_type") or widget_config.get("widgetType")
                if widget_type:
                    from app.agents.widget_agents.widget_operation_helpers import get_default_artifact_type
                    artifact_type = get_default_artifact_type(widget_type)
                    logger.info(
                        f"[AGENT_COORD] Assigned intelligent artifact type '{artifact_type}' "
                        f"based on widget type '{widget_type}'"
                    )

            # Final fallback (should be rare)
            if not artifact_type:
                artifact_type = "structured_list"
                logger.warning(
                    f"[AGENT_COORD] No artifact type found, using fallback 'structured_list'"
                )
            
            # Validate artifact type
            # CRITICAL: Use get_ai_model() for output_schema - LLM generates BaseArtifactAIGenerated, not BaseArtifact
            try:
                artifact_model = ArtifactRegistry.get_ai_model(artifact_type)
            except KeyError:
                logger.error(
                    f"[AGENT_COORD] Invalid artifact type '{artifact_type}' for agent {step.agent_id}, "
                    f"falling back to structured_list"
                )
                artifact_type = "structured_list"
                artifact_model = ArtifactRegistry.get_ai_model(artifact_type)
            
            logger.info(
                f"[AGENT_COORD] Using artifact type '{artifact_type}' for agent {step.agent_id}"
            )
            
            # Phase 3: Route based on step.tool_name OR agent_type (planning-time tool assignment)
            # If step.tool_name is not None OR agent_type is "tool_executor" → tool agent path (execute tools, post to A2A)
            # If step.tool_name is None AND agent_type is not "tool_executor" → artifact agent path (read A2A, generate artifacts)
            tool_name = step.tool_name if hasattr(step, 'tool_name') else None
            is_tool_executor_type = (
                (hasattr(step, 'agent_type') and step.agent_type == "tool_executor") or
                step.agent_id == "tool_executor"
            )
            
            # If agent_type is tool_executor but tool_name is None, use default
            if is_tool_executor_type and not tool_name:
                tool_name = "google_search"  # Default tool for tool executor
                logger.info(
                    f"[AGENT_COORD] Tool executor {step.agent_id} has no tool_name, "
                    f"using default: {tool_name}"
                )
            
            if tool_name or is_tool_executor_type:
                logger.info(
                    f"[AGENT_COORD] Step {step.agent_id} identified as TOOL AGENT "
                    f"(tool_name={tool_name}, agent_type={getattr(step, 'agent_type', None)})"
                )
            else:
                logger.info(
                    f"[AGENT_COORD] Step {step.agent_id} identified as ARTIFACT AGENT "
                    f"(tool_name=None)"
                )
            
            # Phase 3: Route to tool execution service or artifact generation
            widget_id_for_query = widget_config.get("_id") or widget_config.get("widget_id")
            
            if tool_name or is_tool_executor_type:
                # Phase 3: Tool executor path - use ToolExecutionService
                logger.info(
                    f"[AGENT_COORD] Executing tools via ToolExecutionService for {step.agent_id}"
                )
                
                tool_execution_service = get_tool_execution_service()
                
                # Build tool execution prompt (use stored dynamic prompt, execution_prompt, or fallback)
                tool_input = (
                    widget_config.get("tool_executor_prompt") or 
                    execution_prompt or 
                    f"Execute {tool_name} tools to gather information for {step.role_name}"
                )
                
                if widget_config.get("tool_executor_prompt"):
                    logger.info(
                        f"[AGENT_COORD] Using stored dynamic prompt for tool executor "
                        f"(length: {len(tool_input)} chars)"
                    )
                
                execution_context = {
                    "user_id": user_id,
                    "project_id": project_id,
                    "conversation_id": conversation_id,
                    "agent_id": step.agent_id,
                    "role_name": step.role_name,
                    "widget_id": widget_id_for_query,
                    "artifact_type": artifact_type,
                    "widget_config": widget_config,
                    "session_id": session_id,
                    "execution_time": None  # Will be set after execution
                }
                
                tool_result = await tool_execution_service.execute_tools(
                    tool_list=[tool_name] if tool_name else [],
                    execution_context=execution_context,
                    tool_input=tool_input
                )
                
                execution_time = (datetime.now() - start_time).total_seconds()
                
                if tool_result.success:
                    logger.info(
                        f"[AGENT_COORD] ✅ Tool execution complete for {step.agent_id} "
                        f"({len(tool_result.tool_calls)} tool call(s), time: {execution_time:.2f}s)"
                    )
                    return AgentOutput(
                        agent_id=step.agent_id,
                        role_name=step.role_name,
                        output_data={
                            "tool_execution": "success",
                            "tool_calls": len(tool_result.tool_calls),
                            "a2a_note_posted": tool_result.a2a_note_id is not None
                        },
                        execution_time_seconds=execution_time,
                        success=True,
                        error=None,
                        session_summary=None,
                        artifact_id=None,
                        artifact_type=None
                    )
                else:
                    logger.error(
                        f"[AGENT_COORD] ❌ Tool execution failed for {step.agent_id}: {tool_result.error}"
                    )
                    return AgentOutput(
                        agent_id=step.agent_id,
                        role_name=step.role_name,
                        output_data={
                            "tool_execution": "failed",
                            "error": tool_result.error
                        },
                        execution_time_seconds=execution_time,
                        success=False,
                        error=tool_result.error,
                        session_summary=None,
                        artifact_id=None,
                        artifact_type=None
                    )
            
            else:
                # Phase 3: Artifact agent path - read A2A notes, generate artifacts (no tool execution)
                a2a_notes_context = ""
                
                # Read A2A notes and inject into prompt
                a2a_response = await get_latest_a2a_notes(
                    project_id=project_id,
                    conversation_id=conversation_id,
                    limit=10
                )
                if a2a_response.success and a2a_response.data:
                    # Format A2A notes for prompt injection
                    a2a_notes_list = a2a_response.data if isinstance(a2a_response.data, list) else [a2a_response.data]
                    a2a_formatted = []
                    for note in a2a_notes_list:
                        if isinstance(note, dict):
                            tool_calls = note.get("toolCalls", [])
                            if tool_calls:
                                note_agent_id = note.get("agent_id", "unknown")
                                note_role_name = note.get("role_name", "unknown")
                                note_tool_name = note.get("tool_name", "unknown")
                                a2a_formatted.append(
                                    f"**Agent: {note_agent_id} ({note_role_name})**\n"
                                    f"**Tool: {note_tool_name}**\n"
                                    f"**Results:**\n" + 
                                    "\n".join([f"- {tool_call.get('name', 'unknown')}: {tool_call.get('result', 'N/A')[:200]}" 
                                             for tool_call in tool_calls])
                                )
                    a2a_notes_context = "\n\n".join(a2a_formatted) if a2a_formatted else ""
                    logger.info(
                        f"[AGENT_COORD] Artifact agent {step.agent_id}: "
                        f"Injected {len(a2a_notes_list)} A2A note(s) into prompt"
                    )
                
                # Build agent-specific prompt with session context (no tools for artifact agents)
                prompt = await self._build_agent_prompt(
                    step=step,
                    agent_input=agent_input,
                    widget_config=widget_config,
                    coordinator=coordinator,
                    sibling_families=sibling_families,
                    execution_prompt=execution_prompt,
                    session_summary=session_summary,
                    artifact_type=artifact_type,
                    project_id=project_id,
                    user_id=user_id,
                    execution_id=execution_id,
                    dependency_artifact_ids=dependency_artifact_ids,
                    selected_tools=None  # Phase 3: Artifact agents don't execute tools
                )
                
                # Inject A2A notes context into prompt if available
                if a2a_notes_context:
                    prompt = f"{prompt}\n\n**Tool Results from Previous Agents:**\n{a2a_notes_context}"
                
                # Execute artifact generation agent (no tools)
                result = await run_agent(
                    user_id=user_id,
                    input=prompt,
                    agent_type="widget_artifact_executor",
                    provider="google",
                    model_id="gemini-2.0-flash-exp",
                    project_id=project_id,
                    widget_id=widget_id_for_query,
                    session_id=session_id,
                    operation=operation,
                    artifact_type=artifact_type,
                    tools=None,  # Phase 3: Artifact agents don't execute tools
                    tool_choice="none",
                    context_profile=ContextProfile(
                        include_user_info=True,
                        include_shards=True,
                        include_project_items=True,
                        include_a2a_notes=True,
                        manual_overrides={
                            "project_id": project_id,
                            "conversation_id": conversation_id,
                            "content_types": ["message", "note", "shard"],
                            "vector_search_limit": 10
                        }
                    )
                )
                
                execution_time = (datetime.now() - start_time).total_seconds()
            
            # Parse output manually (Agno auto-parsing is broken per PARSING_FIX_COMPLETE.md)
            # Only reach here for artifact agents (tool_name is None)
            from agno.utils.string import parse_response_model_str
            
            if artifact_model:
                # Extract raw text - EXACT same pattern as intelligence_agent.py:199-267
                raw_output = result.run_output.content if hasattr(result.run_output, 'content') else result.run_output
                
                if isinstance(raw_output, str):
                    # 🔍 DEBUG: Log raw LLM output to diagnose empty artifacts
                    raw_output_preview = raw_output[:500] if len(raw_output) > 500 else raw_output
                    logger.info(f"[AGENT_COORD] 🔍 Raw LLM output preview: {raw_output_preview}...")
                    logger.info(f"[AGENT_COORD] 🔍 Raw output length: {len(raw_output)} chars")
                    
                    # ✅ CRITICAL FIX: Extract raw JSON FIRST (before Pydantic validation strips content)
                    # This handles markdown code blocks and extracts the actual JSON structure
                    raw_json_dict = None
                    from app.utility.json_repair import repair_and_parse_json
                    import json
                    
                    # Try to extract JSON from markdown-wrapped content (handles prose + JSON)
                    if "```json" in raw_output or "```" in raw_output:
                        parsed_json, error = repair_and_parse_json(raw_output, context=f"agent_{step.agent_id}")
                        if parsed_json:
                            raw_json_dict = parsed_json
                            logger.info(f"[AGENT_COORD] ✅ Extracted raw JSON from markdown-wrapped output")
                        else:
                            logger.warning(f"[AGENT_COORD] ⚠️ Failed to extract JSON from markdown: {error}")
                    # Try to find JSON object in text (handles prose before JSON)
                    elif "{" in raw_output and "}" in raw_output:
                        # Extract first JSON object from text
                        start_idx = raw_output.find("{")
                        if start_idx >= 0:
                            # Find matching closing brace
                            brace_count = 0
                            end_idx = start_idx
                            for i in range(start_idx, len(raw_output)):
                                if raw_output[i] == "{":
                                    brace_count += 1
                                elif raw_output[i] == "}":
                                    brace_count -= 1
                                    if brace_count == 0:
                                        end_idx = i + 1
                                        break
                            
                            if end_idx > start_idx:
                                json_str = raw_output[start_idx:end_idx]
                                try:
                                    raw_json_dict = json.loads(json_str)
                                    logger.info(f"[AGENT_COORD] ✅ Extracted JSON object from text (prose + JSON)")
                                except json.JSONDecodeError:
                                    # Try repair
                                    parsed_json, error = repair_and_parse_json(json_str, context=f"agent_{step.agent_id}")
                                    if parsed_json:
                                        raw_json_dict = parsed_json
                                        logger.info(f"[AGENT_COORD] ✅ Extracted and repaired JSON from text")
                                    else:
                                        logger.warning(f"[AGENT_COORD] ⚠️ Failed to parse extracted JSON: {error}")
                    else:
                        # Try parsing as direct JSON
                        try:
                            raw_json_dict = json.loads(raw_output.strip())
                            logger.info(f"[AGENT_COORD] ✅ Parsed raw JSON directly")
                        except json.JSONDecodeError:
                            logger.warning(f"[AGENT_COORD] ⚠️ Failed to parse as direct JSON, will try parse_response_model_str")
                    
                    # ✅ TRANSFORM: If we got raw JSON, check if it needs transformation
                    output_data = None  # Initialize output_data
                    transformation_applied = False
                    
                    if raw_json_dict and isinstance(raw_json_dict, dict):
                        # Check if LLM generated the "wrong" structure (title, categories) instead of (type, dataModel, data)
                        if "title" in raw_json_dict and "categories" in raw_json_dict and artifact_type == "structured_list":
                            logger.info(f"[AGENT_COORD] 🔄 Detected LLM legacy structure (title, categories) - transforming to (type, dataModel, data)")
                            transformation_applied = True
                            
                            # Extract items from categories
                            data_items = []
                            all_field_keys = set()
                            
                            for category in raw_json_dict.get("categories", []):
                                category_name = category.get("name", "")
                                items = category.get("items", [])
                                for item in items:
                                    # Flatten item - handle nested metadata objects
                                    flat_item = {}
                                    for key, value in item.items():
                                        if key == "metadata" and isinstance(value, dict):
                                            # Flatten metadata fields into top level
                                            for meta_key, meta_value in value.items():
                                                flat_item[f"metadata_{meta_key}"] = meta_value
                                                all_field_keys.add(f"metadata_{meta_key}")
                                        else:
                                            flat_item[key] = value
                                            all_field_keys.add(key)
                                    
                                    # Add category as field
                                    flat_item["category"] = category_name
                                    all_field_keys.add("category")
                                    
                                    data_items.append(flat_item)
                            
                            # Infer dataModel fields from item structure
                            fields = []
                            for key in sorted(all_field_keys):
                                # Skip internal keys
                                if key in ["_id", "_creationTime", "id"]:
                                    continue
                                
                                # Infer field type from first item's value
                                field_type = "string"  # default
                                if data_items:
                                    sample_value = data_items[0].get(key)
                                    if isinstance(sample_value, bool):
                                        field_type = "boolean"
                                    elif isinstance(sample_value, (int, float)):
                                        field_type = "number"
                                    elif isinstance(sample_value, dict):
                                        field_type = "object"
                                    elif isinstance(sample_value, list):
                                        field_type = "array"
                                
                                fields.append({
                                    "key": key,
                                    "label": key.replace("_", " ").title(),
                                    "type": field_type,
                                    "editable": True
                                })
                            
                            # Transform to correct structure
                            transformed_output = {
                                "type": artifact_type,
                                "dataModel": {
                                    "layout": "table",
                                    "fields": fields
                                },
                                "data": data_items,
                                "tags": raw_json_dict.get("tags")
                            }
                            
                            logger.info(f"[AGENT_COORD] ✅ Transformed: {len(data_items)} items, {len(fields)} fields")
                            logger.info(f"[AGENT_COORD] 🔍 Transformed data preview: {str(data_items[:2])[:200] if data_items else 'empty'}...")
                            
                            # Use transformed output for Pydantic validation
                            raw_output_transformed = json.dumps(transformed_output)
                            parsed_artifact = parse_response_model_str(raw_output_transformed, artifact_model)
                            
                            # ✅ SAFETY CHECK: If transformation succeeded but parsing failed, use transformed data directly
                            if not parsed_artifact:
                                logger.warning(f"[AGENT_COORD] ⚠️ Transformation succeeded but parsing failed - using transformed data directly")
                                output_data = transformed_output
                            else:
                                # Normal path: use parsed artifact
                                if hasattr(parsed_artifact, 'model_dump'):
                                    output_data = parsed_artifact.model_dump(by_alias=True)
                                elif isinstance(parsed_artifact, dict):
                                    output_data = parsed_artifact
                                else:
                                    output_data = artifact_model.model_validate(parsed_artifact).model_dump(by_alias=True)
                                
                                # ✅ DOUBLE-CHECK: If parsed data is empty but we transformed, use transformed data
                                if not output_data.get('data') and data_items:
                                    logger.warning(f"[AGENT_COORD] ⚠️ Parsed data is empty but transformation had {len(data_items)} items - using transformed data")
                                    output_data = transformed_output
                                else:
                                    logger.info(f"[AGENT_COORD] ✅ Used transformed and parsed artifact with {len(output_data.get('data', []))} items")
                    
                    # ✅ NORMAL PARSING PATH (if transformation didn't happen)
                    if not transformation_applied:
                        parsed_artifact = parse_response_model_str(raw_output, artifact_model)
                        
                        if parsed_artifact:
                            # Convert to dict for downstream processing
                            if hasattr(parsed_artifact, 'model_dump'):
                                output_data = parsed_artifact.model_dump(by_alias=True)
                            elif isinstance(parsed_artifact, dict):
                                output_data = parsed_artifact
                            else:
                                output_data = artifact_model.model_validate(parsed_artifact).model_dump(by_alias=True)
                            
                            # 🔍 DEBUG: Log parsed artifact structure
                            logger.info(f"[AGENT_COORD] ✅ Successfully parsed artifact output manually")
                            logger.info(f"[AGENT_COORD] 🔍 Parsed output_data keys: {list(output_data.keys()) if isinstance(output_data, dict) else 'N/A'}")
                            logger.info(f"[AGENT_COORD] 🔍 Parsed output_data['data'] type: {type(output_data.get('data'))}, length: {len(output_data.get('data')) if isinstance(output_data.get('data'), (list, dict)) else 'N/A'}")
                            logger.info(f"[AGENT_COORD] 🔍 Parsed output_data['dataModel'] type: {type(output_data.get('dataModel'))}, keys: {list(output_data.get('dataModel', {}).keys()) if isinstance(output_data.get('dataModel'), dict) else 'N/A'}")
                            if isinstance(output_data.get('data'), list) and len(output_data.get('data', [])) > 0:
                                logger.info(f"[AGENT_COORD] 🔍 First data item keys: {list(output_data.get('data')[0].keys()) if isinstance(output_data.get('data')[0], dict) else 'N/A'}")
                        else:
                            # Parsing failed
                            logger.warning(f"[AGENT_COORD] ❌ Failed to parse artifact output - will use raw output with lenient validation")
                            logger.warning(f"[AGENT_COORD] 🔍 Parse failure - raw_output length: {len(raw_output)}, preview: {raw_output[:300]}")
                            # LENIENT MODE: Wrap raw output instead of failing
                            output_data = {"raw_content": raw_output}
                    
                    # ✅ FINAL CHECK: Ensure output_data is set
                    if not output_data:
                        logger.error(f"[AGENT_COORD] ❌ CRITICAL: output_data is None after all parsing attempts!")
                        output_data = {"raw_content": raw_output}
                elif isinstance(raw_output, artifact_model):
                    # Already parsed (shouldn't happen with manual parsing, but handle gracefully)
                    output_data = raw_output.model_dump(by_alias=True) if hasattr(raw_output, 'model_dump') else raw_output
                    logger.info(f"[AGENT_COORD] Output already parsed (unexpected)")
                elif isinstance(raw_output, dict):
                    # Already a dict - validate it matches the model
                    try:
                        validated = artifact_model.model_validate(raw_output)
                        output_data = validated.model_dump(by_alias=True)
                        logger.info(f"[AGENT_COORD] Validated dict output")
                    except Exception as e:
                        logger.warning(f"[AGENT_COORD] Failed to validate dict output: {e} - using as-is with lenient validation")
                        output_data = raw_output  # Use as-is, downstream lenient validation will handle it
                else:
                    logger.error(f"[AGENT_COORD] Unexpected output type: {type(raw_output)}")
                    output_data = {"content": str(raw_output)}  # Fallback
            else:
                # No artifact_model - extract raw content
                output_data = result.run_output.content if hasattr(result.run_output, 'content') else {}
                if not isinstance(output_data, dict):
                    output_data = {"content": output_data}
            
            # Extract session summary if available
            session_summary_value = None
            if hasattr(result, 'run_output') and hasattr(result.run_output, 'session_summary'):
                session_summary_value = result.run_output.session_summary
            
            # Step 3: Handle markdown-wrapped JSON (LLM sometimes returns JSON in markdown code blocks)
            # ✅ SKIP if output_data already has correct structure (from transformation)
            if isinstance(output_data, dict) and output_data.get("type") and output_data.get("dataModel") and output_data.get("data") is not None:
                logger.info(f"[AGENT_COORD] ✅ output_data already has correct structure (type, dataModel, data) - skipping redundant extraction")
            elif isinstance(output_data, dict) and "content" in output_data and isinstance(output_data["content"], str):
                content_str = output_data["content"]
                # Check if content looks like markdown-wrapped JSON
                if "```json" in content_str or (content_str.strip().startswith("{") and "```" in content_str):
                    from app.utility.json_repair import repair_and_parse_json
                    parsed_json, error = repair_and_parse_json(content_str, context=f"agent_{step.agent_id}")
                    if parsed_json:
                        logger.info(f"[AGENT_COORD] Extracted JSON from markdown-wrapped content")
                        output_data = parsed_json
                    else:
                        logger.error(f"[AGENT_COORD] Failed to extract JSON from markdown content: {error}")
                        # CRITICAL: If JSON extraction fails, we can't proceed - raise error
                        raise ValueError(
                            f"Failed to extract valid JSON from agent output. "
                            f"This indicates the LLM returned malformed JSON that couldn't be repaired. "
                            f"Error: {error}. "
                            f"Content preview: {content_str[:500]}"
                        )
            # Also handle case where output_data is directly a string with markdown-wrapped JSON
            elif isinstance(output_data, str):
                if "```json" in output_data or (output_data.strip().startswith("{") and "```" in output_data):
                    from app.utility.json_repair import repair_and_parse_json
                    parsed_json, error = repair_and_parse_json(output_data, context=f"agent_{step.agent_id}")
                    if parsed_json:
                        logger.info(f"[AGENT_COORD] Extracted JSON from markdown-wrapped string")
                        output_data = parsed_json
                    else:
                        logger.error(f"[AGENT_COORD] Failed to extract JSON from markdown string: {error}")
                        # CRITICAL: If JSON extraction fails, we can't proceed - raise error
                        raise ValueError(
                            f"Failed to extract valid JSON from agent output. "
                            f"This indicates the LLM returned malformed JSON that couldn't be repaired. "
                            f"Error: {error}. "
                            f"Content preview: {output_data[:500]}"
                        )
            
            # Step 4: Validate output matches artifact schema (only if not already validated from transformation)
            # ✅ SKIP validation if output_data already has correct structure with data
            if artifact_model and output_data and isinstance(output_data, dict):
                # Check if already correctly structured (from transformation)
                if output_data.get("type") and output_data.get("dataModel") and output_data.get("data") is not None:
                    # Already correctly structured - skip validation to avoid re-stripping data
                    logger.info(f"[AGENT_COORD] ✅ output_data already correctly structured - skipping redundant validation")
                else:
                    # Need to validate
                    try:
                        validated_data = artifact_model.model_validate(output_data)
                        output_data = validated_data.model_dump(by_alias=True)
                        logger.info(f"[AGENT_COORD] Output validated against {artifact_type} schema (fallback validation)")
                    except Exception as e:
                        logger.error(
                            f"[AGENT_COORD] Output validation failed for {artifact_type}: {e}. "
                            f"Output: {str(output_data)[:200]}"
                        )
                        # Don't fail - use output_data as-is but log warning
            
            # Create AgentOutput
            agent_output = AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data=output_data,
                execution_time_seconds=execution_time,
                success=True,
                session_summary=session_summary_value
            )
            
            # Step 4: Use assigned artifact ID from plan FIRST (planning phase assigned it)
            # CRITICAL: Always UPDATE if artifact exists (assigned during planning)
            # Fallback to searching existing_artifacts if not assigned
            existing_artifact_id = assigned_artifact_id
            
            if not existing_artifact_id:
                # Try name-based resolution if agent has artifact name (NEW: programmatic guardrail)
                agent_roster = widget_config.get("agentRoster", [])
                agent_config = next(
                    (a for a in agent_roster if a.get("agentId") == step.agent_id),
                    None
                )
                if agent_config:
                    artifact_name = agent_config.get("artifactName") or agent_config.get("artifactTitle")
                    if artifact_name:
                        # Use planner's resolution method programmatically
                        from app.services.agent_execution_planner import get_agent_execution_planner
                        planner = get_agent_execution_planner()
                        existing_artifact_id = planner._resolve_artifact_name_to_id(
                            existing_artifacts=existing_artifacts,
                            artifact_name=artifact_name,
                            artifact_type=artifact_type
                        )
                        if existing_artifact_id:
                            logger.info(
                                f"[AGENT_COORD] ✅ Resolved artifact '{artifact_name}' "
                                f"to ID {existing_artifact_id} via name-based fallback"
                            )
                
                # Fallback: Type-based search if name resolution failed
                if not existing_artifact_id:
                    # 🔴 CRITICAL FIX (TASK 0.1): existing_artifacts should already be validated at entry point
                    # But add defensive check here too (should never trigger if entry point validation works)
                    if existing_artifacts and not isinstance(existing_artifacts, list):
                        logger.error(
                            f"[AGENT_COORD] CRITICAL: existing_artifacts is STILL not a list at fallback check, "
                            f"got {type(existing_artifacts).__name__}. This should have been caught at entry point!"
                        )
                        # This should never happen if entry point validation works, but handle it defensively
                        existing_artifacts = []
                    # Validate all items are dicts
                    elif existing_artifacts and not all(isinstance(a, dict) for a in existing_artifacts):
                        logger.warning(
                            f"[AGENT_COORD] existing_artifacts contains non-dict items. "
                            f"Types: {[type(a).__name__ for a in existing_artifacts[:5]]}. Filtering..."
                        )
                        # Filter to only dicts for safety
                        existing_artifacts = [a for a in existing_artifacts if isinstance(a, dict)]
                    
                    # Search for matching artifact (fallback if not assigned during planning)
                    for artifact in existing_artifacts:
                        # Artifacts use 'type' field (not 'artifactType') per Convex schema
                        artifact_type_field = artifact.get("type") or artifact.get("artifactType")
                        if artifact_type_field == artifact_type:
                            existing_artifact_id = artifact.get("_id") or artifact.get("artifact_id")
                            logger.info(
                                f"[AGENT_COORD] Found matching artifact {existing_artifact_id} "
                                f"for agent {step.agent_id} (type-based fallback search)"
                            )
                            break
            
            if existing_artifact_id:
                # Note: We don't have access to plan.steps in this function to check for other agents
                # This is just informational logging - the artifact update will proceed regardless
                logger.info(
                    f"[AGENT_COORD] ✅ Agent {step.agent_id} will UPDATE existing artifact {existing_artifact_id} "
                    f"(type: {artifact_type})"
                )
            else:
                logger.info(
                    f"[AGENT_COORD] Agent {step.agent_id} will CREATE new {artifact_type} artifact "
                    f"(no existing artifact found)"
                )
            
            # Step 5: Save agent output as artifact using generate_single_artifact() pattern
            # Artifact type already validated and model retrieved above
            
            # Build artifact using ArtifactCreate model (CORRECT: artifacts table, not widgetOutputs)
            widget_id = widget_config.get("_id") or widget_config.get("widget_id", "")
            widget_title = widget_config.get("title", "Unknown Widget")
            widget_type = widget_config.get("widget_type", "unknown")
            
            # Use agent output as artifact data (agent already generated the content)
            # Convert output_data (BaseArtifactAIGenerated) to BaseArtifactCreate using helper method
            from app.models.artifacts import BaseArtifactAIGenerated, BaseArtifactCreate
            
            # LENIENT MODE: Try to parse, but fallback to wrapping raw output if validation fails
            # Priority is saving to Convex even if format is wrong
            ai_artifact = None
            try:
                # Convert output_data to BaseArtifactAIGenerated if needed
                if hasattr(output_data, 'model_dump'):
                    # Already a Pydantic model - convert to dict then validate
                    ai_artifact_dict = output_data.model_dump(by_alias=True)
                    # CRITICAL: Ensure type is valid before validation
                    from app.models.artifact_registry import VALID_ARTIFACT_TYPES
                    if ai_artifact_dict.get("type") not in VALID_ARTIFACT_TYPES:
                        ai_artifact_dict["type"] = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else "structured_list"
                    ai_artifact = BaseArtifactAIGenerated.model_validate(ai_artifact_dict)
                else:
                    # Already a dict - try to validate, but be lenient
                    if isinstance(output_data, dict):
                        # Try to extract fields from various possible structures
                        normalized_data = {}
                        
                        # Extract type (try multiple possible keys/locations)
                        # CRITICAL: Ensure type is always valid Convex type
                        from app.models.artifact_registry import VALID_ARTIFACT_TYPES
                        extracted_type = (
                            output_data.get("type") or 
                            output_data.get("artifactType") or 
                            artifact_type or 
                            None
                        )
                        # Validate extracted type is valid, fallback to artifact_type or "structured_list"
                        if extracted_type and extracted_type in VALID_ARTIFACT_TYPES:
                            normalized_data["type"] = extracted_type
                        elif artifact_type and artifact_type in VALID_ARTIFACT_TYPES:
                            normalized_data["type"] = artifact_type
                        else:
                            normalized_data["type"] = "structured_list"  # Safe default
                        
                        # Extract dataModel (try multiple possible keys/locations)
                        # ✅ FIX: Check if key exists explicitly before falling back (empty dict is valid)
                        extracted_data_model = None
                        if "dataModel" in output_data:
                            extracted_data_model = output_data.get("dataModel")
                        elif "data_model" in output_data:
                            extracted_data_model = output_data.get("data_model")
                        elif "schema" in output_data:
                            extracted_data_model = output_data.get("schema")
                        elif "model" in output_data:
                            extracted_data_model = output_data.get("model")
                        
                        # CRITICAL: Ensure dataModel has valid layout (fix invalid layouts before validation)
                        if extracted_data_model:
                            normalized_data["dataModel"] = extracted_data_model
                            # Fix invalid layouts immediately
                            if isinstance(extracted_data_model, dict):
                                layout = extracted_data_model.get("layout")
                                if layout:
                                    # Validate layout matches artifact type (using centralized helper)
                                    artifact_type_for_layout = normalized_data.get("type", "structured_list")
                                    allowed_layouts = get_allowed_layouts(artifact_type_for_layout)
                                    if layout not in allowed_layouts:
                                        # Invalid layout - fix it
                                        fixed_layout = get_default_layout(artifact_type_for_layout)
                                        logger.warning(
                                            f"[AGENT_COORD] Invalid layout '{layout}' for {artifact_type_for_layout}. "
                                            f"Auto-fixing to '{fixed_layout}' before validation"
                                        )
                                        normalized_data["dataModel"]["layout"] = fixed_layout
                                else:
                                    # Missing layout - add default (using centralized helper)
                                    default_layout = get_default_layout(artifact_type_for_layout)
                                    normalized_data["dataModel"]["layout"] = default_layout
                                    logger.warning(f"[AGENT_COORD] Missing layout in dataModel. Auto-set to '{default_layout}'")
                        else:
                            # No dataModel found - use empty dict with default layout (will be fixed by runtime validation below)
                            logger.warning(f"[AGENT_COORD] No 'dataModel' key found in output_data. Using empty dict with default layout.")
                            # Set default layout based on artifact type (using centralized helper)
                            default_layout = get_default_layout(normalized_data.get("type", "structured_list"))
                            normalized_data["dataModel"] = {"layout": default_layout}
                        
                        # Extract data (try multiple possible keys/locations)
                        # ✅ FIX: Don't use entire output_data as fallback - that causes nesting
                        # Check if "data" key exists explicitly (even if empty) before falling back
                        extracted_data = None
                        if "data" in output_data:
                            # Key exists - use it even if empty (empty list/dict is valid)
                            extracted_data = output_data.get("data")
                        elif "content" in output_data:
                            extracted_data = output_data.get("content")
                        elif "items" in output_data:
                            extracted_data = output_data.get("items")
                        
                        # ✅ FIX: For structured_list, ensure data is a list (not empty dict)
                        if artifact_type == "structured_list":
                            if extracted_data is None:
                                # No data key found - use empty list (correct default)
                                logger.warning(f"[AGENT_COORD] No 'data' key found in output_data. Using empty list as default for structured_list.")
                                normalized_data["data"] = []
                            elif isinstance(extracted_data, list):
                                # Already a list - use as-is
                                normalized_data["data"] = extracted_data
                            elif isinstance(extracted_data, dict):
                                # Dict - check if it's empty or contains nested structure
                                if len(extracted_data) == 0:
                                    # Empty dict - convert to empty list
                                    logger.warning(f"[AGENT_COORD] Empty dict for 'data' field. Converting to empty list for structured_list.")
                                    normalized_data["data"] = []
                                elif "data" in extracted_data and isinstance(extracted_data.get("data"), list):
                                    # Nested structure: {data: [...]}
                                    logger.info(f"[AGENT_COORD] Found nested 'data' key in extracted_data. Extracting list.")
                                    normalized_data["data"] = extracted_data.get("data")
                                elif "items" in extracted_data and isinstance(extracted_data.get("items"), list):
                                    # Nested structure: {items: [...]}
                                    logger.info(f"[AGENT_COORD] Found nested 'items' key in extracted_data. Extracting list.")
                                    normalized_data["data"] = extracted_data.get("items")
                                else:
                                    # Non-empty dict that doesn't contain a list - might be a single row
                                    # But for structured_list, we need a list of rows
                                    logger.warning(f"[AGENT_COORD] 'data' is a non-empty dict without nested list. Converting to single-item list for structured_list.")
                                    normalized_data["data"] = [extracted_data]  # Wrap as single row
                            else:
                                # Other type - convert to list
                                logger.warning(f"[AGENT_COORD] 'data' is {type(extracted_data)}. Converting to list for structured_list.")
                                normalized_data["data"] = [{"content": str(extracted_data)}]
                        else:
                            # Other artifact types - use extracted_data as-is (or empty dict if None)
                            normalized_data["data"] = extracted_data if extracted_data is not None else {}
                        
                        # Extract tags
                        normalized_data["tags"] = (
                            output_data.get("tags") or
                            output_data.get("tag") or
                            None
                        )
                        
                        # Extract title explicitly (ensure title is preserved during normalization)
                        normalized_data["title"] = (
                            output_data.get("title") or
                            output_data.get("artifactTitle") or
                            output_data.get("name") or
                            None
                        )
                        
                        if normalized_data.get("title"):
                            logger.debug(f"[AGENT_COORD] Title extracted during normalization: '{normalized_data['title']}'")
                        else:
                            logger.warning(f"[AGENT_COORD] No title found in output_data during normalization")
                        
                        # Use model_validate with defaults - will use defaults for missing fields
                        ai_artifact = BaseArtifactAIGenerated.model_validate(normalized_data)
                    else:
                        # Not a dict - wrap it as data
                        # CRITICAL: Ensure type is always valid Convex type AND layout is valid
                        from app.models.artifact_registry import VALID_ARTIFACT_TYPES
                        final_type = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else "structured_list"
                        
                        # CRITICAL: Set valid layout (using centralized helper)
                        default_layout = get_default_layout(final_type)
                        
                        ai_artifact = BaseArtifactAIGenerated(
                            type=final_type,
                            data_model={"layout": default_layout},
                            data=output_data,
                            tags=None
                        )
            except Exception as parse_error:
                # CRITICAL: Don't fail - wrap raw output and save anyway
                logger.warning(
                    f"[AGENT_COORD] Failed to parse artifact output (lenient mode): {parse_error}. "
                    f"Wrapping raw output and saving anyway."
                )
                logger.debug(f"[AGENT_COORD] Raw output_data: {output_data}")
                
                # Wrap whatever we got into a valid structure
                # CRITICAL: Ensure type is always valid Convex type AND layout is valid
                from app.models.artifact_registry import VALID_ARTIFACT_TYPES
                final_type = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else "structured_list"
                
                # CRITICAL: Set valid layout for fallback artifact (using centralized helper)
                fallback_layout = get_default_layout(final_type)
                
                ai_artifact = BaseArtifactAIGenerated(
                    type=final_type,
                    data_model={"raw": True, "parse_error": str(parse_error), "layout": fallback_layout},
                    data=output_data if isinstance(output_data, (dict, list)) else {"raw_content": str(output_data)},
                    tags=None
                )
            
            # Validate and auto-fix layout (CRITICAL: Frontend compatibility)
            # Convert to dict for manipulation
            ai_artifact_dict = ai_artifact.model_dump(by_alias=True) if hasattr(ai_artifact, 'model_dump') else {
                "type": ai_artifact.type,
                "title": ai_artifact.title,
                "dataModel": ai_artifact.data_model,
                "data": ai_artifact.data,
                "tags": ai_artifact.tags
            }
            
            from app.models.artifact_registry import VALID_ARTIFACT_TYPES
            if artifact_type and artifact_type in VALID_ARTIFACT_TYPES:
                layout = ai_artifact_dict.get("dataModel", {}).get("layout")
                
                # Validate layout using centralized helper
                allowed = get_allowed_layouts(artifact_type)
                
                if not layout:
                    # Missing layout - use default
                    default_layout = get_default_layout(artifact_type)
                    ai_artifact_dict["dataModel"]["layout"] = default_layout
                    logger.warning(
                        f"[AGENT_COORD] Missing layout for {artifact_type}. "
                        f"Auto-set to default: '{default_layout}'"
                    )
                elif layout not in allowed:
                    # Invalid layout - auto-fix to first allowed
                    fixed_layout = get_default_layout(artifact_type)
                    logger.warning(
                        f"[AGENT_COORD] Invalid layout '{layout}' for {artifact_type}. "
                        f"Expected one of: {allowed}. Auto-fixing to '{fixed_layout}'"
                    )
                    ai_artifact_dict["dataModel"]["layout"] = fixed_layout
                    logger.info(f"[AGENT_COORD] ✅ Fixed layout to '{fixed_layout}'")
                else:
                    logger.debug(f"[AGENT_COORD] ✅ Valid layout '{layout}' for {artifact_type}")
            
            # Validate and auto-generate title (CRITICAL: User experience)
            artifact_title = ai_artifact_dict.get("title")
            logger.debug(f"[AGENT_COORD] Title extracted: '{artifact_title}' (type: {type(artifact_title).__name__})")
            
            if not artifact_title or not str(artifact_title).strip():
                # Generate descriptive fallback title (using centralized helper)
                artifact_title = get_type_label(artifact_type, widget_title)
                ai_artifact_dict["title"] = artifact_title
                logger.warning(
                    f"[AGENT_COORD] Missing title for {artifact_type}. "
                    f"Auto-generated: '{artifact_title}'"
                )
            else:
                # Validate title length (3-10 words recommended)
                title_words = str(artifact_title).strip().split()
                logger.debug(f"[AGENT_COORD] Title before validation: '{artifact_title}' ({len(title_words)} words)")
                if len(title_words) < 2:
                    logger.warning(
                        f"[AGENT_COORD] Title too short: '{artifact_title}'. "
                        f"Consider generating more descriptive title."
                    )
                elif len(title_words) > 15:
                    logger.warning(
                        f"[AGENT_COORD] Title too long: '{artifact_title}'. "
                        f"Consider shortening to 3-10 words."
                    )
                logger.debug(f"[AGENT_COORD] ✅ Valid title: '{artifact_title}'")
            
            # Reconstruct ai_artifact with validated data
            ai_artifact = BaseArtifactAIGenerated.model_validate(ai_artifact_dict)
            
            # Log title after Pydantic validation to detect overwrites
            if ai_artifact.title != artifact_title:
                logger.warning(
                    f"[AGENT_COORD] Title changed during Pydantic validation: "
                    f"'{artifact_title}' → '{ai_artifact.title}'"
                )
            logger.debug(f"[AGENT_COORD] Title after Pydantic validation: '{ai_artifact.title}'")
            
            # LENIENT MODE: Validate structured_list artifact but don't block saving
            # Priority is saving to Convex even if structure isn't perfect
            if artifact_type == "structured_list":
                data_model = ai_artifact.data_model
                if not isinstance(data_model, dict):
                    logger.warning(f"[AGENT_COORD] Invalid dataModel for structured_list: expected dict, got {type(data_model)}. Saving anyway.")
                    # Fix it - ensure data_model is a dict
                    ai_artifact.data_model = {}
                elif "layout" not in data_model:
                    logger.warning(f"[AGENT_COORD] Missing 'layout' in dataModel for structured_list. Saving anyway.")
                    # Add default layout
                    ai_artifact.data_model.setdefault("layout", "list")
                elif "fields" not in data_model or not isinstance(data_model.get("fields"), list):
                    logger.warning(f"[AGENT_COORD] Missing or invalid 'fields' array in dataModel for structured_list. Saving anyway.")
                    # Add default fields array
                    ai_artifact.data_model.setdefault("fields", [])
                elif len(data_model.get("fields", [])) == 0:
                    logger.warning(f"[AGENT_COORD] Empty 'fields' array in dataModel for structured_list. Saving anyway.")
                    # Keep empty - will be fixed later if needed
                
                # LENIENT: Ensure data is a list, but don't fail if it's not
                data = ai_artifact.data
                if not isinstance(data, list):
                    logger.warning(f"[AGENT_COORD] Invalid data for structured_list: expected list, got {type(data)}. Converting to list.")
                    # ✅ FIX: Don't wrap dict in list - extract actual data content
                    # If data is a dict, it might contain the actual list under a key
                    if isinstance(data, dict):
                        # Check if dict contains actual data array under common keys
                        if "data" in data and isinstance(data.get("data"), list):
                            # Nested structure: {data: [...]}
                            ai_artifact.data = data.get("data")
                        elif "items" in data and isinstance(data.get("items"), list):
                            # Nested structure: {items: [...]}
                            ai_artifact.data = data.get("items")
                        elif "content" in data and isinstance(data.get("content"), list):
                            # Nested structure: {content: [...]}
                            ai_artifact.data = data.get("content")
                        else:
                            # Dict doesn't contain a list - check if it looks like a data row
                            # If it has keys that match expected fields, treat it as a single row
                            # Otherwise, log error and use empty list
                            logger.error(f"[AGENT_COORD] ❌ Data is dict but doesn't contain list. Dict keys: {list(data.keys())}. Using empty list.")
                            ai_artifact.data = []  # Use empty list instead of wrapping
                    else:
                        # Not a dict or list - convert to empty list (safer than wrapping)
                        logger.warning(f"[AGENT_COORD] Data is {type(data)}, converting to empty list")
                        ai_artifact.data = []
                    data = ai_artifact.data
                
                # Get expected field keys from schema (if available)
                field_keys = set()
                if isinstance(data_model, dict) and isinstance(data_model.get("fields"), list):
                    field_keys = {field.get("key") for field in data_model.get("fields", []) if isinstance(field, dict) and "key" in field}
                
                # LENIENT: Warn about nested structures but don't fail
                if isinstance(data, list):
                    for idx, row in enumerate(data):
                        if not isinstance(row, dict):
                            logger.warning(f"[AGENT_COORD] Invalid data row {idx} for structured_list: expected dict, got {type(row)}. Skipping validation.")
                            continue
                        
                        # Check for nested structures (warn only)
                        for key, value in row.items():
                            if isinstance(value, (list, dict)):
                                # Allow empty lists/dicts and simple arrays of primitives (for badge/select options)
                                if isinstance(value, list) and len(value) > 0 and not all(isinstance(item, (str, int, float, bool)) for item in value):
                                    logger.warning(f"[AGENT_COORD] Nested structure detected in data[{idx}].{key}: {type(value)}. Saving anyway.")
                                elif isinstance(value, dict) and len(value) > 0:
                                    logger.warning(f"[AGENT_COORD] Nested object detected in data[{idx}].{key}. Saving anyway.")
                        
                        # Warn if row has unexpected keys (but don't fail - might be extra fields)
                        if field_keys:
                            unexpected_keys = set(row.keys()) - field_keys
                            if unexpected_keys:
                                logger.warning(f"[AGENT_COORD] data[{idx}] has unexpected keys: {unexpected_keys}. Expected: {field_keys}")
            
            # CRITICAL: Final validation - ensure type is always valid Convex type before saving
            from app.models.artifact_registry import VALID_ARTIFACT_TYPES
            if ai_artifact.type not in VALID_ARTIFACT_TYPES:
                logger.warning(
                    f"[AGENT_COORD] Invalid artifact type '{ai_artifact.type}' detected. "
                    f"Fixing to valid type: {artifact_type or 'report'}"
                )
                # Use artifact_type from step config if valid, otherwise use "structured_list"
                ai_artifact.type = artifact_type if (artifact_type and artifact_type in VALID_ARTIFACT_TYPES) else "report"
            
            # Use helper method to convert AI-generated artifact to Create model
            artifact_create = BaseArtifactCreate.from_ai_generated(
                ai_artifact=ai_artifact,
                project_id=project_id,
                user_id=user_id,
                widget_id=widget_id
            )
            
            # 🔍 DEBUG: Log final artifact structure before saving
            artifact_dict = artifact_create.model_dump(by_alias=True, exclude_none=True)
            logger.info(f"[AGENT_COORD] 🔍 Final artifact_dict keys: {list(artifact_dict.keys())}")
            logger.info(f"[AGENT_COORD] 🔍 Final artifact_dict['data'] type: {type(artifact_dict.get('data'))}, length: {len(artifact_dict.get('data')) if isinstance(artifact_dict.get('data'), (list, dict)) else 'N/A'}")
            logger.info(f"[AGENT_COORD] 🔍 Final artifact_dict['dataModel'] type: {type(artifact_dict.get('dataModel'))}, keys: {list(artifact_dict.get('dataModel', {}).keys()) if isinstance(artifact_dict.get('dataModel'), dict) else 'N/A'}")
            if isinstance(artifact_dict.get('data'), list) and len(artifact_dict.get('data', [])) > 0:
                logger.info(f"[AGENT_COORD] 🔍 First data item keys: {list(artifact_dict.get('data')[0].keys()) if isinstance(artifact_dict.get('data')[0], dict) else 'N/A'}")
            # 🔴 CRITICAL FIX (TASK 0.4): Removed incorrect warning about "data should be list"
            # Different artifact types have different data structures:
            # - analysis/summary artifacts: data should be dict ✅
            # - structured_list artifacts: data should be list ✅
            # Proper schema validation will be added in TASK 1.1
            
            # Save to Convex using artifacts API (CORRECT: api/artifacts/create, not api/widgetOutputs/create)
            from app.convex_toolkit.api.artifacts_convex import (
                create_artifact,
                update_artifact
            )
            
            artifact_id = None
            if existing_artifact_id:
                # Update existing artifact
                update_response = await update_artifact(
                    artifact_id=existing_artifact_id,
                    data=artifact_create.data,
                    tags=artifact_create.tags,
                    updated_by=widget_id
                )
                if update_response.success:
                    artifact_id = existing_artifact_id
                    logger.info(
                        f"[AGENT_COORD] Updated artifact {artifact_id} "
                        f"(type: {artifact_type})"
                    )
                else:
                    logger.error(
                        f"[AGENT_COORD] Failed to update artifact {existing_artifact_id}: {update_response.error}"
                    )
            else:
                # Create new artifact
                create_response = await create_artifact(artifact_create)
                if create_response.success and create_response.data:
                    artifact_id = create_response.data  # Returns artifact ID string
                    logger.info(
                        f"[AGENT_COORD] Created artifact {artifact_id} "
                        f"(type: {artifact_type})"
                    )
                else:
                    logger.error(
                        f"[AGENT_COORD] Failed to create artifact: {create_response.error}"
                    )
            
            # Step 6: Post artifact creation to chat immediately
            if artifact_id:
                factory = get_conversational_factory()
                family_identity = widget_config.get("familyIdentity", {})
                family_name = family_identity.get("familyName", "Widget")
                widget_id = widget_config.get("_id") or widget_config.get("widget_id")
                
                post_result = await factory.post_artifact_creation(
                    project_id=project_id,
                    user_id=user_id,
                    artifact_id=artifact_id,
                    artifact_type=artifact_type,
                    artifact_title=f"{step.role_name} Output",
                    widget_id=widget_id,
                    family_name=family_name,
                    conversation_id=conversation_id  # Pass conversation_id from chat
                )
                
                if post_result.success:
                    logger.info(
                        f"[AGENT_COORD] Posted artifact {artifact_id} to conversation"
                    )
                else:
                    logger.warning(
                        f"[AGENT_COORD] Failed to post artifact to chat: {post_result.error}"
                    )
            
            return {
                "agent_output": agent_output,
                "artifact_id": artifact_id,
                "artifact_type": artifact_type,
                "success": True
            }
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            logger.error(
                f"[AGENT_COORD] Agent {step.agent_id} execution failed: {e}",
                exc_info=True
            )
            
            # Return failed AgentOutput
            failed_output = AgentOutput(
                agent_id=step.agent_id,
                role_name=step.role_name,
                output_data={},
                execution_time_seconds=execution_time,
                success=False,
                error=str(e),
                session_summary=None
            )
            
            return {
                "agent_output": failed_output,
                "artifact_id": None,
                "artifact_type": None,
                "success": False
            }


# Singleton instance
_agent_coordinator: Optional['AgentCoordinator'] = None
_coordinator_lock = threading.Lock()


def get_agent_coordinator() -> AgentCoordinator:
    """Get singleton coordinator instance (thread-safe)."""
    global _agent_coordinator
    if _agent_coordinator is None:
        with _coordinator_lock:
            if _agent_coordinator is None:
                _agent_coordinator = AgentCoordinator()
    return _agent_coordinator
