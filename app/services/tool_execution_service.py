"""
Tool Execution Service

Dedicated service for tool execution.
Pattern: Mirrors agent_factory.py - centralized, declarative, extensible.

Responsibilities:
1. Execute tools based on tool list from orchestrator
2. Post results to A2A notes
3. Return execution summary for dependency tracking
"""
import logging
import threading
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.agents.agent_factory import run_agent
from app.agents.tool_selector import get_tool_selector
from app.models.tool_execution_models import ToolExecutionResult
from app.models.agent_invocation_models import ContextProfile
from app.convex_toolkit.api.a2a_notes_convex import store_a2a_note

logger = logging.getLogger(__name__)


def _format_tool_result(tool_result: Any) -> str:
    """
    Format tool result for logging.
    Matches the formatting from agent_coordinator.py.
    """
    if tool_result is None:
        return "None"
    
    if isinstance(tool_result, str):
        try:
            import json
            tool_result_parsed = json.loads(tool_result)
            return _format_tool_result(tool_result_parsed)
        except:
            return f"{tool_result[:500]}..." if len(tool_result) > 500 else tool_result
    
    elif isinstance(tool_result, list):
        result_str = f"List with {len(tool_result)} item(s)"
        if len(tool_result) > 0:
            first_item = tool_result[0]
            if isinstance(first_item, dict):
                if 'subject' in first_item or 'from' in first_item or 'snippet' in first_item:
                    result_str += f" (Emails)"
                result_str += f"\n      First item: {str(first_item)[:200]}..."
            else:
                result_str += f"\n      First item: {str(first_item)[:200]}..."
        return result_str
    
    elif isinstance(tool_result, dict):
        result_str = f"Dict with keys: {list(tool_result.keys())[:10]}"
        if 'emails' in tool_result:
            emails = tool_result.get('emails', [])
            if isinstance(emails, list):
                result_str += f"\n      Emails: {len(emails)} email(s)"
        else:
            result_str += f"\n      Preview: {str(tool_result)[:300]}..."
        return result_str
    
    else:
        result_str = str(tool_result)
        return f"{result_str[:500]}..." if len(result_str) > 500 else result_str


