# Comprehensive Test Plan: Crystal/Shard System

## 🎯 System Understanding Summary

### **Core Components**

1. **Distributed Lock Manager** - Redis-backed locking with local fallback
2. **Formation Orchestrator** - Manages crystal formation lifecycle
3. **Shard Status Manager** (Convex) - Atomic shard status transitions
4. **Crystal Formation Pipeline** - ML clustering + LLM synthesis
5. **Crystal Management System** - Evolution vs creation logic

### **Critical Data Flow**

```
User Activity → Crystal Dam → Shard Creation → Formation Trigger
                                                      ↓
                                             [DISTRIBUTED LOCK]
                                                      ↓
                            Shard Reservation (unprocessed → reserved)
                                                      ↓
                                        ML Clustering + LLM Synthesis
                                                      ↓
                                    Crystal Creation/Evolution
                                                      ↓
                            Shard Consumption (reserved → used_for_crystal)
                                                      ↓
                                           [LOCK RELEASED]
```

### **Shard Lifecycle States**

- `unprocessed` - Newly created, available for formation
- `reserved` - Temporarily locked during formation
- `used_for_crystal` - Permanently consumed by a crystal
- `archived` - Removed from active use

### **Race Conditions Fixed**

1. **Concurrent formations** - Distributed lock prevents simultaneous runs
2. **Query-then-reserve** - Lock held throughout entire formation
3. **Shard leaks** - Finally block releases reserved shards on failure

---

## 📋 Test Categories

### **1. UNIT TESTS** (~20 tests)

Test individual functions in isolation with mocking

### **2. INTEGRATION TESTS** (~15 tests)

Test component interactions without mocking

### **3. CHAOS/RACE CONDITION TESTS** (~10 tests)

Test concurrent scenarios, failures, edge cases

### **4. END-TO-END TESTS** (~5 tests)

Full pipeline tests with real services

---

## 🧪 DETAILED TEST SPECIFICATIONS

## 1. UNIT TESTS

### **A. Distributed Lock Manager** (`test_distributed_lock_unit.py`)

#### Test: `test_lock_acquire_release`

- **Setup:** Fresh lock manager instance
- **Action:** Acquire lock, verify acquired, release lock
- **Assert:** Lock acquired successfully, released successfully
- **Complexity:** Simple

#### Test: `test_lock_timeout_enforcement`

- **Setup:** Lock with 2-second timeout
- **Action:** Acquire lock, sleep 3 seconds, check expiration
- **Assert:** Lock marked as expired after timeout
- **Complexity:** Simple

#### Test: `test_lock_contention_retry`

- **Setup:** Two lock attempts on same resource
- **Action:** First acquires, second retries with exponential backoff
- **Assert:** Second attempt fails after max retries
- **Complexity:** Medium

#### Test: `test_redis_fallback_to_local`

- **Setup:** Mock Redis failure
- **Action:** Attempt lock acquisition
- **Assert:** Falls back to local locking successfully
- **Complexity:** Medium

#### Test: `test_deadlock_detection`

- **Setup:** Two owners with circular lock dependencies
- **Action:** Trigger deadlock check
- **Assert:** Deadlock detected and resolved
- **Complexity:** Complex

---

### **B. Shard Status Manager** (`test_shard_status_unit.py`)

#### Test: `test_reserve_shards_from_unprocessed`

- **Setup:** Mock shards with status="unprocessed"
- **Action:** Call reserve_shards
- **Assert:** Status changed to "reserved", formationRunId set
- **Complexity:** Simple

#### Test: `test_reserve_prevents_already_reserved`

- **Setup:** Shard already reserved by formation_A
- **Action:** Formation_B attempts to reserve
- **Assert:** Reservation fails, error returned
- **Complexity:** Medium

#### Test: `test_consume_shards_from_reserved`

- **Setup:** Shards reserved by formation_123
- **Action:** Call consume_shards with crystal_id
- **Assert:** Status → "used_for_crystal", reservation cleared
- **Complexity:** Medium

#### Test: `test_release_only_owned_shards`

- **Setup:** Shard reserved by formation_A
- **Action:** Formation_B attempts release
- **Assert:** Release fails, shard remains reserved by formation_A
- **Complexity:** Medium

