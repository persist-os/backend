"""
Isolated Gmail Tool Execution Test

Purpose: Test the complete flow of GmailTools initialization, agent creation, and tool execution
to isolate why tools aren't being called in widget execution.

This script replicates the exact flow used in widget_executor.py → artifact_generator.py → run_agent()
to identify where tool execution breaks down.

Usage:
    python -m app.scripts.test_gmail_tool_execution_isolated --user-id <user_id> [--widget-id <widget_id>]
"""

import asyncio
import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional

# Add backend to path
backend_path = Path(__file__).parent.parent.parent
sys.path.insert(0, str(backend_path))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Import after path setup
from app.services.tool_initialization_service import initialize_tool
from app.services.tool_registry import register_all_tools
from app.agents.agent_factory import run_agent
from app.models.agent_invocation_models import ContextProfile


async def test_tool_initialization(user_id: str) -> Optional[Any]:
    """
    Test Step 1: Initialize GmailTools with credentials.
    
    Replicates: widget_executor.py → initialize_tool("GmailTools", user_id)
    """
    logger.info("=" * 80)
    logger.info("STEP 1: TOOL INITIALIZATION")
    logger.info("=" * 80)
    
    try:
        logger.info(f"Initializing GmailTools for user: {user_id}")
        tool_instance = await initialize_tool("GmailTools", user_id)
        
        if tool_instance:
            tool_type = type(tool_instance).__name__
            logger.info(f"✅ Tool initialized successfully")
            logger.info(f"   Type: {tool_type}")
            
            # Inspect tool instance
            tool_methods = [m for m in dir(tool_instance) 
                          if callable(getattr(tool_instance, m)) and not m.startswith('_')]
            logger.info(f"   Available methods: {tool_methods[:10]}...")  # First 10
            
            # Check if tool has expected methods
            expected_methods = ['get_latest_emails', 'get_unread_emails', 'search_emails']
            for method in expected_methods:
                if hasattr(tool_instance, method):
                    logger.info(f"   ✅ Has method: {method}")
                else:
                    logger.warning(f"   ⚠️ Missing method: {method}")
            
            # ✅ PT:50: Verify function descriptions are present after initialization
            if hasattr(tool_instance, 'functions') and tool_instance.functions:
                logger.info("=" * 80)
                logger.info("FUNCTION DESCRIPTION CHECK (PT:50)")
                logger.info("=" * 80)
                missing = []
                for func_name, func_obj in tool_instance.functions.items():
                    if hasattr(func_obj, 'description') and func_obj.description is not None:
                        logger.info(f"   ✅ {func_name}: has description")
                    else:
                        missing.append(func_name)
                        logger.warning(f"   ⚠️ {func_name}: missing description")
                
                if missing:
                    logger.error(f"❌ {len(missing)} functions missing descriptions: {missing}")
                else:
                    logger.info(f"✅ All {len(tool_instance.functions)} functions have descriptions")
            
            return tool_instance
        else:
            logger.error("❌ Tool initialization returned None")
            return None
            
    except Exception as e:
        logger.error(f"❌ Tool initialization failed: {e}", exc_info=True)
        return None


