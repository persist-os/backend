# Crystal Intelligence System - E2E Tests

## Overview

Comprehensive end-to-end integration tests for the Crystal Intelligence System. Tests the complete flow without mocking:

```
User Activity → Observatory → Triggers → Job Queue → Analyzer → Results Storage
```

## Prerequisites

**All services must be running locally:**

1. **Convex Dev Server**
   ```bash
   cd heycontent-web
   npx convex dev
   ```
   
   **Note:** Check the Convex dev output for the actual HTTP URL:
   ```
   Convex backend available at https://...convex.cloud
   HTTP actions available at http://127.0.0.1:XXXX  <-- Use this port
   ```

2. **Backend FastAPI Server** (port 8000)
   ```bash
   cd backend-new
   source venv/bin/activate  # or your venv activation
   uvicorn app.main:app --reload
   ```

3. **Environment Variables** (adjust port if needed)
   ```bash
   # Find your Convex HTTP port from the dev output above
   export CONVEX_HTTP_URL="http://127.0.0.1:XXXX"
   export BACKEND_URL="http://localhost:8000"
   ```

## Running Tests

### Full E2E Test Suite

```bash
cd backend-new
pytest tests/test_crystal_intelligence_e2e.py -v -s
```

**What it tests:**
1. ✅ User creation with config initialization
2. ✅ Crystal creation (5 test crystals)
3. ✅ Activity simulation (crystal retrievals + chat messages)
4. ✅ Counter increments
5. ✅ Job queueing when threshold met
6. ✅ Job processing (manual trigger)
7. ✅ Analyzer execution
8. ✅ Intelligence data storage
9. ✅ Backwards compatibility (0 crystals)

### Individual Endpoint Tests

```bash
# Test trigger endpoint only
pytest tests/test_crystal_intelligence_e2e.py::test_trigger_endpoint -v

# Test config endpoint only
pytest tests/test_crystal_intelligence_e2e.py::test_config_endpoint -v
```

### Quick Manual Test

```bash
cd backend-new
python tests/test_crystal_intelligence_e2e.py
```

## Test Flow

```
1. SETUP
   └─ Create test user
   └─ Create 5 test crystals
   └─ Verify config initialized

2. SIMULATE ACTIVITY
   └─ 3 crystal retrievals (observation)
   └─ 25 chat messages (meet threshold)

3. VERIFY TRIGGERING
   └─ Check job queued
   └─ Verify job status = "pending"

4. PROCESS JOB
   └─ Mark job as "running"
   └─ Call analyzer endpoint
   └─ Update job as "completed"

5. VERIFY RESULTS
   └─ Check intelligence data stored
   └─ Verify relationships found
   └─ Verify health scores computed

6. TEST EDGE CASES
   └─ User with 0 crystals (backwards compatibility)
```

## Expected Output

```
================================================================================
🧪 CRYSTAL INTELLIGENCE SYSTEM - END-TO-END TEST
================================================================================

📝 [SETUP] Creating test user: test_crystal_intelligence_user
✅ [SETUP] User created with Convex ID: k17abc...

🔮 [SETUP] Creating 5 test crystals
✅ [SETUP] Created 5 crystals

📋 [TEST 1] Verifying intelligence config initialized
✅ [TEST 1] Config verified:
    Triggers: {'chat_messages': 25, 'smart_notes': 10, ...}
    Preferences: {'analysis_depth': 'standard', ...}

🔍 [TEST 2] Simulating 3 crystal retrievals
✅ [TEST 2] Triggered 3 crystal retrievals

💬 [TEST 3] Simulating 25 chat messages
✅ [TEST 3] Triggered 25 chat messages

📝 [TEST 5] Verifying job queued
✅ [TEST 5] Job queued:
    Job ID: k18xyz...
    Job Type: standard_analysis
    Priority: normal

⚙️  [TEST 6] Manually triggering job processing
    Calling analyzer for job k18xyz...
✅ [TEST 6] Job processed:
    Crystals analyzed: 5
    Relationships found: 8
    Health scores updated: 5

💾 [TEST 7] Verifying intelligence data stored
✅ [TEST 7] Intelligence data verified:
    Pending jobs for user: 0
    (Job should be completed, not pending)

🔄 [TEST 8] Testing backwards compatibility (0 crystals)
✅ [TEST 8] Backwards compatibility verified
    User with 0 crystals: Analysis succeeded gracefully

================================================================================
✅ ALL TESTS PASSED - Crystal Intelligence System Working!
================================================================================
```

## Troubleshooting

### Test Fails: "Failed to create user"

**Problem:** Convex dev server not running or wrong URL

**Solution:**
```bash
# Check Convex is running
curl http://127.0.0.1:3210/api/users

# Update URL if different port
export CONVEX_HTTP_URL="http://127.0.0.1:YOUR_PORT"
```

### Test Fails: "Analyzer failed"

**Problem:** Backend not running or wrong URL

**Solution:**
```bash
# Check backend is running
curl http://localhost:8000/docs

# Update URL if different port
export BACKEND_URL="http://localhost:YOUR_PORT"
```

### Test Fails: "Job not found"

**Problem:** Threshold not met or async delay needed

**Solution:**
- Increase sleep time after activity simulation
- Check default thresholds in config (25 messages, 10 notes)
- Verify triggers are firing (check Convex logs)

### Test Passes but No Intelligence Data

**Problem:** Analyzer runs but doesn't store results

**Solution:**
- Check backend logs for analyzer errors
- Verify crystals exist for test user
- Check Convex mutations are working

## Cleanup

Test creates data in your local Convex database:
- Test user: `test_crystal_intelligence_user`
- Test crystals: 5 crystals
- Intelligence config, jobs, counters

**To clean up:**

1. Via Convex Dashboard:
   - Go to http://127.0.0.1:3210
   - Delete test user and related data

2. Via Script (TODO):
   ```bash
   python tests/cleanup_test_data.py
   ```

## Adding New Tests

To test additional scenarios:

```python
@pytest.mark.asyncio
async def test_your_scenario():
    orchestrator = CrystalIntelligenceE2ETest()
    
    try:
        await orchestrator.setup_test_user()
        # Your test logic here
    finally:
        await orchestrator.cleanup()
```

## CI/CD Integration

To run in CI/CD:

```yaml
# .github/workflows/test.yml
- name: Start Convex Dev
  run: npx convex dev --once
  
- name: Start Backend
  run: uvicorn app.main:app &
  
- name: Run Tests
  run: pytest tests/test_crystal_intelligence_e2e.py -v
```

## Manual Testing Checklist

If you prefer clicking through UI:

- [ ] Create user → Check config initialized
- [ ] Send 25 messages → Check job queued
- [ ] Wait 5 minutes → Check job processed
- [ ] Open settings → View intelligence data
- [ ] Check relationships displayed
- [ ] Verify health scores shown

## Test Coverage

- ✅ Config initialization on user creation
- ✅ Activity observation (crystal retrievals)
- ✅ Trigger detection (threshold met)
- ✅ Job queueing
- ✅ Job processing
- ✅ Analyzer execution
- ✅ Vector search for relationships
- ✅ Health score computation
- ✅ Results storage
- ✅ Backwards compatibility
- ⬜ Cron scheduling (tested separately)
- ⬜ UI display (manual test)
- ⬜ Error scenarios (analyzer fails)
- ⬜ High load (multiple concurrent jobs)
