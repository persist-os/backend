# Convex Save Patterns - ZERO TOLERANCE ENFORCEMENT
**Status**: MANDATORY - NEVER SKIP THESE RULES  
**Failure Rate Before**: 90% of bugs related to Convex saves  
**Target**: 0% Convex save failures  

---

## 🚨 CRITICAL: WHY THIS MATTERS

**95% OF OUR BUGS ARE CONVEX SAVE FAILURES.** This document exists because we've wasted WEEKS debugging the same patterns:

1. Using `.get()` on `StandardConvexResponse` objects (it's `.success`, `.data`)
2. Sending auto-generated fields in creation requests (`createdAt`, `updatedAt`, `status`)
3. Pydantic/TypeScript schema misalignment
4. Overly restrictive validators blocking valid AI content

**IF YOU VIOLATE THESE RULES, YOU WILL BREAK THE ENTIRE SYSTEM.**

---

## 📋 MANDATORY PRE-SAVE CHECKLIST

**BEFORE writing ANY Convex save code, verify ALL of these:**

- [ ] **Response handling uses attributes** (`.success`, `.data`, `.error`) NOT dict access
- [ ] **ALL Convex API functions return StandardConvexResponse** (NEVER return Dict)
- [ ] **Creation model excludes auto-generated fields** (no `createdAt`, `updatedAt`, `status`, `_id`)
- [ ] **Pydantic model matches TypeScript validator EXACTLY** (field names, types, optionality)
- [ ] **No overly restrictive validators** (no arbitrary `max_length` on AI-generated fields)
- [ ] **Using correct async function** (not convenience function that returns model)
- [ ] **Proper error handling** (check `.success`, handle `.error`)

**IF YOU SKIP EVEN ONE ITEM, THE SAVE WILL FAIL.**

---

## 🎯 PATTERN 1: StandardConvexResponse Usage

### ❌ WRONG - Dict Access (CAUSES 40% OF BUGS)

```python
# NEVER DO THIS
response = await get_shards(user_id)
if not response.get("success"):  # ❌ WRONG!
    return {"error": "Failed"}
shards = response["data"]  # ❌ WRONG!
```

### ✅ CORRECT - Attribute Access

```python
# ALWAYS DO THIS
response = await get_shards(user_id)
if not response.success:  # ✅ Attribute access
    return {"error": response.error}
shards = response.data  # ✅ Attribute access
```

### Why This Matters

`StandardConvexResponse` is a **Pydantic model**, not a dict. It has attributes:
- `.success: bool`
- `.data: Optional[T]`
- `.error: Optional[str]`
- `.message: Optional[str]`

**CRITICAL**: ALL Convex API functions MUST return `StandardConvexResponse`, not Dict. Mixing return types causes the exact bugs we're trying to prevent.

**BAD PATTERN** (causes inconsistency):
```python
async def get_entity(...) -> Dict[str, Any]:  # ❌ WRONG!
    response = await call_convex_api(...)
    unwrapped = unwrap_convex_response(response)
    return {"success": unwrapped.success, "data": unwrapped.data}  # ❌ Creates Dict!
```

**GOOD PATTERN** (consistent):
```python
async def get_entity(...) -> StandardConvexResponse[List[Dict]]:  # ✅ CORRECT!
    try:
        response = await call_convex_api(...)
        return unwrap_convex_response(response, context="get_entity")  # ✅ Returns StandardConvexResponse
    except Exception as e:
        return StandardConvexResponse(success=False, error=f"get_entity failed: {str(e)}")  # ✅ Also returns StandardConvexResponse
```

**Verification Command:**
```bash
# Find all wrong usages
grep -r "response\.get(\"success\")" backend/
grep -r "response\.get(\"data\")" backend/
grep -r "response\[\"success\"\]" backend/
grep -r "response\[\"data\"\]" backend/
```

---

## 🎯 PATTERN 2: Creation Models vs Full Models

### ❌ WRONG - Using Full Model (CAUSES 30% OF BUGS)

```python
# NEVER DO THIS
cognitive_field = CognitiveField(
    user_id=user_id,
    field_id=field_id,
    # ... other fields
)

# This includes createdAt, updatedAt, status with defaults!
field_dict = cognitive_field.to_convex_dict()
response = await create_cognitive_field_api(field_dict)  # ❌ EXTRA FIELDS ERROR
```

### ✅ CORRECT - Using Creation Model

```python
# ALWAYS DO THIS
from app.models.cognitive_field_models import CognitiveFieldCreate

# CognitiveFieldCreate ONLY has fields Convex expects
create_model = CognitiveFieldCreate(
    user_id=user_id,
    field_id=field_id,
    source_shard_ids=source_shard_ids,
    source_stardust_ids=source_stardust_ids,
    core_field=core_field,
    semantic_metadata=semantic_metadata,
    transparency_layer=transparency_layer,
    # NO createdAt, NO updatedAt, NO status
)

response = await create_cognitive_field(create_model)  # ✅ WORKS
```

### Why This Matters

**Convex auto-generates these fields:**
- `_id` - Database ID
- `createdAt` - Creation timestamp
- `updatedAt` - Update timestamp  
- `status` - Initial status

**If you send them in creation request, you get:**
```
ArgumentValidationError: Object contains extra field `createdAt` that is not in the validator
```

**Pattern:**
- Full models (`CognitiveField`, `Shard`, etc.) → Used for internal logic
- Creation models (`CognitiveFieldCreate`, `ShardCreate`) → Used for Convex API calls

---

## 🎯 PATTERN 3: Pydantic/TypeScript Alignment

### ❌ WRONG - Mismatched Schemas (CAUSES 20% OF BUGS)

**Python (Pydantic):**
```python
class CognitiveFieldCreate(BaseModel):
    user_id: str = Field(alias="userId")
    field_id: str  # ❌ NO ALIAS!
    source_shard_ids: List[str] = Field(alias="sourceShardIds")
```

**TypeScript (Convex):**
```typescript
export const createCognitiveField = mutation({
  args: {
    userId: v.string(),
    fieldId: v.string(),  // ❌ Expects camelCase!
    sourceShardIds: v.array(v.string()),
  }
});
```

**Result:** Python sends `field_id`, TypeScript expects `fieldId` → **FAILURE**

### ✅ CORRECT - Aligned Schemas

**Python (Pydantic):**
```python
class CognitiveFieldCreate(BaseModel):
    user_id: str = Field(alias="userId")
    field_id: str = Field(alias="fieldId")  # ✅ ALIAS MATCHES
    source_shard_ids: List[str] = Field(alias="sourceShardIds")
    
    model_config = ConfigDict(
        populate_by_name=True,  # ✅ CRITICAL
        use_enum_values=True
    )
```

**TypeScript (Convex):**
```typescript
export const createCognitiveField = mutation({
  args: {
    userId: v.string(),
    fieldId: v.string(),  // ✅ MATCHES ALIAS
    sourceShardIds: v.array(v.string()),
  }
});
```

**Verification:**
```python
# Test serialization
create_model = CognitiveFieldCreate(
    user_id="test",
    field_id="field_123",
    source_shard_ids=["shard1"]
)
print(create_model.model_dump(by_alias=True))
# Should output: {'userId': 'test', 'fieldId': 'field_123', 'sourceShardIds': ['shard1']}
```

---

## 🎯 PATTERN 4: No Overly Restrictive Validators

### ❌ WRONG - Arbitrary Length Limits (CAUSES 10% OF BUGS)

```python
class Layer4CrossDomainOutput(BaseModel):
    description: str = Field(..., max_length=300)  # ❌ AI generates longer!
    rationale: str = Field(..., max_length=200)    # ❌ Arbitrary!
    summary: str = Field(..., max_length=500)      # ❌ No reason!
```

**Result:**
```
ValidationError: String should have at most 300 characters
```

### ✅ CORRECT - Flexible Validators

```python
class Layer4CrossDomainOutput(BaseModel):
    description: str = Field(..., description="AI-generated description")  # ✅ No limit
    rationale: str = Field(..., description="AI-generated rationale")      # ✅ No limit
    summary: str = Field(..., description="AI-generated summary")          # ✅ No limit
    
    model_config = ConfigDict(
        extra="allow",  # ✅ Allows extra fields
        validate_assignment=False  # ✅ Flexible validation
    )
```

### When to Use Validators

**ONLY use validators for:**
- **Functional requirements**: `ge=0.0, le=1.0` for probabilities
- **Data integrity**: `min_length=1` for required lists
- **Type safety**: Enums for fixed values

**NEVER use validators for:**
- Arbitrary string lengths
- "Best practice" limits
- Forcing AI to be concise

---

## 🎯 PATTERN 5: Correct Function Usage

### ❌ WRONG - Calling Convenience Functions (CAUSES 5% OF BUGS)

```python
# NEVER DO THIS
from app.convex_toolkit.api.cognitive_convex import create_cognitive_field_model

# This is a CONVENIENCE FUNCTION that creates a MODEL, not an API call
response = await create_cognitive_field_model(field_dict)  # ❌ WRONG!
# TypeError: missing required positional arguments
```

### ✅ CORRECT - Calling Async API Functions

```python
# ALWAYS DO THIS
from app.convex_toolkit.api.cognitive_convex import create_cognitive_field
from app.models.cognitive_field_models import CognitiveFieldCreate

# Create model
create_model = CognitiveFieldCreate(...)

# Call ASYNC API function
response = await create_cognitive_field(create_model)  # ✅ CORRECT!
```

### How to Identify

**Convenience functions:**
- Start with `create_*_model` or `update_*_model`
- Return Pydantic models
- Take individual parameters
- Example: `create_cognitive_field_model(user_id, field_id, ...)`

**API functions:**
- Match CRUD operations: `create_*`, `update_*`, `delete_*`, `get_*`
- Are async (`async def`)
- Take Pydantic models as arguments
- Return `StandardConvexResponse`
- Example: `async def create_cognitive_field(create_data: CognitiveFieldCreate)`

---

## 📊 COMPLETE SAVE FLOW

### Step-by-Step: Entity Creation → Convex Save

```python
# STEP 1: Generate AI content (if needed)
from app.agents.cognitive_field_layered.layer_executor import LayerExecutor

executor = LayerExecutor()
formation_result = await executor.execute_full_formation(
    user_id=user_id,
    shards=shards,
    stardust=stardust
)

if not formation_result.success:
    return {"error": f"Formation failed: {formation_result.errors_by_layer}"}

# STEP 2: Build internal models (full models with all fields)
from app.models.cognitive_field_models import (
    CognitiveField,
    CoreField,
    SemanticMetadata,
    TransparencyLayer
)

field_id = f"field_{uuid.uuid4().hex[:16]}"

core_field = CoreField(
    field_id=field_id,
    user_id=user_id,
    field_nodes=field_nodes,
    crosslinks=crosslinks
)

# ... build other layers

cognitive_field = CognitiveField(
    user_id=user_id,
    field_id=field_id,
    source_shard_ids=source_shard_ids,
    source_stardust_ids=source_stardust_ids,
    core_field=core_field,
    semantic_metadata=semantic_metadata,
    transparency_layer=transparency_layer
)

# STEP 3: Create CREATION MODEL (excludes auto-generated fields)
from app.convex_toolkit.api.cognitive_convex import create_cognitive_field
from app.models.cognitive_field_models import CognitiveFieldCreate

create_model = CognitiveFieldCreate(
    user_id=user_id,
    field_id=field_id,
    source_shard_ids=source_shard_ids,
    source_stardust_ids=source_stardust_ids,
    core_field=core_field,
    semantic_metadata=semantic_metadata,
    transparency_layer=transparency_layer,
    user_preferences=cognitive_field.user_preferences,
    mab_arms=cognitive_field.mab_arms,
    optimization_strategy=cognitive_field.optimization_strategy
)

# STEP 4: Call ASYNC API function
response = await create_cognitive_field(create_model)

# STEP 5: Handle response using ATTRIBUTES
if not response.success:
    logger.error(f"Save failed: {response.error}")
    return {"error": response.error}

created_id = response.data  # Convex returns ID directly
logger.info(f"✅ Created field {created_id}")

return {"success": True, "field_id": created_id}
```

---

## 🔍 VERIFICATION COMMANDS

### Before Committing ANY Convex Code

```bash
# 1. Check for dict access on responses (should be ZERO)
grep -r "response\.get(\"success\")" backend/ | wc -l
grep -r "response\.get(\"data\")" backend/ | wc -l
grep -r "response\[\"" backend/app/routes/ | wc -l

# 2. Check for creation model usage (should match API calls)
grep -r "Create\(" backend/app/routes/ | wc -l

# 3. Check for overly restrictive validators
grep -r "max_length=" backend/app/models/ | grep -v "# OK"

# 4. Verify Pydantic aliases match TypeScript
# Compare backend/app/models/*.py with heycontent-web/convex/types/*.ts
```

### After Implementing Convex Save

```bash
# Test the endpoint
curl -X POST http://localhost:8000/api/v1/your-endpoint \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test_user"}'

# Check logs for errors
tail -f backend.log | grep -i "error\|failed"
```

---

## 🚨 COMMON ERROR MESSAGES → FIXES

### Error: `'StandardConvexResponse' object has no attribute 'get'`

**Cause:** Using dict access on Pydantic model  
**Fix:** Change `response.get("success")` → `response.success`

### Error: `Object contains extra field 'createdAt'`

**Cause:** Sending auto-generated fields in creation request  
**Fix:** Use `CognitiveFieldCreate` instead of `CognitiveField.to_convex_dict()`

### Error: `Field required` or `Field not found`

**Cause:** Pydantic/TypeScript schema mismatch  
**Fix:** Add `alias="camelCase"` to Pydantic field, verify TypeScript expects camelCase

### Error: `String should have at most X characters`

**Cause:** Overly restrictive `max_length` validator  
**Fix:** Remove `max_length` from AI-generated fields

### Error: `missing required positional arguments`

**Cause:** Calling convenience function instead of async API function  
**Fix:** Import and call the async function (e.g., `create_cognitive_field` not `create_cognitive_field_model`)

---

## 📚 REFERENCE: Correct Imports

### Shard Operations
```python
from app.convex_toolkit.api.shard_convex import (
    get_shards,           # ✅ Get all shards for user
    create_shard,         # ✅ Create single shard
    update_shard,         # ✅ Update single shard
    batch_mutate_shards,  # ✅ Batch operations
    query_shard           # ✅ Query with filters
)
```

### Stardust Operations
```python
from app.convex_toolkit.api.stardust_convex import (
    get_stardust,                      # ✅ Get all stardust for user
    create_stardust,                   # ✅ Create single stardust
    update_stardust,                   # ✅ Update single stardust
    get_stardust_ready_for_promotion,  # ✅ Get promotable stardust
    batch_mutate_stardust              # ✅ Batch operations
)
```

### Cognitive Field Operations
```python
from app.convex_toolkit.api.cognitive_convex import (
    create_cognitive_field,  # ✅ Create field
    mutate_cognitive_field,  # ✅ Update field
    delete_cognitive_field,  # ✅ Delete field
    query_cognitive_field    # ✅ Query with filters
)

from app.models.cognitive_field_models import (
    CognitiveFieldCreate,  # ✅ For creation
    CognitiveFieldUpdate,  # ✅ For updates
    CognitiveField         # ✅ For internal logic only
)
```

---

## ✅ SUCCESS CRITERIA

**Before marking Convex save code as complete:**

1. **Zero dict access** on `StandardConvexResponse` objects
2. **Creation models used** for all create operations
3. **Pydantic/TypeScript alignment verified** (run test serialization)
4. **No overly restrictive validators** on AI-generated fields
5. **Async API functions called** (not convenience functions)
6. **Error handling implemented** (check `.success`, log `.error`)
7. **Verification commands run** (no grep matches for bad patterns)
8. **Integration test passes** (actual save to Convex works)

**IF ANY CRITERION FAILS, THE CODE IS NOT READY.**

---

## 🎯 ENFORCEMENT

**This is a ZERO TOLERANCE policy.**

If you write Convex save code that violates these patterns, you WILL break production. These rules exist because we've wasted WEEKS debugging the same issues.

**Before committing:**
1. Run verification commands
2. Test actual save to Convex
3. Verify all checklist items

**If you're unsure:**
1. Grep for similar code in the codebase
2. Check shard/stardust operations (they work correctly)
3. Follow those patterns EXACTLY

---

## 📝 RELATED DOCUMENTATION

- **Pattern Source**: `app/convex_toolkit/api/shard_convex.py` (reference implementation)
- **Response Handler**: `app/convex_toolkit/convex_response_handler.py`
- **Models**: `app/models/cognitive_field_models.py`
- **TypeScript Schema**: `heycontent-web/convex/types/cognitiveField.ts`
- **Bug Report**: `plansandschemes/debugging/aria_cognitive_field_storage_bugs_2025_10_31.md`

---

**LAST UPDATED**: 2025-10-31  
**FAILURE RATE BEFORE**: 90%  
**TARGET FAILURE RATE**: 0%  
**ENFORCEMENT**: MANDATORY - ZERO TOLERANCE

