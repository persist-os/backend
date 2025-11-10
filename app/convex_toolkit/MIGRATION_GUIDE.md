# Convex Toolkit Migration Guide

## Problem Solved

The old approach had **inconsistent response handling** scattered throughout the codebase:
- Some functions returned raw responses
- Others returned ConvexResponse objects  
- Callers had to manually check `.success`, `.get("success")`, `.data`, etc.
- Different error handling patterns everywhere

## New Centralized Solution

The new `ConvexClient` provides:
- **Consistent ConvexResponse objects** for every operation
- **Automatic response unwrapping** and error handling
- **Single source of truth** for all Convex operations
- **Type safety** and proper validation

## Migration Examples

### Before (Inconsistent)
```python
# Different patterns everywhere
from app.convex_toolkit.api.formation_convex import query_formation_data, start_formation
from app.convex_toolkit.api.crystal_convex import get_user_crystals

# Manual response checking
response = await query_formation_data(user_id, "status")
if response.success:  # Sometimes this works
    data = response.data
else:
    error = response.error

# Different pattern for other calls
crystals_response = await get_user_crystals(user_id)
if crystals_response.get("success"):  # Sometimes this pattern
    crystals = crystals_response.get("data", [])
else:
    error = crystals_response.get("error")
```

### After (Consistent)
```python
# Single import for everything
from app.convex_toolkit.client import convex_client

# Always the same pattern
response = await convex_client.get_formation_status(user_id)
if response.success:
    data = response.data  # Always properly typed
else:
    error = response.error  # Always available

# Same pattern for all operations
crystals_response = await convex_client.get_user_crystals(user_id)
if crystals_response.success:
    crystals = crystals_response.data or []
else:
    error = crystals_response.error
```

## Migration Steps

### 1. Update Imports
```python
# OLD
from app.convex_toolkit.api.formation_convex import (
    query_formation_data, start_formation, complete_formation
)

# NEW
from app.convex_toolkit.client import convex_client
```

### 2. Update Function Calls
```python
# OLD
response = await query_formation_data(user_id, "status")
response = await start_formation(user_id, data)

# NEW
response = await convex_client.get_formation_status(user_id)
response = await convex_client.start_formation(user_id, data)
```

### 3. Update Response Handling
```python
# OLD (inconsistent patterns)
if response.get("success"):
    data = response.get("data", {})
else:
    error = response.get("error")

# NEW (always consistent)
if response.success:
    data = response.data or {}
else:
    error = response.error
```

## Available Methods

### Formation Operations
- `convex_client.get_formation_status(user_id, include_history=False, limit=5)`
- `convex_client.get_formation_history(user_id, limit=10)`
- `convex_client.get_formation_stats(user_id, time_range_hours=24)`
- `convex_client.check_formation_eligibility(user_id, min_shards=20, min_days_since_last_run=3)`
- `convex_client.start_formation(user_id, data)`
- `convex_client.complete_formation(user_id, run_id, data)`
- `convex_client.fail_formation(user_id, run_id, data)`
- `convex_client.cancel_formation(user_id, reason="Manual cancellation")`
- `convex_client.cleanup_old_formations(user_id, older_than_days=30, max_to_delete=100)`

### Vector Search Operations
- `convex_client.vector_search_crystals(user_id, query, limit=None, min_similarity=None)`
- `convex_client.get_relevant_crystals_for_context(user_id, context_query, limit=20)`

### Crystal Operations
- `convex_client.get_user_crystals(user_id, **kwargs)`
- `convex_client.create_crystal(user_id, data)`
- `convex_client.update_crystal(user_id, crystal_id, data)`

### Shard Operations
- `convex_client.get_user_shards(user_id, **kwargs)`
- `convex_client.create_shard(user_id, data)`
- `convex_client.update_shard(user_id, shard_id, data)`

### Generic Operations
- `convex_client.query(endpoint, user_id, operation, **kwargs)`
- `convex_client.mutate(endpoint, operation, user_id, **kwargs)`

## Benefits

1. **Eliminates Response Handling Bugs**: No more manual `.get("success")` vs `.success` confusion
2. **Consistent Error Handling**: All operations use the same error handling pattern
3. **Type Safety**: Proper type hints and validation
4. **Maintainability**: Single place to update Convex interaction logic
5. **Reduced Code Duplication**: No more scattered response unwrapping code

## Backward Compatibility

The old `*_convex.py` files are still available during migration, but should be considered deprecated. All new code should use `convex_client`.

## Testing

All operations return `ConvexResponse` objects with:
- `success: bool` - Always available
- `data: Any` - Always available (None if failed)
- `error: Optional[str]` - Always available (None if successful)
- `message: Optional[str]` - Human-readable message

This makes testing much more predictable and consistent.