#### Test: `test_release_already_consumed_shards`

- **Setup:** Shard consumed during formation
- **Action:** Formation tries to release
- **Assert:** No error, returns alreadyConsumedCount
- **Complexity:** Simple

---

### **C. Formation Orchestrator** (`test_formation_orchestrator_unit.py`)

#### Test: `test_formation_requires_lock`

- **Setup:** Mock lock manager that fails
- **Action:** Attempt formation
- **Assert:** Formation fails immediately with lock error
- **Complexity:** Simple

#### Test: `test_shard_release_on_pipeline_error`

- **Setup:** Mock pipeline that raises exception
- **Action:** Run formation
- **Assert:** Finally block releases shards, error logged
- **Complexity:** Medium

#### Test: `test_formation_run_tracking`

- **Setup:** Valid user with shards
- **Action:** Start formation
- **Assert:** Formation run created in Convex, run_id returned
- **Complexity:** Simple

#### Test: `test_concurrent_formation_blocked`

- **Setup:** Formation already running (status="running")
- **Action:** Second formation attempts to start
- **Assert:** Lock acquisition blocks, timeout or wait
- **Complexity:** Complex

---

### **D. Crystal Formation Pipeline** (`test_crystal_formation_unit.py`)

#### Test: `test_clustering_with_minimum_shards`

- **Setup:** 5 shards (minimum threshold)
- **Action:** Run clustering
- **Assert:** Clusters formed successfully
- **Complexity:** Simple

#### Test: `test_clustering_with_insufficient_shards`

- **Setup:** 3 shards (below minimum)
- **Action:** Run clustering
- **Assert:** Returns error, no clusters
- **Complexity:** Simple

#### Test: `test_llm_synthesis_creates_crystals`

- **Setup:** Mock LLM responses for 3 clusters
- **Action:** Run form_crystals_from_clusters
- **Assert:** 3 crystals created with proper fields
- **Complexity:** Medium

#### Test: `test_shard_consumption_after_crystal_creation`

- **Setup:** Crystals with shardIds
- **Action:** Run mark_all_shards_consumed
- **Assert:** All shards marked as used_for_crystal
- **Complexity:** Medium

---

## 2. INTEGRATION TESTS

### **A. Shard Lifecycle Integration** (`test_shard_lifecycle_integration.py`)

#### Test: `test_full_shard_lifecycle`

- **Setup:** Create test user, create shards
- **Action:** Reserve → Consume → Verify status
- **Assert:** Shard progresses through all states correctly
- **Complexity:** Medium
- **No mocking:** Uses real Convex mutations

#### Test: `test_shard_release_and_reuse`

- **Setup:** Reserve shards for formation_A
- **Action:** Release shards, reserve for formation_B
- **Assert:** Shards available for reuse after release
- **Complexity:** Medium

#### Test: `test_partial_reservation_handling`

- **Setup:** 10 shards, 5 already reserved
- **Action:** Attempt to reserve all 10
- **Assert:** Only 5 reserved, partial success reported
- **Complexity:** Complex

---

### **B. Formation Orchestrator Integration** (`test_formation_orchestrator_integration.py`)

#### Test: `test_formation_with_lock_acquisition`

- **Setup:** Real lock manager, test user with shards
- **Action:** Run complete formation
- **Assert:** Lock acquired → formation completes → lock released
- **Complexity:** Complex
- **No mocking:** Uses real distributed lock manager

#### Test: `test_formation_cleanup_on_failure`

- **Setup:** Formation that will fail at clustering stage
- **Action:** Run formation, inject error
- **Assert:** Shards released, formation marked failed
- **Complexity:** Complex

#### Test: `test_formation_shard_consumption`

- **Setup:** 20 unprocessed shards
- **Action:** Run formation end-to-end
- **Assert:** All used shards marked as consumed, reserved shards released
- **Complexity:** Complex

---

### **C. Lock Manager Integration** (`test_lock_manager_integration.py`)

#### Test: `test_redis_lock_with_real_redis`

- **Setup:** Real Redis instance (skip if unavailable)
- **Action:** Acquire lock, verify in Redis, release
- **Assert:** Lock visible in Redis, properly expired
- **Complexity:** Medium
- **Requires:** Redis running

