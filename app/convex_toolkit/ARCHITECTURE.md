# Convex Toolkit Architecture

## Two Different ConvexResponse Classes

The convex toolkit has **two different `ConvexResponse` classes** serving different purposes:

### 1. `core.py` ConvexResponse - **Agent Toolkit**
```python
# Located in: app/convex_toolkit/core.py
@dataclass
class ConvexResponse:
    success: bool
    data: Optional[Union[Dict, list]] = None  # LIMITED to Dict/list only
    error: Optional[str] = None
    message: Optional[str] = None
    
    def to_agent_string(self) -> str:  # Returns formatted strings for agents
```

**Purpose**: 
- Part of `ConvexToolkit` for AI agents
- Returns **formatted strings** for agent consumption
- Data limited to `Dict` or `list` only
- Includes sensitive data masking (`apiKey` → `[MASKED]`)

**Usage**:
```python
from app.convex_toolkit.core import ConvexToolkit
toolkit = ConvexToolkit()
result = await toolkit.get_user_by_id(user_id)  # Returns STRING
```

### 2. `models/base.py` ConvexResponse - **Application Client**
```python
# Located in: app/convex_toolkit/models/base.py
class ConvexResponse(BaseModel, Generic[T]):
    success: bool
    data: Optional[T] = None  # GENERIC - any type (string, ID, object, etc.)
    error: Optional[str] = None
    message: Optional[str] = None
```

**Purpose**:
- Direct application-to-Convex communication
- Returns **structured objects** for application logic
- Data can be **any type** (strings, IDs, objects, lists, etc.)
- Type-safe with proper validation

**Usage**:
```python
from app.convex_toolkit.client import convex_client
response = await convex_client.get_user_crystals(user_id)  # Returns ConvexResponse object
if response.success:
    crystals = response.data  # Properly typed data
```

## When to Use Which

### Use `core.py` ConvexToolkit when:
- ✅ Building AI agents that need formatted strings
- ✅ Need sensitive data masking (API keys, etc.)
- ✅ Working with simple Dict/list data only
- ✅ Agent-to-human communication

### Use `client.py` ConvexClient when:
- ✅ Building application logic
- ✅ Need type-safe object returns
- ✅ Working with any data type (strings, IDs, objects, etc.)
- ✅ Application-to-application communication
- ✅ Want consistent response handling

## Migration Strategy

### For Application Code (Recommended)
```python
# OLD: Scattered imports and inconsistent handling
from app.convex_toolkit.api.formation_convex import query_formation_data
from app.convex_toolkit.api.crystal_convex import get_user_crystals

# NEW: Centralized client with consistent handling
from app.convex_toolkit.client import convex_client
```

### For Agent Code (Keep Existing)
```python
# EXISTING: Agent toolkit (no changes needed)
from app.convex_toolkit.core import ConvexToolkit
toolkit = ConvexToolkit()
```

## Key Benefits of Client Approach

1. **Type Safety**: Generic `T` supports any data type
2. **Consistency**: All operations return same response format
3. **No Manual Unwrapping**: Automatic response handling
4. **Extensibility**: Easy to add new operations
5. **Maintainability**: Single place to update Convex logic

## Summary

- **`core.py`**: Agent toolkit with string formatting and Dict/list limitation
- **`client.py`**: Application client with type safety and any data type support
- **Choose based on your use case**: Agents vs Applications
- **New code should use `client.py`** for better type safety and consistency