def _extract_tool_calls(run_output: Any) -> List[Dict[str, Any]]:
    """
    Extract tool calls from run_output.
    EXACT COPY of agent_coordinator._extract_and_log_tool_calls pattern (Gold Standard).
    LAW I: Copy the working pattern exactly.
    """
    tool_calls_data = []
    tool_calls_found = 0
    tool_call_names = []
    
    try:
        # Check 1: Direct tool_calls attribute (agno v2.1+) - GOLD STANDARD PATTERN
        if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
            tool_calls_list = list(run_output.tool_calls) if not isinstance(run_output.tool_calls, list) else run_output.tool_calls
            tool_calls_found = len(tool_calls_list)
            
            logger.info(f"[ToolExecutionService] 🔧 Found {tool_calls_found} tool call(s) on run_output.tool_calls")
            
            # Extract each tool call - EXACT GOLD STANDARD PATTERN
            for idx, tool_call in enumerate(tool_calls_list, 1):
                try:
                    # Extract tool call attributes (handle different agno versions) - GOLD STANDARD
                    tool_name = getattr(tool_call, 'name', None) or getattr(tool_call, 'function', {}).get('name', 'unknown') if hasattr(tool_call, 'function') else 'unknown'
                    tool_args = getattr(tool_call, 'args', None) or getattr(tool_call, 'arguments', None) or getattr(tool_call, 'function', {}).get('arguments', {}) if hasattr(tool_call, 'function') else {}
                    tool_result = getattr(tool_call, 'result', None)  # GOLD STANDARD: Results are here
                    tool_error = getattr(tool_call, 'error', None)
                    
                    # Handle string arguments (JSON parse if needed) - GOLD STANDARD
                    if isinstance(tool_args, str):
                        try:
                            import json
                            tool_args = json.loads(tool_args)
                        except:
                            pass
                    
                    tool_call_names.append(tool_name)
                    
                    # Log tool call details - GOLD STANDARD
                    logger.info(f"[ToolExecutionService] 🔧 Tool call {idx}/{tool_calls_found}: {tool_name}")
                    logger.info(f"[ToolExecutionService]    Args: {tool_args}")
                    
                    # Determine success - GOLD STANDARD (note: success = no error, not result exists)
                    success = tool_error is None
                    
                    # Store result in structured format (preserve original structure) - GOLD STANDARD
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
                    
                    # Prepare tool call data for A2A note - GOLD STANDARD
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
                    
                    # Log result preview - GOLD STANDARD
                    if success:
                        logger.info(f"[ToolExecutionService]    ✅ Result: {_format_tool_result(tool_result)}")
                    else:
                        logger.warning(f"[ToolExecutionService]    ❌ Error: {tool_error}")
                        
                except Exception as e:
                    logger.error(
                        f"[ToolExecutionService] Error extracting tool call {idx}: {e}",
                        exc_info=True
                    )
        
        # Check 2: Tool calls in messages (agno v2.0 pattern) - also check for tool results - GOLD STANDARD
        if hasattr(run_output, 'messages') and run_output.messages:
            logger.info(f"[ToolExecutionService] 🔍 Checking {len(run_output.messages)} messages for tool calls and results...")
            
            for i, msg in enumerate(run_output.messages):
                msg_role = getattr(msg, 'role', 'unknown')
                
                # Check for tool calls (assistant messages) - GOLD STANDARD
                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    msg_tool_calls = list(msg.tool_calls) if isinstance(msg.tool_calls, list) else [msg.tool_calls]
                    tool_calls_found += len(msg_tool_calls)
                    
                    logger.info(f"[ToolExecutionService] ✅ Found {len(msg_tool_calls)} tool call(s) in message {i} (role: {msg_role})")
                    
                    for j, tool_call in enumerate(msg_tool_calls):
                        try:
                            # Handle different tool_call structures (agno v2.0 vs v2.1+) - GOLD STANDARD
                            tool_name = 'unknown'
                            tool_args = {}
                            tool_call_id = None
                            
                            # Pattern 1: tool_call.name (agno v2.1+) - GOLD STANDARD
                            if hasattr(tool_call, 'name'):
                                tool_name = tool_call.name
                                tool_args = getattr(tool_call, 'args', {}) or getattr(tool_call, 'arguments', {})
                                tool_call_id = getattr(tool_call, 'id', None)
                            # Pattern 2: tool_call.function.name (agno v2.0) - GOLD STANDARD
                            elif hasattr(tool_call, 'function'):
                                if hasattr(tool_call.function, 'name'):
                                    tool_name = tool_call.function.name
                                if hasattr(tool_call.function, 'arguments'):
                                    import json
                                    try:
                                        tool_args = json.loads(tool_call.function.arguments) if isinstance(tool_call.function.arguments, str) else tool_call.function.arguments
                                    except:
                                        tool_args = {}
                                tool_call_id = getattr(tool_call, 'id', None)
                            # Pattern 3: Check if tool_call is a dict (some structures) - GOLD STANDARD
                            elif isinstance(tool_call, dict):
                                tool_name = tool_call.get('name') or tool_call.get('function', {}).get('name', 'unknown')
                                tool_args = tool_call.get('args') or tool_call.get('arguments') or tool_call.get('function', {}).get('arguments', {})
                                tool_call_id = tool_call.get('id')
                            
                            tool_call_names.append(tool_name)
                            logger.info(f"[ToolExecutionService]    Tool call {j+1}: {tool_name}({tool_args})")
                            
                            # FIX: Create entry for tool calls found in messages (async execution pattern)
                            # In async execution, tool calls are in messages but results may come later or not at all
                            # We create entries here so they're tracked even if no tool result messages appear
                            tool_call_data = {
                                "name": tool_name,
                                "args": tool_args,
                                "result": None,  # Will be filled if tool result message appears
                                "resultType": None,
                                "success": False,  # Will be updated to True if result appears
                                "error": None,
                                "timestamp": int(datetime.now().timestamp() * 1000)
                            }
                            tool_calls_data.append(tool_call_data)
                            logger.info(f"[ToolExecutionService]    Created tool call entry for {tool_name} (id: {tool_call_id}) - awaiting result")
                        except Exception as e:
                            logger.error(f"[ToolExecutionService] Error parsing tool call {j+1} in message {i}: {e}", exc_info=True)
                
                # Check for tool results (tool messages) - THIS IS WHERE TOOL RESULTS APPEAR - GOLD STANDARD
                if msg_role == 'tool' and hasattr(msg, 'content'):
                    tool_result_content = msg.content
                    tool_name_from_msg = getattr(msg, 'name', None) or getattr(msg, 'tool_call_id', None) or 'unknown_tool'
                    
                    logger.info(f"[ToolExecutionService] 📧 TOOL RESULT in message {i} (tool: {tool_name_from_msg}):")
                    logger.info(f"[ToolExecutionService]    {_format_tool_result(tool_result_content)}")
                    
                    # Try to find matching tool call data and update it - GOLD STANDARD
                    found_match = False
                    for tool_call_data in tool_calls_data:
                        if tool_call_data.get('name') == tool_name_from_msg:
                            tool_call_data['result'] = tool_result_content
                            tool_call_data['resultType'] = type(tool_result_content).__name__
                            tool_call_data['success'] = True  # Assume success if we got a result
                            found_match = True
                            break
                    
                    # If no match found, create new entry for this tool result - GOLD STANDARD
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
                        logger.info(f"[ToolExecutionService]    Created tool call entry for {tool_name_from_msg} from tool result")
                    
        # Summary logging - GOLD STANDARD
        if tool_calls_found > 0:
            logger.info(f"[ToolExecutionService] ✅✅✅ TOOL EXECUTION SUMMARY:")
            logger.info(f"[ToolExecutionService]    Total tool calls: {tool_calls_found}")
            logger.info(f"[ToolExecutionService]    Tools used: {', '.join(set(tool_call_names))}")
        else:
            logger.info(f"[ToolExecutionService] ⚠️ No tool calls detected in the response")
        
    except Exception as e:
        logger.error(
            f"[ToolExecutionService] Error extracting tool calls: {e}",
            exc_info=True
        )
    
    return tool_calls_data


