# CONVEX SAVE ABSOLUTE LAW - ZERO EXCEPTIONS
**ENFORCEMENT LEVEL**: MANDATORY - PRODUCTION-BREAKING IF VIOLATED  
**FAILURE PENALTY**: ALL CHANGES REVERTED, START OVER  
**COMPLIANCE**: 100% REQUIRED - NOT 99%, NOT 99.9%, **100%**

---

## 🚨 READ THIS OR BREAK PRODUCTION

This document exists because **WE HAVE WASTED WEEKS** debugging the same 5 patterns over and over:

1. **Using `.get()` on StandardConvexResponse** → `AttributeError: object has no attribute 'get'`
2. **Returning Dict instead of StandardConvexResponse** → Inconsistent response handling
3. **Sending auto-generated fields** → `ArgumentValidationError: extra field 'createdAt'`
4. **Pydantic/TypeScript misalignment** → `Field required` or validation errors
5. **Overly restrictive validators** → `String should have at most X characters`

**IF YOU VIOLATE THESE RULES, YOU WILL:**
- Break production
- Waste hours of debugging time
- Cause the EXACT SAME bugs we've fixed 10+ times

---

## ⚡ THE ABSOLUTE LAWS (NEVER VIOLATE)

### LAW #1: ALL CONVEX API FUNCTIONS RETURN ConvexResponse

**NEVER:**
```python
async def get_entity(...) -> Dict[str, Any]:  # ❌ FORBIDDEN
    response = await call_convex_api(...)
    unwrapped = unwrap_convex_response(response)
    return {"success": unwrapped.success, "data": unwrapped.data}  # ❌ CREATES DICT!
```

**ALWAYS:**
```python
async def get_entity(...) -> ConvexResponse[List[Dict]]:  # ✅ MANDATORY
    try:
        response = await call_convex_api(...)
        return unwrap_convex_response(response, context="get_entity")  # ✅ RETURNS ConvexResponse
    except Exception as e:
        logger.error(f"get_entity failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"get_entity failed: {str(e)}")  # ✅ ALSO ConvexResponse
```

**WHY THIS MATTERS:**
- If even ONE function returns Dict, every caller must check `hasattr(response, 'success')` vs `response.get('success')`
- This causes 50% of our bugs
- Consistency is MANDATORY

**CORRECT IMPORT:**
```python
from app.convex_toolkit.models.base import ConvexResponse
```

**VERIFICATION:**
```bash
# MUST return 0
grep -r "-> Dict\[str, Any\]:" app/convex_toolkit/api/ | grep "async def get_\|async def create_\|async def update_" | wc -l
```

---

### LAW #2: ALWAYS Use .success, .data, .error - NEVER .get()

**ConvexResponse is an OBJECT with ATTRIBUTES, not a dict.**

**NEVER:**
```python
if response.get("success"):  # ❌ FORBIDDEN - ConvexResponse has no .get() method
    data = response["data"]  # ❌ FORBIDDEN - ConvexResponse is not subscriptable
    error = response.get("error")  # ❌ FORBIDDEN
```

**ALWAYS:**
```python
if response.success:  # ✅ MANDATORY - Use attribute
    data = response.data  # ✅ MANDATORY - Use attribute
    error = response.error  # ✅ MANDATORY - Use attribute
```

**NO EXCEPTIONS. NOT EVEN "JUST THIS ONCE".**

**VERIFICATION:**
```bash
# MUST return 0
grep -r "response\.get(" backend/app/routes/ | wc -l
grep -r "response\[\"" backend/app/routes/ | wc -l
```

---

### LAW #2.5: ALWAYS Unwrap ConvexResponse Before Storage

**NEVER store ConvexResponse objects in data structures meant for business logic.**

**NEVER:**
```python
response = await get_assignment_fingerprint(...)
result["assignment_fingerprint"] = response  # ❌ FORBIDDEN - stores ConvexResponse
# Later: fingerprint.get("domain") → AttributeError: 'StandardConvexResponse' object has no attribute 'get'
```

**ALWAYS:**
```python
response = await get_assignment_fingerprint(...)
if hasattr(response, 'success') and response.success:
    result["assignment_fingerprint"] = response.data  # ✅ MANDATORY - unwrap first
```

**WHY THIS MATTERS:**
- Service layers must provide clean data structures to consumers
- Formatters/consumers should not need to know about ConvexResponse internals
- Storing ConvexResponse objects breaks implicit contracts and causes `AttributeError`
- Parallel operations MUST use consistent unwrapping patterns

