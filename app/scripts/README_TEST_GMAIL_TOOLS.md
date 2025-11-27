# Gmail Tool Execution Test Script

## Purpose

This test script (`test_gmail_tool_execution_isolated.py`) isolates and tests the complete GmailTools execution flow to debug why tools aren't being called during widget execution.

## What It Tests

The script replicates the exact flow used in production:

1. **Tool Initialization** (`widget_executor.py` → `initialize_tool()`)
   - Fetches Gmail credentials for user
   - Initializes GmailTools instance
   - Verifies tool has expected methods

2. **Agent Creation** (`artifact_generator.py` → `run_agent()`)
   - Creates agent with tool attached
   - Builds prompt with explicit tool usage instructions
   - Configures context profile

3. **Agent Execution** (`run_agent()` → `agent.arun()`)
   - Executes agent with tool
   - Verifies tool calls are made
   - Checks output for placeholder vs real data

## Usage

```bash
# Basic usage (required: user_id)
python -m app.scripts.test_gmail_tool_execution_isolated --user-id <user_id>

# With project context
python -m app.scripts.test_gmail_tool_execution_isolated \
  --user-id <user_id> \
  --project-id <project_id>

# With widget context
python -m app.scripts.test_gmail_tool_execution_isolated \
  --user-id <user_id> \
  --project-id <project_id> \
  --widget-id <widget_id>
```

## Example

```bash
python -m app.scripts.test_gmail_tool_execution_isolated \
  --user-id ThXgr8k881NtKgBhOakuNaOaVn02 \
  --project-id tn79dt391gwy0kfra9bmg4zxws7w6vc7
```

## What to Look For

### Success Indicators

✅ **Tool Initialization:**
- `✅ Tool initialized successfully`
- `✅ Has method: get_latest_emails`
- No errors during credential fetching

✅ **Agent Execution:**
- `✅ Tool calls detected in execution`
- `✅ Output appears to contain real data`
- No placeholder values ("Unknown", "N/A", etc.)

### Failure Indicators

❌ **Tool Initialization:**
- `❌ Tool initialization failed`
- `❌ Missing method: get_latest_emails`
- Credential errors

❌ **Agent Execution:**
- `⚠️ No tool calls detected`
- `⚠️ Output contains placeholder values`
- Agent generates JSON without calling tools

## Debugging Guide

### If Tool Initialization Fails

1. **Check credentials:**
   ```bash
   # Verify user has Gmail tokens in Convex
   # Check logs for: "Failed to get valid tokens"
   ```

2. **Check environment variables:**
   ```bash
   # Required: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
   echo $GOOGLE_CLIENT_ID
   echo $GOOGLE_CLIENT_SECRET
   ```

3. **Check tool registry:**
   ```python
   from app.services.tool_registry import get_tool_registry
   registry = get_tool_registry()
   metadata = registry.get_tool_metadata("GmailTools")
   print(metadata)
   ```

### If Tool Calls Not Detected

1. **Check agent configuration:**
   - Verify `tools=[tool_instance]` is passed to `run_agent()`
   - Check logs for: `"🔧 Using async execution (agent has 1 tools)"`

2. **Check prompt instructions:**
   - Verify prompt includes: `"🔧 AVAILABLE TOOLS (CRITICAL - USE THESE)"`
   - Check logs for: `"Prompt includes tool instructions: True"`

3. **Check tool instance:**
   - Verify `hasattr(tool_instance, 'get_latest_emails')` returns `True`
   - Check tool methods are callable

### If Output Has Placeholders

1. **Tool was not called:**
   - Check logs for tool call execution
   - Verify agent has `tool_choice="auto"` (default when tools provided)

2. **Tool call failed:**
   - Check for errors in tool execution
   - Verify credentials are valid and not expired

3. **Agent ignored tools:**
   - Check prompt instructions are clear
   - Verify tool usage instructions are prominent in prompt

## Comparison with Production Flow

This test script replicates:

- **Production:** `widget_executor.py:155-215` → `artifact_generator.py:generate_single_artifact()` → `run_agent()`
- **Test:** `test_tool_initialization()` → `test_agent_creation_with_tool()` → `test_agent_execution()`

The key difference is **isolation** - this script tests each step independently to identify where the flow breaks.

## Next Steps

If the test script works but production doesn't:

1. **Compare logs:** Production logs vs test script logs
2. **Check prompt differences:** Production prompts vs test prompts
3. **Verify tool passing:** Ensure tools are passed through entire production flow
4. **Check agent configuration:** Verify `tool_choice` is set correctly in production

## Related Files

- `backend/app/services/tool_initialization_service.py` - Tool initialization
- `backend/app/agents/widget_agents/artifact_generator.py` - Production artifact generation
- `backend/app/agents/agent_factory.py` - Agent creation and execution
- `backend/app/gmail_toolkit/credentials.py` - Gmail credential handling