async def test_agent_creation_with_tool(tool_instance: Any, user_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Test Step 2: Create agent with tool attached.
    
    Replicates: artifact_generator.py → run_agent(tools=[tool_instance])
    """
    logger.info("=" * 80)
    logger.info("STEP 2: AGENT CREATION WITH TOOL")
    logger.info("=" * 80)
    
    try:
        # Build prompt with explicit tool usage instructions (same as artifact_generator.py)
        tool_names = [getattr(tool_instance, '__name__', str(type(tool_instance).__name__))]
        tool_instructions = f"""
**🔧 AVAILABLE TOOLS (CRITICAL - USE THESE):**
You have {len([tool_instance])} tool(s) available: {', '.join(tool_names)}

**MANDATORY TOOL USAGE:**
1. **YOU MUST USE THE TOOLS** to fetch real data before generating the artifact
2. **DO NOT generate placeholder data** - use tools to get actual information
3. **Call the tools FIRST**, then use the tool results to populate the artifact
4. **Example:** If you have GmailTools, call it to fetch emails BEFORE creating the summary artifact
5. **Tool results are REAL DATA** - use them to populate artifact fields with actual values

**CRITICAL:** If your responsibilities mention fetching data (emails, files, etc.), YOU MUST USE THE TOOLS. Do not generate placeholder or 'Unknown' values.
"""
        
        test_prompt = f"""You are an EmailRetriever agent. Your task is to retrieve the latest email from the user's Gmail account and create a summary.

{tool_instructions}

**MANDATORY FIRST STEP:**
1. **YOU MUST CALL** GmailTools.get_latest_emails() IMMEDIATELY
2. **WAIT FOR TOOL RESULT** - Do not proceed until you have real email data from the tool
3. **USE REAL DATA** from tool result - Do NOT use placeholder values like "Unknown", "TBD", or "N/A"

**ONLY AFTER TOOL CALL COMPLETES:**
4. Extract key information from the tool result: sender, subject, date, and a brief summary
5. Return a JSON object with this structure using REAL data from the tool result:
{{
  "type": "summary",
  "title": "Latest Email Summary",
  "data": {{
    "keyMetrics": {{
      "sender": "<USE ACTUAL SENDER FROM TOOL RESULT>",
      "subject": "<USE ACTUAL SUBJECT FROM TOOL RESULT>",
      "date": "<USE ACTUAL DATE FROM TOOL RESULT>"
    }},
    "summaryText": "<USE ACTUAL EMAIL CONTENT FROM TOOL RESULT>"
  }}
}}

**CRITICAL:** You MUST see the tool execution in your response BEFORE generating JSON. Do NOT generate JSON without calling the tool first."""
        
        logger.info(f"Created test prompt ({len(test_prompt)} chars)")
        logger.info(f"Prompt includes tool instructions: {'🔧 AVAILABLE TOOLS' in test_prompt}")
        
        # Create context profile (minimal for testing)
        context_profile = ContextProfile(
            include_user_info=True,
            include_shards=False,  # Skip vector search for speed
            include_project_items=False,
            include_a2a_notes=False
        )
        
        logger.info("Creating agent with tool...")
        logger.info(f"   Tool instance: {type(tool_instance).__name__}")
        logger.info(f"   Tool type check: {hasattr(tool_instance, 'get_latest_emails')}")
        
        return {
            "prompt": test_prompt,
            "context_profile": context_profile,
            "tool_instance": tool_instance
        }
        
    except Exception as e:
        logger.error(f"❌ Agent creation setup failed: {e}", exc_info=True)
        return {}


async def test_agent_execution(agent_config: Dict[str, Any], user_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Test Step 3: Execute agent and verify tool calls.
    
    Replicates: run_agent() → agent.arun() → tool execution
    """
    logger.info("=" * 80)
    logger.info("STEP 3: AGENT EXECUTION")
    logger.info("=" * 80)
    
    try:
        prompt = agent_config["prompt"]
        context_profile = agent_config["context_profile"]
        tool_instance = agent_config["tool_instance"]
        
        logger.info("Executing agent with run_agent()...")
        logger.info(f"   Input length: {len(prompt)} chars")
        logger.info(f"   Tools provided: {[type(tool_instance).__name__]}")
        logger.info(f"   Tool has get_latest_emails: {hasattr(tool_instance, 'get_latest_emails')}")
        
        # DEBUG: Inspect tool instance
        logger.info("=" * 80)
        logger.info("TOOL INSPECTION")
        logger.info("=" * 80)
        logger.info(f"   Tool type: {type(tool_instance)}")
        logger.info(f"   Tool class: {type(tool_instance).__name__}")
        logger.info(f"   Tool module: {type(tool_instance).__module__}")
        logger.info(f"   Tool dir (first 20): {[m for m in dir(tool_instance) if not m.startswith('_')][:20]}")
        
        # Check if tool has register method (agno tools need to be registered)
        if hasattr(tool_instance, 'register'):
            logger.info(f"   ✅ Tool has register() method")
        else:
            logger.warning(f"   ⚠️ Tool does NOT have register() method")
        
        # Check if tool is a Toolkit instance
        from agno.tools import Toolkit
        if isinstance(tool_instance, Toolkit):
            logger.info(f"   ✅ Tool is Toolkit instance")
            # Get tools from toolkit
            if hasattr(tool_instance, 'tools'):
                toolkit_tools = tool_instance.tools
                logger.info(f"   Toolkit has {len(toolkit_tools) if toolkit_tools else 0} tools")
                if toolkit_tools:
                    for i, tool in enumerate(toolkit_tools[:5]):  # First 5
                        logger.info(f"      Tool {i+1}: {getattr(tool, '__name__', type(tool).__name__)}")
        else:
            logger.warning(f"   ⚠️ Tool is NOT Toolkit instance (type: {type(tool_instance)})")
        
        logger.info("=" * 80)
        
        # Execute agent (same as artifact_generator.py)
        # CRITICAL: Try Gemini first (better tool calling support than Llama)
        # If Gemini fails, we'll know it's not a model issue
        logger.info("=" * 80)
        logger.info("ATTEMPT 1: Using Gemini (excellent tool calling support)")
        logger.info("=" * 80)
        
        try:
            # TEST: Use "chat" agent type (no artifact structure prompts) to test if artifact structure is overwriting tool results
            # "tool_artifact_executor" agent executes tools and generates artifacts in single pass
            logger.info("✅ Using 'tool_artifact_executor' agent type (tools + artifacts in single pass)")
            logger.info("   This agent type executes tools and generates artifacts directly")
            logger.info("   No two-stage pipeline - single LLM call for 50% cost reduction")
            
            result = await run_agent(
                user_id=user_id,
                input=prompt,
                agent_type="tool_artifact_executor",  # ✅ USE TOOL_ARTIFACT_EXECUTOR (Phase 7: tool_executor deprecated)
                provider="google",  # Changed to Google
                model_id="gemini-2.0-flash-exp",  # Changed to Gemini
                project_id=project_id,
                context_profile=context_profile,
                tools=[tool_instance],  # Pass tool directly
                output_schema=None,  # Not needed for chat, but doesn't hurt
                stream=False
            )
            logger.info("✅ Gemini execution completed")
        except Exception as e:
            logger.error(f"❌ Gemini execution failed: {e}", exc_info=True)
            logger.info("=" * 80)
            logger.info("ATTEMPT 2: Falling back to Llama (may have tool calling issues)")
            logger.info("=" * 80)
            logger.info("✅ Using 'tool_artifact_executor' agent type (tools + artifacts in single pass)")
            result = await run_agent(
                user_id=user_id,
                input=prompt,
                agent_type="tool_artifact_executor",  # ✅ USE TOOL_ARTIFACT_EXECUTOR (Phase 7: tool_executor deprecated)
                provider="azure",
                model_id="llama-4-scout-17b-16e",
                project_id=project_id,
                context_profile=context_profile,
                tools=[tool_instance],  # Pass tool directly
                output_schema=None,  # Not needed for chat, but doesn't hurt
                stream=False
            )
            logger.info("✅ Llama execution completed (fallback)")
        
        logger.info("=" * 80)
        logger.info("EXECUTION RESULTS")
        logger.info("=" * 80)
        
        # Check result structure
        if hasattr(result, 'output_data'):
            logger.info(f"✅ Result has output_data")
            output_data = result.output_data
            logger.info(f"   Output data type: {type(output_data)}")
            
            if isinstance(output_data, dict):
                logger.info(f"   Output keys: {list(output_data.keys())}")
                
                # Check for placeholder data
                if 'data' in output_data:
                    data = output_data['data']
                    if isinstance(data, dict) and 'keyMetrics' in data:
                        metrics = data['keyMetrics']
                        logger.info(f"   Metrics: {json.dumps(metrics, indent=2)}")
                        
                        # Check for placeholder values
                        placeholder_values = ['Unknown', 'N/A', 'placeholder', 'TBD']
                        has_placeholders = any(
                            str(v).lower() in [p.lower() for p in placeholder_values]
                            for v in metrics.values()
                        )
                        
                        if has_placeholders:
                            logger.warning("⚠️ OUTPUT CONTAINS PLACEHOLDER VALUES - Tool may not have been called")
                        else:
                            logger.info("✅ Output contains real data (no placeholders detected)")
        else:
            logger.warning("⚠️ Result does not have output_data attribute")
            logger.info(f"   Result type: {type(result)}")
            logger.info(f"   Result attributes: {dir(result)}")
        
        # Check for tool calls in result
        if hasattr(result, 'tool_calls'):
            tool_calls = result.tool_calls
            logger.info(f"✅ Result has tool_calls: {len(tool_calls) if tool_calls else 0}")
            if tool_calls:
                for i, call in enumerate(tool_calls):
                    logger.info(f"   Tool call {i+1}:")
                    logger.info(f"      Name: {getattr(call, 'name', 'unknown')}")
                    logger.info(f"      Args: {getattr(call, 'args', {})}")
                    logger.info(f"      Result: {str(getattr(call, 'result', None))[:200]}...")
        else:
            logger.warning("⚠️ Result does not have tool_calls attribute")
        
        # ✅ PT:50: Verify function descriptions are present
        logger.info("=" * 80)
        logger.info("FUNCTION DESCRIPTION VERIFICATION (PT:50)")
        logger.info("=" * 80)
        if hasattr(tool_instance, 'functions') and tool_instance.functions:
            missing_descriptions = []
            empty_schemas = []
            for func_name, func_obj in tool_instance.functions.items():
                if hasattr(func_obj, 'description'):
                    if func_obj.description is None:
                        missing_descriptions.append(func_name)
                        logger.warning(f"   ⚠️ {func_name}: description=None")
                    else:
                        logger.info(f"   ✅ {func_name}: has description ({len(func_obj.description)} chars)")
                else:
                    missing_descriptions.append(func_name)
                    logger.warning(f"   ⚠️ {func_name}: no description attribute")
                
                # Check parameter schema
                if hasattr(func_obj, 'parameters'):
                    params = func_obj.parameters
                    if isinstance(params, dict):
                        props = params.get('properties', {})
                        if not props:
                            empty_schemas.append(func_name)
                            logger.warning(f"   ⚠️ {func_name}: empty parameter schema")
                        else:
                            logger.info(f"   ✅ {func_name}: has {len(props)} parameter(s)")
            
            if missing_descriptions:
                logger.error(f"❌ {len(missing_descriptions)} functions missing descriptions: {missing_descriptions}")
            else:
                logger.info(f"✅ All {len(tool_instance.functions)} functions have descriptions")
            
            if empty_schemas:
                logger.warning(f"⚠️ {len(empty_schemas)} functions have empty parameter schemas: {empty_schemas}")
            else:
                logger.info(f"✅ All functions have parameter schemas")
        else:
            logger.warning("⚠️ Tool instance does not have 'functions' attribute - cannot verify descriptions")
        
        # Check agent invocation logs (if available)
        logger.info("=" * 80)
        logger.info("DIAGNOSTIC SUMMARY")
        logger.info("=" * 80)
        logger.info("Check logs above for:")
        logger.info("  1. Tool initialization success")
        logger.info("  2. Agent creation with tool")
        logger.info("  3. Tool calls in execution")
        logger.info("  4. Output data (placeholder vs real)")
        
        return {
            "success": True,
            "result": result,
            "has_tool_calls": hasattr(result, 'tool_calls') and result.tool_calls,
            "has_placeholders": has_placeholders if 'has_placeholders' in locals() else None
        }
        
    except Exception as e:
        logger.error(f"❌ Agent execution failed: {e}", exc_info=True)
        return {"success": False, "error": str(e)}


async def main():
    """Main test execution."""
    parser = argparse.ArgumentParser(description="Test Gmail tool execution flow")
    parser.add_argument("--user-id", required=True, help="User ID for testing")
    parser.add_argument("--project-id", help="Optional project ID")
    parser.add_argument("--widget-id", help="Optional widget ID (for context)")
    
    args = parser.parse_args()
    
    logger.info("=" * 80)
    logger.info("GMAIL TOOL EXECUTION ISOLATED TEST")
    logger.info("=" * 80)
    logger.info(f"User ID: {args.user_id}")
    logger.info(f"Project ID: {args.project_id or 'None'}")
    logger.info(f"Widget ID: {args.widget_id or 'None'}")
    logger.info("")
    
    # Register tools first (required for standalone script execution)
    logger.info("Registering tools...")
    register_all_tools()
    logger.info("✅ Tools registered")
    logger.info("")
    
    # Step 1: Initialize tool
    tool_instance = await test_tool_initialization(args.user_id)
    if not tool_instance:
        logger.error("❌ Test failed at Step 1: Tool initialization")
        return 1
    
    # Step 2: Create agent config
    agent_config = await test_agent_creation_with_tool(
        tool_instance, 
        args.user_id, 
        args.project_id
    )
    if not agent_config:
        logger.error("❌ Test failed at Step 2: Agent creation")
        return 1
    
    # Step 3: Execute agent
    execution_result = await test_agent_execution(
        agent_config,
        args.user_id,
        args.project_id
    )
    
    if execution_result.get("success"):
        logger.info("=" * 80)
        logger.info("✅ TEST COMPLETED")
        logger.info("=" * 80)
        
        if execution_result.get("has_tool_calls"):
            logger.info("✅ Tool calls detected in execution")
        else:
            logger.warning("⚠️ No tool calls detected - check agent configuration")
        
        if execution_result.get("has_placeholders"):
            logger.warning("⚠️ Output contains placeholder values - tool may not have been called")
        else:
            logger.info("✅ Output appears to contain real data")
        
        return 0
    else:
        logger.error("❌ Test failed at Step 3: Agent execution")
        logger.error(f"Error: {execution_result.get('error')}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

