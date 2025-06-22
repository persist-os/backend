# HeyContent Convex Toolkit Rules

This document outlines the architecture and usage of the `app.convex_toolkit` module, which is the single source of truth for all communication with the Convex backend. Adhering to these rules ensures consistency, maintainability, and predictable behavior.

---

## 1. Core Principles

The `convex_toolkit` serves as a strict abstraction layer over the Convex HTTP API. Its primary goals are:

1. **Centralization**: All Convex backend calls **MUST** go through this toolkit. Direct `httpx` calls to the Convex URL are forbidden elsewhere in the application.
2. **Consistency**: It provides a standardized set of asynchronous functions and a uniform response format for all backend interactions.
3. **Simplicity**: It hides the complexity of HTTP requests, retries, and error handling, presenting simple, domain-specific functions to the rest of the app.

---

## 2. Toolkit Architecture

The toolkit is composed of low-level API functions that provide a clean interface to the Convex backend.

### The Foundation: `api/base.py`

- **`call_convex_api`**: This is the workhorse of the entire toolkit. It is a single, generic function that performs the actual `httpx` call to a Convex HTTP endpoint.
- **Features**: It automatically handles URL construction, request retries for transient errors (like timeouts or 5xx status codes), and formats the response into a standard dictionary.

### Domain-Specific Modules: `api/*.py`

The `app/convex_toolkit/api/` directory organizes all data access functions into modules based on the data model they interact with.

- `users.py`: Manages user data.
- `smart_note_convex.py`: Handles creating, reading, and updating Smart Notes.
- `insta_convex.py`, `youtube_convex.py`, `gmail_convex.py`: Manage data for their respective platforms.
- `stripe_convex.py`: Manages subscription and customer data stored in Convex.
- `api_keys.py`: Manages API key storage and validation.

**AI Rule**: To find a function for interacting with Convex, look in the `app.convex_toolkit.api` directory, in the file corresponding to the data you need to access. All publicly available functions are exported in `app/convex_toolkit/api/__init__.py`.

---

## 3. How to Use the Toolkit

The toolkit functions are designed to be used within API routes and internal business logic. They should not be exposed directly as tools for AI agents.

Routes and services should directly import and `await` functions from the `api` modules. These functions return a standardized dictionary.

**AI Rule**: Always check the `success` key in the response dictionary before accessing the `data` key.

```python
from fastapi import APIRouter, HTTPException, Request
from app.convex_toolkit.api.users import get_user_by_id

router = APIRouter()

@router.get("/users/me")
async def get_current_user_data(request: Request):
    user_id = request.state.user_id
    response = await get_user_by_id(user_id)
    
    if not response.get("success"):
        error_msg = response.get("error", "Failed to fetch user data.")
        raise HTTPException(status_code=500, detail=error_msg)
        
    user_data = response.get("data")
    return {"user": user_data}
```

---

## 4. Adding a New Convex Interaction

Follow this process to add a new function to the toolkit.

### Step 1: Define the HTTP Endpoint in Convex

First, ensure the required HTTP action, query, or mutation exists in the Convex TypeScript backend in the convex/http.ts file. This will define the URL path (e.g., `/api/users/new-feature`).

#### Step 2: Create the Toolkit Function

In the appropriate Python module (`app/convex_toolkit/api/{domain}.py`), create a new `async` function. This function **MUST** use `call_convex_api`.

For example, to add `get_user_settings`, you would add the following to `app/convex_toolkit/api/users.py`:

```python
async def get_user_settings(user_id: str) -> Dict[str, Any]:
    """Fetches user settings from the Convex backend."""
    path = f"api/users/{user_id}/settings"
    return await call_convex_api(path, method="GET")
```

#### Step 3: Export the New Function

Add your new function to the `__all__` list in `app/convex_toolkit/api/__init__.py` to make it easily importable throughout the application.
