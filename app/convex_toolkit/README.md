# Convex Toolkit - Centralized Routes

This toolkit provides a centralized way to manage all Convex HTTP API routes. Instead of scattered route definitions throughout the codebase, all routes are defined in one simple file.

## Quick Start

### Using Routes

```python
from app.convex_toolkit import call_route, convex_api

# Simple route call
response = await call_route("users.list")

# Route with parameters  
user = await call_route("users.get_by_id", user_id="123")

# Or use the high-level API
user = await convex_api.users.get_by_id("123")
```

### Adding New Routes

Edit `routes.py` and add your route:

```python
"your_category.your_action": {
    "path": "api/your/endpoint/{param}",
    "method": "POST",
    "required_params": ["param1", "param2"],
    "optional_params": ["optional1"],
    "path_params": ["param"]
}
```

That's it! The route is immediately available throughout the toolkit.

## File Structure

- **`routes.py`** - The ROUTES dictionary - add your routes here
- `route_config.py` - RouteConfig class and get_route_config function
- `api/route_helper.py` - call_route function and ConvexAPI class
- `examples.py` - Live usage examples you can run
- `MIGRATION_GUIDE.md` - Specific migration patterns and gotchas

## Route Definition Format

Each route in `routes.py` follows this simple format:

```python
"category.action": {
    "path": "api/endpoint/path/{path_param}",
    "method": "GET|POST|PATCH|PUT|DELETE", 
    "required_params": ["param1", "param2"],
    "optional_params": ["optional1", "optional2"],
    "path_params": ["path_param"]
}
```

### Fields Explained

- **path**: The API endpoint path. Use `{param}` for path parameters
- **method**: HTTP method (GET, POST, PATCH, PUT, DELETE)
- **required_params**: Parameters that must be provided when calling the route
- **optional_params**: Parameters that can be provided but aren't required
- **path_params**: Parameters that go in the URL path (must match `{param}` in path)

## Examples

### Simple GET Route

```python
"users.list": {
    "path": "api/users",
    "method": "GET",
    "required_params": [],
    "optional_params": [],
    "path_params": []
}
```

### Route with Path Parameter

```python
"users.get_by_id": {
    "path": "api/users/{user_id}",
    "method": "GET", 
    "required_params": [],
    "optional_params": [],
    "path_params": ["user_id"]
}
```

### POST Route with Required and Optional Parameters

```python
"users.create": {
    "path": "api/users",
    "method": "POST",
    "required_params": ["name", "email"],
    "optional_params": ["image", "phone"],
    "path_params": []
}
```

### Complex Route

```python
"notes.update": {
    "path": "api/notes/{note_id}",
    "method": "PATCH",
    "required_params": ["userId", "updates"],
    "optional_params": ["merge_mode"],
    "path_params": ["note_id"]
}
```

## Usage Patterns

### 1. call_route Function

```python
from app.convex_toolkit import call_route

# List users
users = await call_route("users.list")

# Get user by ID  
user = await call_route("users.get_by_id", user_id="123")

# Create user with optional parameters
new_user = await call_route("users.create", 
                           name="John", 
                           email="john@example.com",
                           image="https://avatar.jpg")
```

### 2. ConvexAPI Class

```python
from app.convex_toolkit import convex_api

# User operations
users = await convex_api.users.list()
user = await convex_api.users.get_by_id("123")
new_user = await convex_api.users.create("John", "john@example.com")

# Chat operations  
conversation = await convex_api.chat.create_conversation("123", "Title", [])
```

### 3. RouteConfig Class (Advanced)

```python
from app.convex_toolkit import get_route_config, call_convex_api

route = get_route_config("users.get_by_id")
path = route.build_path(user_id="123")
args = route.build_args()
response = await call_convex_api(path, route.method.value, args)
```

## Adding a New Route - Step by Step

1. **Edit `routes.py`** - Add your route definition:

   ```python
   "products.create": {
       "path": "api/products",
       "method": "POST", 
       "required_params": ["name", "price"],
       "optional_params": ["description", "category"],
       "path_params": []
   }
   ```

2. **Use immediately** - The route is now available:

   ```python
   product = await call_route("products.create", 
                             name="Widget",
                             price=29.99,
                             description="A useful widget")
   ```

3. **Optional: Add to ConvexAPI** - Edit route_helper.py to add convenience methods if desired.

## Changing Existing Routes

Just edit the route definition in `routes.py`. The change applies everywhere immediately.

**Example - Change endpoint path:**

```python
# Before
"users.list": {
    "path": "api/users",
    # ...
}

# After  
"users.list": {
    "path": "api/v2/users",  # Changed path
    # ...
}
```

## Route Categories

Routes are organized by category using dot notation:

- `users.*` - User management
- `chat.*` - Chat and conversations  
- `smart_notes.*` - Smart notes
- `analyses.*` - Analysis operations
- `personas.*` - Persona management
- `stripe.*` - Stripe integration
- `usage.*` - Usage tracking
- And more...

## Best Practices

1. **Use descriptive names**: users.get_by_id not users.get
2. **Group by functionality**: chat.create_conversation, chat.add_message  
3. **Be consistent**: If one route uses userId, all should use userId
4. **Keep ROUTES simple**: Only path, method, and parameters
5. **Test your changes**: Run examples.py to verify new routes work
6. **Match existing patterns**: Follow the field naming in existing routes

## Troubleshooting

### Route Not Found

```python
# Error: KeyError: Route 'users.nonexistent' not found
await call_route("users.nonexistent")
```

**Solution**: Check the route name exists in ROUTES dictionary

### Missing Required Parameter  

```python
# Error: ValueError: Required parameter 'email' not provided
await call_route("users.create", name="John")
```

**Solution**: Provide all required parameters listed in the route definition

### Missing Path Parameter

```python
# Error: ValueError: Required path parameter 'user_id' not provided  
await call_route("users.get_by_id")
```

**Solution**: Provide all path parameters when calling the route

## Migration from Old Patterns

See `MIGRATION_GUIDE.md` for detailed migration instructions from the old scattered route definitions to the new centralized system.

---

**Remember**: Only edit `routes.py` to add or modify routes. Everything else is handled automatically!