#### Test: `test_lock_expiration_and_cleanup`

- **Setup:** Lock with 1-second timeout
- **Action:** Acquire, wait 2 seconds, attempt second acquisition
- **Assert:** Second acquisition succeeds (expired lock cleaned up)
- **Complexity:** Medium

---

## 3. CHAOS / RACE CONDITION TESTS

### **A. Concurrent Formation Tests** (`test_concurrent_formations.py`)

#### Test: `test_two_simultaneous_formations`

- **Setup:** 50 shards for user
- **Action:** Start 2 formations simultaneously (asyncio.gather)
- **Assert:** Only ONE succeeds, second blocks/fails
- **Verify:** No duplicate crystals, all shards consumed once
- **Complexity:** Complex
- **Duration:** ~30 seconds

#### Test: `test_rapid_sequential_formations`

- **Setup:** 100 shards, trigger threshold repeatedly
- **Action:** Trigger formation 5 times in rapid succession
- **Assert:** Each formation waits for previous to complete
- **Verify:** No shard used twice, formation order respected
- **Complexity:** Very Complex
- **Duration:** ~60 seconds

#### Test: `test_formation_during_lock_timeout`

- **Setup:** Formation_A with 120s lock, Formation_B attempts at 60s
- **Action:** Start Formation_A, wait 60s, start Formation_B
- **Assert:** Formation_B waits until Formation_A completes or times out
- **Complexity:** Complex
- **Duration:** ~120 seconds

---

### **B. Shard Race Condition Tests** (`test_shard_race_conditions.py`)

#### Test: `test_concurrent_shard_reservation`

- **Setup:** 10 shards, 2 formations
- **Action:** Both formations attempt to reserve same shards simultaneously
- **Assert:** Only one succeeds, other gets empty/partial reservation
- **Complexity:** Complex

#### Test: `test_consume_during_release`

- **Setup:** Shards reserved, formation completing
- **Action:** Attempt release while consumption in progress
- **Assert:** Proper state transition, no corruption
- **Complexity:** Very Complex

#### Test: `test_query_then_reserve_race`

- **Setup:** Formation queries shards, delay before reserve
- **Action:** Second formation reserves between query and reserve
- **Assert:** First formation gets partial/no reservation
- **Complexity:** Complex

---

### **C. Failure Recovery Tests** (`test_failure_recovery.py`)

#### Test: `test_formation_crash_during_clustering`

- **Setup:** Formation in clustering phase
- **Action:** Simulate process crash (exception)
- **Assert:** Shards released in finally block, formation marked failed
- **Complexity:** Complex

#### Test: `test_formation_crash_during_llm_synthesis`

- **Setup:** Formation in LLM synthesis phase
- **Action:** Simulate LLM API failure
- **Assert:** Partial crystals not saved, shards released
- **Complexity:** Complex

#### Test: `test_formation_crash_during_consumption`

- **Setup:** Crystals created, marking shards as consumed
- **Action:** Simulate failure during shard consumption
- **Assert:** Formation completes, crystals saved, partial consumption logged
- **Complexity:** Very Complex

#### Test: `test_lock_released_on_exception`

- **Setup:** Formation with acquired lock
- **Action:** Raise exception in pipeline
- **Assert:** Lock released automatically by context manager
- **Complexity:** Medium

---

### **D. Edge Case Tests** (`test_edge_cases.py`)

#### Test: `test_formation_with_zero_shards`

- **Setup:** User with 0 unprocessed shards
- **Action:** Attempt formation
- **Assert:** Returns early with appropriate message, no error
- **Complexity:** Simple

#### Test: `test_formation_with_all_shards_reserved`

- **Setup:** All shards reserved by ongoing formation
- **Action:** Attempt second formation
- **Assert:** Fails gracefully, waits or reports no shards available
- **Complexity:** Medium

#### Test: `test_shard_status_corruption_recovery`

- **Setup:** Shard with invalid status (manual corruption)
- **Action:** Attempt to use shard
- **Assert:** System detects, logs error, skips shard
- **Complexity:** Medium

---

## 4. END-TO-END TESTS