class ToolExecutionService:
    """
    Dedicated service for tool execution.
    
    Pattern: Mirrors agent_factory.py - centralized, declarative, extensible.
    """
    
    _instance: Optional['ToolExecutionService'] = None
    _lock = threading.Lock()  # Pattern 4: Thread-safe singleton
    
    def __new__(cls):
        if cls._instance:
            return cls._instance
        
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(ToolExecutionService, cls).__new__(cls)
                cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if not hasattr(self, '_initialized') or not self._initialized:
            self._initialized = True
    
    async def execute_tools(
        self,
        tool_list: List[str],
        execution_context: Dict[str, Any],
        tool_input: str
    ) -> ToolExecutionResult:
        """
        Execute tools and post results to A2A notes.
        
        Args:
            tool_list: List of tool names (e.g., ["google_search"])
            execution_context: Context dict with user_id, project_id, conversation_id, etc.
            tool_input: What to search/execute (prompt for tool execution)
        
        Returns:
            ToolExecutionResult with success, tool_calls, a2a_note_id
        """
        try:
            user_id = execution_context.get("user_id")
            project_id = execution_context.get("project_id")
            conversation_id = execution_context.get("conversation_id")
            agent_id = execution_context.get("agent_id", "tool_executor")
            role_name = execution_context.get("role_name", "Tool Executor")
            widget_id = execution_context.get("widget_id")
            
            if not user_id:
                return ToolExecutionResult(
                    success=False,
                    error="Missing user_id in execution_context"
                )
            
            # Select tools using tool_selector
            tool_selector = get_tool_selector()
            tool_context = {
                "artifact_type": execution_context.get("artifact_type"),
                "project_id": project_id,
                "widget_config": execution_context.get("widget_config"),
            }
            
            selected_tools = await tool_selector.select_tools(
                agent_type="tool_executor",
                operation="tool_execution",
                context=tool_context,
                user_id=user_id
            )
            
            if not selected_tools:
                logger.warning(f"[ToolExecutionService] No tools selected for tool_list: {tool_list}")
                return ToolExecutionResult(
                    success=False,
                    error="No tools selected"
                )
            
            logger.info(f"[ToolExecutionService] Executing {len(selected_tools)} tool(s) for agent {agent_id}")
            
            # Execute agent with tools
            result = await run_agent(
                user_id=user_id,
                input=tool_input,
                agent_type="tool_executor",
                provider="google",
                model_id="gemini-2.0-flash-exp",
                project_id=project_id,
                widget_id=widget_id,
                session_id=execution_context.get("session_id"),
                operation="tool_execution",
                tools=selected_tools,
                tool_choice="auto",
                context_profile=ContextProfile(
                    include_user_info=False,  # Tool executors don't need user context
                    include_shards=False,  # Tool executors don't need shards
                    include_project_items=False,  # Tool executors don't need project items
                    include_a2a_notes=False,  # Tool executors don't need A2A notes (they create them)
                    manual_overrides={
                        "project_id": project_id,
                        "conversation_id": conversation_id,
                        "content_types": [],  # No content needed for tool executors
                        "vector_search_limit": 0  # No vector search needed
                    }
                )
            )
            
            # Extract tool calls
            tool_calls_data = []
            if hasattr(result, 'run_output') and result.run_output:
                # Debug: Log run_output structure
                run_output = result.run_output
                logger.info(f"[ToolExecutionService] 🔍 run_output structure: has_tool_calls={hasattr(run_output, 'tool_calls')}, has_messages={hasattr(run_output, 'messages')}")
                
                # CRITICAL DEBUG: Check if run_output.tool_calls exists and has results
                if hasattr(run_output, 'tool_calls') and run_output.tool_calls:
                    logger.info(f"[ToolExecutionService] 🔍 run_output.tool_calls exists: {len(run_output.tool_calls)} items")
                    for idx, tc in enumerate(run_output.tool_calls):
                        has_result = hasattr(tc, 'result') and getattr(tc, 'result', None) is not None
                        logger.info(f"[ToolExecutionService] 🔍 Tool call {idx} in run_output.tool_calls: has_result={has_result}, type={type(tc)}")
                        if has_result:
                            logger.info(f"[ToolExecutionService] 🔍 Tool call {idx} result: {type(getattr(tc, 'result'))}")
                else:
                    logger.warning(f"[ToolExecutionService] ⚠️ run_output.tool_calls is empty or missing")
                
                if hasattr(run_output, 'messages') and run_output.messages:
                    logger.info(f"[ToolExecutionService] 🔍 Messages: {len(run_output.messages)} total")
                    for i, msg in enumerate(run_output.messages):
                        msg_role = getattr(msg, 'role', 'unknown')
                        has_tool_calls = hasattr(msg, 'tool_calls') and bool(msg.tool_calls)
                        has_content = hasattr(msg, 'content') and bool(msg.content)
                        content_preview = str(getattr(msg, 'content', ''))[:100] if has_content else ''
                        logger.info(f"[ToolExecutionService] 🔍 Message {i}: role={msg_role}, has_tool_calls={has_tool_calls}, has_content={has_content}, content_preview={content_preview}")
                
                tool_calls_data = _extract_tool_calls(run_output)
            
            # Post to A2A notes (Pattern 2: Backend-to-Convex Bridge)
            a2a_note_id = None
            if tool_calls_data:
                a2a_report = {
                    "agent_id": agent_id,
                    "role_name": role_name,
                    "tool_name": tool_list[0] if tool_list else "unknown",
                    "toolCalls": tool_calls_data,
                    "execution_time": execution_context.get("execution_time")
                }
                
                store_result = await store_a2a_note(
                    agent_id=agent_id,
                    report=a2a_report,
                    conversation_id=conversation_id,
                    project_id=project_id
                )
                
                if store_result.success:
                    # Extract note_id from response data (may be in different formats)
                    a2a_note_id = None
                    if store_result.data:
                        if isinstance(store_result.data, dict):
                            a2a_note_id = store_result.data.get("note_id") or store_result.data.get("noteId") or store_result.data.get("_id")
                        elif isinstance(store_result.data, str):
                            a2a_note_id = store_result.data
                    logger.info(
                        f"[ToolExecutionService] ✅ Posted {len(tool_calls_data)} tool call(s) to A2A notes"
                        + (f" (note_id: {a2a_note_id})" if a2a_note_id else "")
                    )
                else:
                    logger.warning(f"[ToolExecutionService] ⚠️ Failed to post A2A note: {store_result.error}")
            
            return ToolExecutionResult(
                success=True,
                tool_calls=tool_calls_data,
                a2a_note_id=a2a_note_id,
                error=None
            )
            
        except Exception as e:
            logger.error(f"[ToolExecutionService] Tool execution failed: {e}", exc_info=True)
            return ToolExecutionResult(
                success=False,
                error=str(e)
            )


# Singleton instance
_tool_execution_service: Optional[ToolExecutionService] = None

def get_tool_execution_service() -> ToolExecutionService:
    """Get singleton ToolExecutionService instance."""
    global _tool_execution_service
    if _tool_execution_service is None:
        _tool_execution_service = ToolExecutionService()
    return _tool_execution_service