**PATTERN FOR PARALLEL OPERATIONS:**
When processing multiple `ConvexResponse` objects from `asyncio.gather()`, ALL must be unwrapped identically:
```python
# ✅ CORRECT: All parallel fetches unwrap consistently
fingerprint_response, widgets_result, artifacts_result = await asyncio.gather(...)

# Process fingerprint
if fingerprint_response and hasattr(fingerprint_response, 'success') and fingerprint_response.success:
    result["assignment_fingerprint"] = fingerprint_response.data  # ✅ Unwrap

# Process widgets (same pattern)
if widgets_result and hasattr(widgets_result, 'success') and widgets_result.success:
    result["existing_widgets"] = widgets_result.data or []  # ✅ Unwrap
```

**VERIFICATION:**
```bash
# Find all places storing ConvexResponse in dicts (should be 0)
grep -rn "result\[.*\] = .*response" backend/app/agents/ backend/app/services/ | grep -v "\.data\|response\.data" | wc -l

# Check for consistent unwrapping in parallel operations
grep -A 5 "asyncio.gather" backend/app/agents/shared/context_enrichment_service.py | grep "result\["
```

---

###LAW #3: NEVER Send Auto-Generated Fields in Creation Requests

**Convex AUTO-GENERATES these fields:**
- `_id`
- `createdAt`
- `updatedAt`
- `status` (for most entities)

**NEVER:**
```python
field = CognitiveField(user_id=user_id, field_id=field_id, ...)  # Has defaults!
field_dict = field.to_convex_dict()  # ❌ Includes createdAt, updatedAt, status!
response = await create_cognitive_field_api(field_dict)  # ❌ FAILS!
```

**ALWAYS:**
```python
create_model = CognitiveFieldCreate(  # ✅ Creation model excludes auto-generated fields
    user_id=user_id,
    field_id=field_id,
    source_shard_ids=source_shard_ids,
    # NO createdAt, NO updatedAt, NO status, NO _id
)
response = await create_cognitive_field(create_model)  # ✅ WORKS
```

**PATTERN:**
- Full models (`CognitiveField`, `Shard`, `Stardust`) → Internal logic ONLY
- Create models (`CognitiveFieldCreate`, `ShardCreate`, `StardustCreate`) → Convex API calls

**VERIFICATION:**
```python
# Test before sending
print(create_model.model_dump(by_alias=True))
# Should NOT contain: createdAt, updatedAt, status, _id
```

---

### LAW #4: Pydantic Aliases MUST Match TypeScript EXACTLY

**PROCESS (MANDATORY):**

1. **Write TypeScript validator FIRST**
2. **Match Pydantic aliases to TypeScript EXACTLY**
3. **Test serialization BEFORE calling API**

**TypeScript (Convex):**
```typescript
export const createCognitiveField = mutation({
  args: {
    userId: v.string(),           // ← camelCase
    fieldId: v.string(),           // ← camelCase
    sourceShardIds: v.array(v.string()),  // ← camelCase
  }
});
```

**Pydantic (MUST MATCH):**
```python
class CognitiveFieldCreate(BaseModel):
    user_id: str = Field(alias="userId")  # ✅ MATCHES
    field_id: str = Field(alias="fieldId")  # ✅ MATCHES
    source_shard_ids: List[str] = Field(alias="sourceShardIds")  # ✅ MATCHES
    
    model_config = ConfigDict(
        populate_by_name=True,  # ✅ CRITICAL - allows both field_id and fieldId
        use_enum_values=True
    )
```

**TEST SERIALIZATION (MANDATORY):**
```python
model = CognitiveFieldCreate(user_id="test", field_id="field_123", source_shard_ids=["shard1"])
serialized = model.model_dump(by_alias=True)
print(serialized)
# MUST output: {'userId': 'test', 'fieldId': 'field_123', 'sourceShardIds': ['shard1']}
# IF it outputs 'field_id' instead of 'fieldId' → FIX IMMEDIATELY
```

---

### LAW #5: NO Arbitrary Validators on AI-Generated Fields

**NEVER:**
```python
description: str = Field(..., max_length=300)  # ❌ FORBIDDEN - AI generates longer!
summary: str = Field(..., max_length=500)  # ❌ FORBIDDEN - Arbitrary limit!
rationale: str = Field(..., max_length=200)  # ❌ FORBIDDEN - No justification!
```