### **A. Full Pipeline E2E** (`test_crystal_system_e2e.py`)

#### Test: `test_complete_crystal_generation_flow`

- **Setup:** User account, chat content
- **Action:**
  1. Add content to crystal dam
  2. Trigger shard creation
  3. Trigger crystal formation
  4. Verify crystals created
- **Assert:** End-to-end flow completes, crystals retrievable
- **Complexity:** Very Complex
- **Duration:** ~90 seconds
- **Requires:** All services running (Convex, Backend, Redis)

#### Test: `test_migration_scenario`

- **Setup:** User with 500 existing shards
- **Action:** Rapid formation triggers (simulates migration)
- **Assert:** No duplicate crystals, all shards processed exactly once
- **Complexity:** Very Complex
- **Duration:** ~300 seconds

---

## 📊 Test Metrics & Coverage Goals

### **Coverage Targets**

- **Unit Tests:** 90%+ coverage of core functions
- **Integration Tests:** 80%+ coverage of component interactions
- **Chaos Tests:** 70%+ coverage of race conditions
- **E2E Tests:** 60%+ coverage of critical paths

### **Test Execution Time**

- **Unit Tests:** ~2 minutes total
- **Integration Tests:** ~5 minutes total
- **Chaos Tests:** ~10 minutes total
- **E2E Tests:** ~15 minutes total
- **TOTAL:** ~32 minutes for full suite

### **Test Infrastructure Requirements**

- **Required:** Python 3.9+, pytest, pytest-asyncio
- **Optional:** Redis (for Redis-specific tests, skip if unavailable)
- **Optional:** Convex dev server (for Convex integration tests)
- **Optional:** Backend server (for E2E tests)

---

## 🛠️ Test Utilities to Create

### **1. Fixtures** (`conftest.py`)

- `test_user_id` - Generate unique test user
- `mock_lock_manager` - Mock distributed lock manager
- `mock_shards` - Generate test shard data
- `mock_crystals` - Generate test crystal data
- `cleanup_test_data` - Cleanup after tests

### **2. Helpers** (`test_helpers/`)

- `shard_factory.py` - Create test shards with various states
- `formation_simulator.py` - Simulate formation scenarios
- `race_condition_helpers.py` - Tools for concurrent testing
- `assertion_helpers.py` - Custom assertions for complex state

### **3. Mocks** (`test_mocks/`)

- `mock_convex_api.py` - Mock Convex HTTP responses
- `mock_llm_responses.py` - Mock LLM agent responses
- `mock_redis.py` - Mock Redis client

---

## 🎯 Priority Order

### **Phase 1: Critical Path** (Week 1)

1. `test_shard_status_unit.py` - Core shard logic
2. `test_distributed_lock_unit.py` - Core locking logic
3. `test_concurrent_formations.py` - Validates race condition fix
4. `test_formation_orchestrator_integration.py` - Validates lock integration

### **Phase 2: Core Functionality** (Week 2)

5. `test_shard_lifecycle_integration.py` - Full shard lifecycle
6. `test_crystal_formation_unit.py` - Crystal creation logic
7. `test_failure_recovery.py` - Failure scenarios

### **Phase 3: Edge Cases & E2E** (Week 3)

8. `test_shard_race_conditions.py` - Detailed race scenarios
9. `test_edge_cases.py` - Edge case handling
10. `test_crystal_system_e2e.py` - Full system validation

---

## ✅ Success Criteria

1. **All unit tests pass** - Core functions work in isolation
2. **All integration tests pass** - Components work together
3. **Chaos tests demonstrate resilience** - System handles concurrent load
4. **E2E tests validate user scenarios** - Complete flows work
5. **No race conditions detected** - Concurrent formations don't corrupt data
6. **Graceful failure handling** - Errors don't leave system in bad state
7. **Performance acceptable** - Tests complete within time limits

---

## 📝 Notes

- **Mock vs Real:** Prefer real components in integration/E2E tests
- **Isolation:** Each test should be independent, cleanup after itself
- **Timing:** Use explicit waits, not sleep() where possible
- **Logging:** Comprehensive logging in tests for debugging
- **Assertions:** Test both success cases AND error cases
- **Reproducibility:** Tests should be deterministic, no flaky tests
