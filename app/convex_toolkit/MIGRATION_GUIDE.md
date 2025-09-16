# Convex Toolkit Centralized Routes Migration Guide

This guide shows how to migrate from the old scattered route definitions to the new centralized route system.

## Overview

The new centralized route system provides:

- Single source of truth for all Convex HTTP routes
- Parameter validation
- Better maintainability
- Type safety and IDE support
- Consistent API patterns

## Migration Patterns

### 1. Basic Route Migration

**Before (old way):**

```python
from app.convex_toolkit.api.base import call_convex_api

# Scattered route definitions throughout files
response = await call_convex_api("api/users", method="GET")
response = await call_convex_api(f"api/users/{user_id}", method="GET")
```

**After (new way):**

```python
from app.convex_toolkit import call_route, get_route_config

# Using the helper function
response = await call_route("users.list")
response = await call_route("users.get_by_id", user_id=user_id)

# Or using the route config directly
route = get_route_config("users.get_by_id")
path = route.build_path(user_id=user_id)
args = route.build_args()
response = await call_convex_api(path, route.method.value, args)
```

### 2. Using the High-Level API

**Before:**

```python
from app.convex_toolkit.api.users import get_user_by_id, create_user
from app.convex_toolkit.api.chat_convex import create_conversation

user = await get_user_by_id(user_id)
new_user = await create_user(name="John", email="john@example.com")
conversation = await create_conversation(user_id, "Test", [])
```

**After:**

```python
from app.convex_toolkit import convex_api

user = await convex_api.users.get_by_id(user_id)
new_user = await convex_api.users.create("John", "john@example.com")
conversation = await convex_api.chat.create_conversation(user_id, "Test", [])
```

### 3. Complex Route with Parameters

**Before:**

```python
# In persona_crystallization_convex.py
function_name = "api/persona-crystallization/store-traces"
payload = {
    "user_id": user_id,
    "conversation_id": conversation_id,
    "traces": convex_traces
}
result = await call_convex_api(function_name, method="POST", args=payload)
```

**After:**

```python
from app.convex_toolkit import call_route

result = await call_route("persona_crystallization.store_traces",
                         user_id=user_id,
                         conversation_id=conversation_id,
                         traces=convex_traces)

# Or using the high-level API
result = await convex_api.persona_crystallization.store_traces(
    user_id, conversation_id, convex_traces
)
```

### 4. Routes with Path Parameters

**Before:**

```python
# In smart_note_convex.py
path = f"api/notes/{note_id}"
args = {"userId": user_id}
response = await call_convex_api(path, method="GET", args=args)
```

**After:**

```python
from app.convex_toolkit import call_route

response = await call_route("smart_notes.get_note", 
                           note_id=note_id, 
                           userId=user_id)

# Or using the high-level API
response = await convex_api.smart_notes.get(note_id, user_id)
```

### 5. Stripe Routes

**Before:**

```python
# In stripe_convex.py
url = f"{CONVEX_HTTP_URL}/api/users/{user_id}/stripe/customer"
payload = {"stripeCustomerId": stripe_customer_id}
response = await client.post(url, json=payload)
```

**After:**

```python
from app.convex_toolkit import call_route

response = await call_route("stripe.save_customer",
                           user_id=user_id,
                           stripeCustomerId=stripe_customer_id)

# Or using the high-level API
response = await convex_api.stripe.save_customer(user_id, stripe_customer_id)
```

## Step-by-Step Migration

### Step 1: Identify Current Route Usage

Look for these patterns in your code:

- Direct `call_convex_api()` calls with hardcoded paths
- Manual URL construction
- Scattered endpoint constants
- Custom httpx client usage for Convex calls

### Step 2: Find the Equivalent Centralized Route

Check the route definitions in routes.py or use:

```python
from app.convex_toolkit import list_all_routes

# List all available routes
all_routes = list_all_routes()
for route_name, config in all_routes.items():
    print(f"{route_name}: {config.method.value} {config.path}")
```

### Step 3: Update Your Code

Choose one of these approaches:

