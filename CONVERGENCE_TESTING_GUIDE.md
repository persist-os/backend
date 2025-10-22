# Convergence Vector Search + RL Integration Testing Guide

## Overview

This guide provides comprehensive testing instructions for the Convergence vector search and RL integration. The system enables:

1. **Vector Search**: Contextual config retrieval using embeddings
2. **RL Integration**: Activity-based reward tracking and optimization
3. **MAB Enhancement**: Existing MAB systems now feed into RL learning

## Backend Testing

### 1. Run Unit Tests

```bash
cd /Users/ariahan/Documents/persistos/backend
python -m pytest tests/test_convergence_vector_rl.py -v
```

**Expected Output:**
```
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_generate_context_tag_mab_params PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_generate_context_tag_tool_workflow PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_context_tag_deterministic PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_save_config_with_embedding PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_search_configs_by_context PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_load_contextual_config PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_record_config_usage_with_reward PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_calculate_reward_from_posthog PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_execute_context_enrichment_feedback PASSED
test_convergence_vector_rl.py::TestConvergenceVectorRL::test_integration_flow PASSED
```

### 2. Integration Test Script

```bash
cd /Users/ariahan/Documents/persistos/backend
python test_convergence_integration.py
```

**Expected Output:**
```
🧪 Convergence Integration Test
===============================

✅ Step 1: Create test config with embedding
   Config ID: conv_abc123
   Context Tag: ctx_def456_high_confidence
   Embedding: [0.12, 0.45, ...] (768 dimensions)

✅ Step 2: Search configs by context
   Query: "high confidence threshold optimization"
   Found 1 configs with scores: [0.85]

✅ Step 3: Load contextual config
   System: context_enrichment
   Context: "user needs precise results"
   Loaded config: {"threshold": 0.4, "limit": 10}

✅ Step 4: Record config usage with reward
   Config ID: conv_abc123
   Reward: 0.75
   Episodes: 1, Reward Sum: 0.75

✅ Step 5: Test MAB integration
   User: test_user_123
   Agent: chat
   Selected arm: convergence_optimized_1
   Decision ID: decision_xyz789

✅ Step 6: Test feedback loop
   Decision ID: decision_xyz789
   Engagement Score: 0.8
   Final Reward: 0.8
   Updated MAB arm performance

🎉 All tests passed! Integration working correctly.
```

## Frontend Testing

### 1. Test Vector Search in Chat

**Steps:**
1. Open HeyContext web app
2. Start a new conversation
3. Send message: "I need help with a complex project"
4. Wait for assistant response
5. Check browser console for logs

**Expected Logs:**
```javascript
[CONVERGENCE] Loading contextual config for context_enrichment
[CONVERGENCE] Found 3 contextual configs for context_enrichment
[CONVERGENCE] Using config: {"threshold": 0.35, "limit": 10, "content_types": ["crystal", "note"]}
[ContextMAB] Selected arm: convergence_optimized_1 | user: mZm2NGdLtLSeeFqdWgxKfUuruVi2 | agent: chat
[ContextMAB] Decision record created | decision_id: h57pchx7rq73g8ym4gzy3n17757stmhm
```

**Expected Database Changes:**
- `convergence_configs` table: New config with `embedding` and `contextTag`
- `context_enrichment_decisions` table: New decision record with `convergence_config_id`

### 2. Test RL Feedback Loop

**Steps:**
1. Continue conversation from Step 1
2. Send follow-up message: "That was helpful, thanks!"
3. Wait 5 minutes (background job delay)
4. Check logs for feedback processing

**Expected Logs:**
```javascript
[ContextMAB:Reward] Engagement score: 0.85 | user: mZm2NGdLtLSeeFqdWgxKfUuruVi2
[ContextMAB:Reward] Final reward: 0.85 | engagement: 0.85 | grading: N/A
[ContextMAB:Reward] Updated arm performance for user mZm2NGdLtLSeeFqdWgxKfUuruVi2
[ContextMAB:Reward] Recorded Convergence RL reward for config conv_abc123
```

**Expected Database Changes:**
- `context_enrichment_arms` table: Updated `alpha`/`beta` values
- `convergence_configs` table: Updated `rl_episodes`, `rl_reward_sum`, `rl_last_update`