**ALWAYS:**
```python
description: str = Field(..., description="AI-generated description")  # ✅ MANDATORY - No limit
summary: str = Field(..., description="AI-generated summary")  # ✅ MANDATORY - No limit
rationale: str = Field(..., description="AI-generated rationale")  # ✅ MANDATORY - No limit

model_config = ConfigDict(
    extra="allow",  # ✅ Flexible
    validate_assignment=False  # ✅ Don't block valid data
)
```

**ONLY use validators for:**
- **Functional requirements**: `ge=0.0, le=1.0` for probabilities
- **Data integrity**: `min_length=1` for required non-empty lists
- **Type safety**: Enums for fixed value sets

**NEVER use validators for:**
- Arbitrary string lengths
- "Best practice" limits
- Forcing AI to be concise
- Any limit you can't justify with a functional requirement

---

## 🔥 PRE-COMMIT CHECKLIST (100% MANDATORY)

**Before committing ANY code that touches Convex:**

```bash
# 1. ZERO dict access (MUST be 0)
grep -r "response\.get(" backend/app/routes/ backend/app/agents/ backend/app/background_jobs/ | wc -l

# 2. ALL API functions return StandardConvexResponse (MUST be 0)
grep -r "-> Dict\[str, Any\]:" app/convex_toolkit/api/ | grep "async def" | wc -l

# 3. ZERO ConvexResponse objects stored in result dicts (MUST be 0)
# Per LAW #2.5: Must unwrap before storage
grep -rn "result\[.*\] = .*response" backend/app/agents/ backend/app/services/ | grep -v "\.data\|response\.data" | wc -l

# 4. Test actual save to Convex
curl -X POST http://localhost:8000/api/v1/your-endpoint \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test_user"}'

# 5. Check logs for ANY error
tail -f backend.log | grep -i "error\|failed\|attributeerror"
```

**IF ANY CHECK FAILS → DO NOT COMMIT**

---

## 🎯 THE COMPLETE CORRECT PATTERN (FOLLOW EXACTLY)

### Step 1: Define TypeScript Validator

```typescript
// heycontent-web/convex/cognitiveMutations.ts
export const createCognitiveField = mutation({
  args: {
    userId: v.string(),
    fieldId: v.string(),
    sourceShardIds: v.array(v.string()),
    sourceStardustIds: v.array(v.string()),
    coreField: v.any(),
    semanticMetadata: v.any(),
    transparencyLayer: v.any(),
    // NO createdAt, NO updatedAt, NO status
  },
  returns: v.id("cognitive_fields"),
  handler: async (ctx, args) => {
    const createTime = Date.now();
    return await ctx.db.insert("cognitive_fields", {
      ...args,
      status: "active",  // ← Convex sets this
      createdAt: createTime,  // ← Convex sets this
      updatedAt: createTime,  // ← Convex sets this
    });
  },
});
```

### Step 2: Define Pydantic Creation Model (Match EXACTLY)

```python
# backend/app/models/cognitive_field_models.py
class CognitiveFieldCreate(BaseModel):
    user_id: str = Field(alias="userId")
    field_id: str = Field(alias="fieldId")
    source_shard_ids: List[str] = Field(alias="sourceShardIds")
    source_stardust_ids: List[str] = Field(alias="sourceStardustIds")
    core_field: Any = Field(alias="coreField")
    semantic_metadata: Any = Field(alias="semanticMetadata")
    transparency_layer: Any = Field(alias="transparencyLayer")
    # NO createdAt, NO updatedAt, NO status, NO _id
    
    model_config = ConfigDict(
        populate_by_name=True,  # ✅ CRITICAL
        use_enum_values=True,
        extra="allow"
    )
```

### Step 3: Define Convex Toolkit Function

```python
# backend/app/convex_toolkit/api/cognitive_convex.py
from typing import List, Dict, Any
from app.convex_toolkit.api.base import call_convex_api
from app.convex_toolkit.convex_response_handler import unwrap_convex_response
from app.convex_toolkit.models.base import ConvexResponse
from app.models.cognitive_field_models import CognitiveFieldCreate

async def create_cognitive_field(
    create_data: CognitiveFieldCreate
) -> ConvexResponse[str]:  # ✅ Returns ConvexResponse
    """Create cognitive field - returns field ID."""
    try:
        args = create_data.model_dump(by_alias=True, exclude_none=True)
        response = await call_convex_api(
            path="api/cognative/create",
            method="POST",
            args=args
        )
        return unwrap_convex_response(response, context="create_cognitive_field")
    except Exception as e:
        logger.error(f"create_cognitive_field failed: {e}", exc_info=True)
        return ConvexResponse(success=False, error=f"Failed: {str(e)}")
```

