# Crystal OS Testing Guide

**How to test Crystal OS integration on your local dev platform**

## Quick Start

1. **Enable Crystal OS:**
   ```bash
   # In your .env file
   ENABLE_CRYSTAL_OS=true
   CONVEX_HTTP_URL=https://your-convex-deployment.convex.cloud
   ```

2. **Restart backend:**
   ```bash
   # Restart your backend server to pick up the flag
   ```

3. **Check startup logs:**
   ```
   [STARTUP] ✅ Crystal OS registry configured with backend Convex backend
   ```

## Where Crystal OS is Integrated

### 1. **Chat Agent** (Primary Integration)
- **Endpoint:** `POST /api/v1/chat/send` (non-streaming)
- **Agent Type:** `"chat"`
- **Crystal OS:** ✅ Enabled (both streaming and non-streaming)
- **Streaming Endpoint:** `POST /api/v1/chat/stream` → ✅ Uses Crystal OS streaming

**Test (Non-Streaming):**
```bash
curl -X POST http://localhost:8000/api/v1/chat/send \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hello, write a friendly greeting",
    "conversation_id": "test_conv_123",
    "project_id": "test_proj_123"
  }'
```

**Test (Streaming - Crystal OS Enabled):**
```bash
curl -X POST http://localhost:8000/api/v1/chat/stream \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hello, write a friendly greeting",
    "conversation_id": "test_conv_123",
    "project_id": "test_proj_123"
  }'
```

**Expected Logs (Non-Streaming):**
```
[AgentFactory] ✅ Crystal OS execution completed for user <user_id>, agent_type chat
```

**Expected Logs (Streaming):**
```
[AgentFactory] ✅ Crystal OS streaming started for user <user_id>, agent_type chat
```

### 2. **Orchestrator Agent** (Internal)
- **Called by:** Chat agent (when widgets need to be created)
- **Agent Type:** `"orchestrator"`
- **Crystal OS:** ✅ Enabled (when triggered by chat)
- **Direct Endpoint:** None (internal only)

**Test:** Trigger via chat agent by asking for widget creation:
```bash
curl -X POST http://localhost:8000/api/v1/chat/send \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Create a widget to analyze my emails",
    "conversation_id": "test_conv_123",
    "project_id": "test_proj_123"
  }'
```

### 3. **Learning Endpoint** (Feedback)
- **Endpoint:** `POST /api/v1/feedback/learn_from_correction`
- **Purpose:** Record user corrections for learning
- **Crystal OS:** ✅ Enabled (stores corrections in registry)

**Test:**
```bash
curl -X POST http://localhost:8000/api/v1/feedback/learn_from_correction \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "result_id": "result_id_from_previous_execution",
    "correction": {
      "tone": "more_empathetic",
      "accuracy": "high",
      "feedback": "The response was good but could be warmer"
    },
    "agent_type": "chat",
    "input_data": "Write a friendly greeting"
  }'
```

**Expected Logs:**
```
[CrystalOS] Correction recorded for learning
```

## Testing Workflow

### Full Learning Cycle Test

1. **Initial Execution:**
   ```bash
   # Send first message
   POST /api/v1/chat/send
   {
     "message": "Write a professional email greeting"
   }
   ```
   - ✅ Crystal OS executes
   - ✅ System state created in Convex
   - ✅ Response returned

2. **Record Correction:**
   ```bash
   # Provide feedback
   POST /api/v1/feedback/learn_from_correction
   {
     "result_id": "<from_step_1>",
     "correction": {
       "tone": "more_casual",
       "style": "conversational"
     },
     "agent_type": "chat"
   }
   ```
   - ✅ Correction stored in Crystal OS registry
   - ✅ System state updated

3. **Verify Learning:**
   ```bash
   # Send similar message
   POST /api/v1/chat/send
   {
     "message": "Write another email greeting"
   }
   ```
   - ✅ Crystal OS loads previous system state
   - ✅ Learned patterns applied
   - ✅ Response should reflect corrections

## What to Check in Logs

### Startup Logs
```
[STARTUP] ✅ Crystal OS registry configured with backend Convex backend
```

### Execution Logs
```
[AgentFactory] ✅ Crystal OS execution completed for user <user_id>, agent_type <agent_type>
```

### Learning Logs
```
[CrystalOS] Correction recorded for learning
[CrystalOS] Learning from correction: <details>
```

### Error Logs (if Crystal OS fails)
```
[AgentFactory] ⚠️ Crystal OS enabled but package not available, falling back to normal execution
[AgentFactory] ❌ Crystal OS execution failed: <error>, falling back to normal execution
```

## Important Notes

1. **Streaming Support:** Crystal OS works for BOTH streaming and non-streaming requests
   - `POST /api/v1/chat/send` → ✅ Uses Crystal OS (non-streaming via `Crystal.run_once()`)
   - `POST /api/v1/chat/stream` → ✅ Uses Crystal OS (streaming via `Crystal.stream()`)
   - Both modes support learning, memory, and evolution

2. **Feature Flag:** Must be enabled in `.env`:
   ```bash
   ENABLE_CRYSTAL_OS=true
   ```

3. **Registry Configuration:** Automatically configured on startup if:
   - `ENABLE_CRYSTAL_OS=true`
   - `CONVEX_HTTP_URL` is set
   - `crystal-os` package is installed

4. **Graceful Degradation:** If Crystal OS fails, system falls back to normal execution (no errors)

## Running Tests

```bash
# Run all Crystal OS integration tests
ENABLE_CRYSTAL_OS=true pytest backend/tests/test_crystal_integration.py -v

# Run specific test
ENABLE_CRYSTAL_OS=true pytest backend/tests/test_crystal_integration.py::test_run_agent_with_crystal_os_enabled -v
```

## Troubleshooting

### Crystal OS Not Working

1. **Check feature flag:**
   ```bash
   echo $ENABLE_CRYSTAL_OS  # Should be "true"
   ```

2. **Check registry initialization:**
   - Look for: `[STARTUP] ✅ Crystal OS registry configured`
   - If missing: Check `CONVEX_HTTP_URL` is set

3. **Check package installation:**
   ```bash
   pip list | grep crystal-os
   ```

4. **Check logs for errors:**
   - Look for: `[AgentFactory] ❌ Crystal OS execution failed`
   - Check if fallback to normal execution is working

### Learning Not Persisting

1. **Check Convex connection:**
   - Verify `CONVEX_HTTP_URL` is correct
   - Check Convex dashboard for `crystal_systems` table

2. **Check registry:**
   - Registry must be configured before learning
   - Look for: `[STARTUP] ✅ Crystal OS registry configured`

3. **Check result_id:**
   - `result_id` must match actual execution result
   - In tests, this may be mocked (learning may fail gracefully)