### 3. Test Vector Search Retrieval

**Steps:**
1. Send message: "I need help with a different topic"
2. Check if different config is loaded based on context

**Expected Behavior:**
- Different context query should retrieve different configs
- Vector similarity should match context to appropriate config
- MAB should select from Convergence-optimized arms (not hardcoded)

## Database Verification

### 1. Check Convergence Configs

```sql
-- Check active configs with embeddings
SELECT 
    configId,
    system_name,
    score,
    rank,
    status,
    contextTag,
    embedding IS NOT NULL as has_embedding,
    rl_episodes,
    rl_reward_sum,
    rl_last_update
FROM convergence_configs 
WHERE system_name = 'context_enrichment' 
AND status = 'active'
ORDER BY rank;
```

**Expected Results:**
- At least 3 active configs
- All have `has_embedding = true`
- All have `contextTag` set
- Some have RL tracking data

### 2. Check MAB Decisions

```sql
-- Check recent MAB decisions
SELECT 
    _id,
    userId,
    agentType,
    armPulled,
    strategyUsed,
    createdAt
FROM context_enrichment_decisions 
WHERE createdAt > (NOW() - INTERVAL 1 HOUR)
ORDER BY createdAt DESC
LIMIT 10;
```

**Expected Results:**
- `armPulled` should be `convergence_optimized_1`, `convergence_optimized_2`, etc.
- `strategyUsed` should contain Convergence-optimized parameters
- No hardcoded arm IDs like `high_conf_only`

### 3. Check MAB Arms

```sql
-- Check user MAB arms
SELECT 
    userId,
    agentType,
    armId,
    armName,
    alpha,
    beta,
    strategy_params
FROM context_enrichment_arms 
WHERE userId = 'mZm2NGdLtLSeeFqdWgxKfUuruVi2'
ORDER BY agentType, armId;
```

**Expected Results:**
- `armId` should be `convergence_optimized_1`, `convergence_optimized_2`, etc.
- `armName` should be "Convergence Optimized #1", etc.
- `strategy_params` should contain optimized parameters
- `alpha`/`beta` values should be updated from feedback

## Troubleshooting

### Problem: MAB still using hardcoded arms

**Symptoms:**
- `armPulled` is `high_conf_only`, `medium_conf_broad`, etc.
- No `convergence_config_id` in decisions

**Solution:**
```bash
# Promote candidate configs to active
cd /Users/ariahan/Documents/persistos/backend
python promote_convergence_configs.py
```

### Problem: No embeddings generated

**Symptoms:**
- `embedding` field is NULL
- Vector search returns no results

**Solution:**
```bash
# Check embedding service
curl -X POST http://localhost:8000/api/embedding/generate \
  -H "Content-Type: application/json" \
  -d '{"text": "test", "content_type": "convergence_config"}'
```

### Problem: RL rewards not recorded

**Symptoms:**
- `rl_episodes` remains 0
- No `rl_last_update` timestamps

**Solution:**
```bash
# Check background job execution
tail -f /var/log/backend.log | grep "ContextMAB:Reward"
```

## Success Criteria

✅ **Vector Search Working:**
- Configs have embeddings
- Context queries retrieve relevant configs
- Different contexts load different configs

✅ **RL Integration Working:**
- MAB uses Convergence configs as arms
- Feedback loop records rewards
- Config performance improves over time

✅ **No Hardcoded Fallbacks:**
- All arms are Convergence-optimized
- No hardcoded strategy parameters
- System triggers optimization when needed

✅ **Activity-Based Learning:**
- RL updates triggered by user activity
- Not time-based or scheduled
- Real-time feedback processing

## Performance Expectations

- **Vector Search**: < 100ms response time
- **Embedding Generation**: < 500ms per config
- **RL Updates**: < 50ms per reward
- **MAB Selection**: < 10ms per decision

## Monitoring

**Key Metrics to Watch:**
- Vector search hit rate (should be > 80%)
- RL reward accumulation rate
- MAB arm performance improvement
- Config usage distribution

**Alerts to Set:**
- No active Convergence configs
- Embedding generation failures
- RL reward recording failures
- MAB fallback to hardcoded arms