### Step 4: Use in Route/Executor

```python
# backend/app/routes/intelligence_processing.py
from app.convex_toolkit.api.cognitive_convex import create_cognitive_field
from app.models.cognitive_field_models import CognitiveFieldCreate

# Build creation model
create_model = CognitiveFieldCreate(
    user_id=user_id,
    field_id=field_id,
    source_shard_ids=source_shard_ids,
    source_stardust_ids=source_stardust_ids,
    core_field=core_field,
    semantic_metadata=semantic_metadata,
    transparency_layer=transparency_layer
)

# Call API function
response = await create_cognitive_field(create_model)

# Handle response (USE ATTRIBUTES)
if not response.success:  # ✅ Attribute access
    logger.error(f"Save failed: {response.error}")
    return {"error": response.error}

field_id = response.data  # ✅ Attribute access
logger.info(f"✅ Created field {field_id}")
```

---

## 💀 COMMON MISTAKES THAT WILL BREAK PRODUCTION

### Mistake #1: Mixing Return Types
```python
# app/convex_toolkit/api/shard_convex.py
async def get_shards(...) -> StandardConvexResponse[List[Dict]]:  # ✅ Good
    return unwrap_convex_response(...)

# app/convex_toolkit/api/stardust_convex.py  
async def get_stardust(...) -> Dict[str, Any]:  # ❌ BAD! Inconsistent!
    return {"success": True, "data": [...]}

# Result: Every caller needs hasattr() checks → BUGS
```

**FIX: Make ALL functions return ConvexResponse**

### Mistake #2: Using .get() "Just to Be Safe"
```python
# ❌ WRONG THINKING: "I'll use .get() to be safe"
if response.get("success"):  # ❌ BREAKS - ConvexResponse is not a dict!
    data = response.get("data")
```

**FIX: Use attributes. ConvexResponse IS an object, not a dict.**

### Mistake #3: Forgetting populate_by_name
```python
class CognitiveFieldCreate(BaseModel):
    field_id: str = Field(alias="fieldId")
    # ❌ MISSING: model_config = ConfigDict(populate_by_name=True)

# Result: Can't create model with field_id=..., must use fieldId=...
```

**FIX: ALWAYS add `populate_by_name=True` to model_config**

### Mistake #4: Using Full Model for Creation
```python
field = CognitiveField(...)  # ❌ Has createdAt, updatedAt, status with defaults!
dict_data = field.model_dump(by_alias=True)  # ❌ Includes auto-generated fields!
await create_cognitive_field(dict_data)  # ❌ FAILS!
```

**FIX: Use CognitiveFieldCreate, not CognitiveField**

### Mistake #5: Not Testing Serialization
```python
model = CognitiveFieldCreate(field_id="test")  # Looks good...
# ❌ NEVER TESTED: model.model_dump(by_alias=True)
await create_cognitive_field(model)  # ❌ Sends 'field_id' instead of 'fieldId'!
```

**FIX: ALWAYS test serialization before first API call**

---

## 🎓 REFERENCE IMPLEMENTATIONS (FOLLOW THESE)

### ✅ PERFECT: shard_convex.py
```python
async def get_shards(user_id: str, limit: int = 1000) -> ConvexResponse[List[Dict[str, Any]]]:
    try:
        raw_response = await call_convex_api(...)
        return unwrap_convex_response(raw_response, context="get_shards")
    except Exception as e:
        return ConvexResponse(success=False, error=f"get_shards failed: {str(e)}")
```

**WHY IT'S PERFECT:**
- Returns `ConvexResponse`
- Uses try/except
- Returns ConvexResponse on exception
- Consistent with ALL other functions

### ✅ PERFECT: Usage Pattern
```python
response = await get_shards(user_id)
if not response.success:  # ✅ Attribute
    return {"error": response.error}  # ✅ Attribute
shards = response.data  # ✅ Attribute
```

---

## 🚀 WHEN IN DOUBT

1. **Copy shard_convex.py patterns EXACTLY**
2. **Test serialization BEFORE calling API**
3. **Use attributes (.success, .data, .error) ALWAYS**
4. **Run verification commands BEFORE committing**
5. **Ask if unsure - don't guess**

---

## ⚠️ FINAL WARNING

**This is not optional. This is not a suggestion. This is THE LAW.**

If you violate these patterns:
- ❌ Your code will break production
- ❌ You will waste hours debugging
- ❌ You will cause the EXACT SAME bugs we've fixed 10+ times
- ❌ All changes will be reverted

