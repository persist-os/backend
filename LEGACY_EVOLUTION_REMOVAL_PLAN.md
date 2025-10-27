# 🧬 STEP 5: LEGACY REMOVAL PLAN

## Files to Remove/Update

### 1. **REMOVE ENTIRELY** - Manual Evolution System
```bash
# These files contain manual rule-based evolution that we're replacing
rm -rf app/agents/persona_crystallization/crystal_intelligence/crystal_evolution.py
rm -rf app/agents/persona_crystallization/entities/lifecycle.py
```

### 2. **UPDATE IMPORTS** - Remove Evolution Dependencies
Files that import the removed evolution system need to be updated:

#### `app/agents/persona_crystallization/crystal_intelligence/analyzer.py`
- Remove imports from `crystal_evolution.py`
- Remove imports from `lifecycle.py`
- Update any evolution-related function calls

#### `app/agents/persona_crystallization/crystal_intelligence/__init__.py`
- Remove evolution-related exports
- Clean up imports

#### `app/convex_toolkit/api/crystal_convex.py`
- Remove evolution-related mutations
- Update crystal formation pipeline

### 3. **UPDATE FORMATION PIPELINE** - Remove Evolution Calls
Files that call the evolution system:

#### `app/agents/persona_crystallization/crystal_formation/crystal_formation_tracker.py`
- Remove calls to `evolve_existing_crystal()`
- Remove evolution decision logic
- Update formation pipeline to use natural selection

#### `app/agents/persona_crystallization/crystal_formation/crystal_formation_orchestrator.py`
- Remove evolution integration
- Update formation flow

### 4. **UPDATE MODELS** - Remove Evolution Fields
#### `app/models/crystal_models.py`
- Remove `evolution_history` field
- Remove `last_evolution` field
- Remove evolution-related methods

### 5. **UPDATE BACKGROUND JOBS** - Remove Evolution MAB
#### `app/background_jobs/executors/evolution_mab_reward.py`
- Remove or update to use natural selection

## Implementation Steps

### Step 1: Remove Core Evolution Files
```bash
# Remove manual evolution system
rm app/agents/persona_crystallization/crystal_intelligence/crystal_evolution.py
rm app/agents/persona_crystallization/entities/lifecycle.py
```

### Step 2: Update Imports and Dependencies
- Search for all imports of removed files
- Update or remove evolution-related function calls
- Clean up unused imports

### Step 3: Update Formation Pipeline
- Remove evolution calls from formation process
- Update to use natural selection system
- Ensure formation still works without evolution

### Step 4: Update Models
- Remove evolution fields from Crystal model
- Update any dependent code
- Ensure backward compatibility

### Step 5: Update Background Jobs
- Remove evolution MAB jobs
- Update to use natural selection triggers
- Ensure job system still works

## Verification Steps

1. **No Import Errors**: All imports should resolve
2. **Formation Works**: Crystal formation should work without evolution
3. **No Evolution Calls**: No calls to removed evolution functions
4. **Natural Selection Ready**: System ready for natural selection integration
5. **Tests Pass**: All existing tests should still pass

## Risk Mitigation

- **Backup**: Keep copies of removed files in case rollback needed
- **Gradual**: Remove files one by one and test after each
- **Fallback**: Ensure formation works without evolution
- **Documentation**: Document what was removed and why

## Success Criteria

- ✅ All manual evolution code removed
- ✅ No import errors
- ✅ Formation pipeline works without evolution
- ✅ Natural selection system ready for integration
- ✅ No breaking changes to existing functionality
