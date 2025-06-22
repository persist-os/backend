# HeyContent Auth Rules

This document covers the authentication and authorization architecture for the HeyContent backend. It provides a definitive guide for developers on how to handle user identity and secure API endpoints.

---

## 1. Authentication Strategy

The backend employs a dual authentication strategy to support both end-users and programmatic access:

1. **Firebase ID Tokens (JWT)**: For frontend users, the system uses JSON Web Tokens issued by **Firebase Authentication**. Users sign in via a Firebase-powered flow on the client-side, and the resulting ID token is sent as a `Bearer` token in the `Authorization` header.

2. **Custom API Keys**: For server-to-server integrations or third-party developers, the system supports custom-generated API keys. These keys are also sent in the `Authorization` header as a `Bearer` token.

All authentication is handled centrally by the `RateLimitMiddleware`, which acts as the primary gatekeeper for incoming requests.

---

## 2. Authentication Flow

All requests to non-public API endpoints pass through the `app.rate_limiter.middleware.RateLimitMiddleware`. The flow is as follows:

1. **Middleware Intercepts Request**: The middleware catches the request before it hits the route handler.
2. **Public Path Check**: It first determines if the path is public (e.g., `/docs`, `/health`, `/static/*`). If so, the request is passed through without authentication.
3. **Token Extraction**: For protected routes, the middleware invokes `app.auth.auth_service.authenticate_request()`. This service inspects the `Authorization` header for a `Bearer` token.
4. **Token Validation**:
    - The service attempts to validate the token as a **Firebase JWT** using `app.auth.api_keys.jwt_utils.validate_firebase_jwt()`. If successful, the user's Firebase `uid` is extracted.
    - If JWT validation fails, it treats the token as a **custom API key**. It hashes the key and queries the Convex database to find a matching `key_hash`. If a match is found, the associated `user_id` is retrieved.
5. **Rejection**: If the token is invalid or missing, the middleware rejects the request with a `401 Unauthorized` error.
6. **User ID Injection**: If authentication is successful, the `user_id` is attached to the request state (`request.state.user_id`). This makes the user's identity available throughout the request lifecycle.

---

## 3. Rate Limiting & Metered Billing

After successfully authenticating a user, the `RateLimitMiddleware` performs a second critical function: **rate limiting and usage-based billing**.

This logic is governed by a single list, `METERED_ROUTE_PREFIXES`, located in `app/rate_limiter/middleware.py`.

```python
# app/rate_limiter/middleware.py

METERED_ROUTE_PREFIXES = [
    "/api/v1/chat",
    "/api/v1/smart-note/analyze",
    "/api/v1/smart-notes-inline/generic-writing", # Example from recent changes
    # ... other AI-powered or billable routes
]
```

### How It Works

- **If a route's prefix IS in the list**: The middleware applies rate limits based on the user's subscription tier. Successful requests are logged via `log_usage_event` and reported to Stripe for billing.
- **If a route's prefix IS NOT in the list**: The request proceeds without being rate-limited or billed. This is for standard, non-intensive API calls like fetching data or updating settings.

**This is the single source of truth for what gets billed.**

---

## 4. API Key Management

Custom API keys provide long-lived credentials for programmatic access.

- **Generation**: New keys are generated via `app.auth.api_keys.management.generate_api_key()`.
  - A cryptographically secure raw key is created.
  - The key is **hashed** using `hash_api_key()` for secure storage.
  - The `key_hash`, a unique `key_id`, the associated `user_id`, and any permission `scopes` are stored in the `api_keys` table in Convex.
  - **Important**: The raw, unhashed key is returned to the user **only once** upon creation.
- **Revocation**: Keys are revoked using `app.auth.api_keys.management.revoke_api_key()`.

---

## 5. Firebase Integration

- **Initialization**: The Firebase Admin SDK is initialized as a singleton in `app.auth.firebase_admin_singleton.py`.
- **JWT Validation**: The `validate_firebase_jwt` function in `app.auth.api_keys.jwt_utils.py` uses `firebase_admin.auth.verify_id_token()` to verify a Firebase ID token.

---

## 6. Securing New Endpoints

By default, any new route added to a router is **protected** by the middleware.

To access the authenticated user's ID in a route handler, use the `Request` object:

```python
from fastapi import APIRouter, Request

router = APIRouter()

@router.get("/my-protected-data")
async def get_protected_data(request: Request):
    # The user_id is guaranteed to be available here.
    user_id = request.state.user_id
    # Fetch data for the user...
    return {"message": f"Data for user {user_id}"}
```

### Developer Action Required

When you create a new endpoint, you must decide if it is a billable action.

- If the endpoint uses AI or is otherwise resource-intensive and needs to be billed and rate-limited, you **MUST** add its path prefix to the `METERED_ROUTE_PREFIXES` list in `app/rate_limiter/middleware.py`. Failure to do so means usage will not be tracked or billed.