**Follow the law. Save yourself the pain.**

---

---

## 🆕 LAW #6: CONVEX QUERY BUILDER PATTERNS (Added 2025-11-06)

### Query Method Mutually Exclusive

**NEVER:**
```typescript
if (limit) {
  query = query.take(limit);
}
const results = await query.collect();  // ❌ ERROR: Can't call .collect() after .take()
```

**ALWAYS:**
```typescript
// Use .take() OR .collect(), not both
const results = limit 
  ? await query.take(limit)   // ✅ Returns Promise directly
  : await query.collect();     // ✅ Returns Promise directly
```

**WHY THIS MATTERS:**
- `.take(n)` returns a Promise you await directly
- `.collect()` returns a Promise you await directly
- They are **mutually exclusive** - use one OR the other

### Query Variable Immutability

**NEVER:**
```typescript
let query = ctx.db.query("table");
if (conversationId) {
  query = query.withIndex("by_conversation", ...);  // ❌ Type error!
}
```

**ALWAYS:**
```typescript
// Separate query paths for different indexes
if (conversationId) {
  return await ctx.db.query("table")
    .withIndex("by_conversation", (q) => q.eq("conversationId", conversationId))
    .order("desc")
    .take(limit);
} else {
  return await ctx.db.query("table")
    .withIndex("by_created")
    .order("desc")
    .take(limit);
}
```

**WHY THIS MATTERS:**
- Each `.withIndex()` call returns a different TypeScript type
- Query variables are **immutable** - can't reassign
- Use separate query paths for each index scenario

---

## 🆕 LAW #7: CONVEX VALIDATOR OPTIONAL FIELDS (Added 2025-11-06)

### Null vs Undefined Handling

**NEVER:**
```typescript
// Backend sends None → JSON null
await c.env.runMutation(internal.mutations.myMutation, {
  requiredField: value,
  optionalField: optionalField  // ❌ null fails v.optional() validation!
});
```

**ALWAYS:**
```typescript
// Build args conditionally - only include optional fields if they have values
const args: any = { requiredField: value };
if (optionalField) args.optionalField = optionalField;  // ✅ Omit if falsy
await c.env.runMutation(internal.mutations.myMutation, args);
```

**WHY THIS MATTERS:**
- `v.optional(v.string())` accepts `undefined` OR `string`, NOT `null`
- Python `None` → JSON `null` → Convex rejects it
- Only include optional fields if they're truthy

**VERIFICATION:**
```bash
# Check HTTP endpoints build args conditionally
grep -r "runMutation\|runQuery" convex/http.ts | grep -A 5 "optional"
```

---

## 🆕 LAW #8: VALIDATOR CENTRALIZATION (Added 2025-11-07)

### Hardcoded Args Violation

**NEVER:**
```typescript
// ❌ FORBIDDEN: Hardcoded args definitions
export const getProjectWidgets = query({
  args: {
    projectId: v.id("projects"),
    userId: v.optional(v.string()),
    includeArchived: v.optional(v.boolean()),
  },
  returns: v.array(v.any()),
  handler: async (ctx, args) => {
    // ...
  },
});
```

**ALWAYS:**
```typescript
// ✅ MANDATORY: Use validators from types files
import { getProjectWidgetsArgsValidator } from "./types/widgets";

export const getProjectWidgets = query({
  args: getProjectWidgetsArgsValidator,  // ✅ Imported validator
  returns: v.array(v.any()),
  handler: async (ctx, args) => {
    // ...
  },
});
```

**WHY THIS MATTERS:**
- Single source of truth for parameter validation
- Prevents parameter drift across mutations/queries
- Easier to maintain and update
- Consistent validation logic
- Violates DRY principle if hardcoded

**VALIDATOR NAMING CONVENTION:**
- Pattern: `[functionName]ArgsValidator`
- Examples:
  - `getProjectWidgets` → `getProjectWidgetsArgsValidator`
  - `batchCreateWidgets` → `batchCreateWidgetsArgsValidator`
  - `updateWidget` → `updateWidgetArgsValidator`

**VERIFICATION:**
```bash
# MUST return 0 (no hardcoded args)
grep -r "args: {" convex/ | grep -v "ArgsValidator" | wc -l

# Check all validators exist in types files
grep -r "export const.*ArgsValidator" convex/types/
```

---

**LAST UPDATED**: 2025-11-07  
**ENFORCEMENT**: ZERO TOLERANCE  
**COMPLIANCE REQUIRED**: 100%  
**VIOLATIONS TOLERATED**: 0