1. **Direct route helper** (simplest):

   ```python
   response = await call_route("route.name", param1=value1, param2=value2)
   ```

2. **High-level API** (most convenient):

   ```python
   response = await convex_api.category.method(param1, param2)
   ```

3. **RouteConfig class** (most flexible):

   ```python
   route = get_route_config("category.method")
   path = route.build_path(**path_params)
   args = route.build_args(**all_params)
   response = await call_convex_api(path, route.method.value, args)
   ```

### Step 4: Update Error Handling

The new system provides better error handling through parameter validation:

```python
try:
    response = await call_route("users.create", name="John")  # Missing required 'email'
except ValueError as e:
    print(f"Parameter error: {e}")
```

## Benefits After Migration

### 1. Parameter Validation

Routes automatically validate required and optional parameters:

```python
# This will raise ValueError for missing required parameter
await call_route("users.create", name="John")  # Missing 'email'
```

### 2. IDE Support

Better autocomplete and type hints:

```python
# IDE will show available routes and parameters
await convex_api.users.create(name="John", email="john@example.com")
```

### 3. Centralized Route Management

All routes are defined in one place, making updates easier:

```python
# Change a route in one place, affects all usage
ConvexRoutes.users.create.path = "api/v2/users"  # Example
```

### 4. Consistent Error Handling

All routes use the same base error handling from `call_convex_api`.

### 5. Documentation

Routes are self-documenting with descriptions and parameter lists.

## Common Migration Issues

### Issue 1: Parameter Name Mismatches

**Problem:** Route expects `userId` but you're passing `user_id`

```python
# Wrong
await call_route("users.update", user_id="123", name="John")
```

**Solution:** Check the route definition and use correct parameter names

```python
# Correct
await call_route("users.update", user_id="123", userId="123", name="John")
```

### Issue 2: Missing Path Parameters

**Problem:** Forgetting to provide path parameters

```python
# Wrong - missing user_id path parameter
await call_route("users.get_by_id", userId="123")
```

**Solution:** Provide all path parameters

```python
# Correct
await call_route("users.get_by_id", user_id="123")
```

### Issue 3: Custom Headers or Timeouts

**Problem:** Need custom headers or timeouts

```python
# Old way with custom client
async with httpx.AsyncClient(timeout=60) as client:
    response = await client.post(url, json=payload, headers=custom_headers)
```

**Solution:** Use the route config with custom call_convex_api parameters

```python
route = ConvexRoutes.users.create
path = route.build_path(**kwargs)
args = route.build_args(**kwargs)
response = await call_convex_api(path, route.method.value, args, timeout=60)
```

## Testing the Migration

### 1. Verify Route Definitions

```python
def test_route_exists():
    route = get_route_config("users.get_by_id")
    assert route.path == "api/users/{user_id}"
    assert route.method == RouteMethod.GET
```

### 2. Test Parameter Validation

```python
def test_parameter_validation():
    route = get_route_config("users.create")
    
    # Should raise ValueError for missing required param
    with pytest.raises(ValueError):
        route.build_args(name="John")  # Missing 'email'
    
    # Should work with all required params
    args = route.build_args(name="John", email="john@example.com")
    assert args["name"] == "John"
    assert args["email"] == "john@example.com"
```

### 3. Integration Tests

```python
async def test_api_call():
    # Test the actual API call works
    response = await call_route("users.list")
    assert response.get("success") is not False
```

## Rollback Plan

If issues arise, you can temporarily rollback by:

1. Keep the old import alongside the new one
2. Use feature flags to switch between old and new implementations
3. Migrate one module at a time

```python
# Temporary rollback approach
USE_NEW_ROUTES = False

if USE_NEW_ROUTES:
    from app.convex_toolkit import call_route
    response = await call_route("users.list")
else:
    from app.convex_toolkit.api.users import list_users
    response = await list_users()
```

## Next Steps

1. Start with simple routes (like `users.list`)
2. Migrate one module at a time
3. Update tests to use the new patterns
4. Remove old route definitions once migration is complete
5. Update documentation to reflect the new patterns

The centralized route system makes the codebase more maintainable and provides better developer experience with validation and IDE support.
