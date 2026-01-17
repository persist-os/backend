# CORS Configuration Rules

**Investigation:** `chatgpt_upload_cors_failure_2025_11_10.md`  
**Status:** MANDATORY - Prevents CORS header drift and upload failures

---

## LAW X: CORS CONFIGURATION (ZERO TOLERANCE)

CORS configuration scattered across multiple files causes 100% failure rates for features requiring custom headers (e.g., chunked uploads). You will **NEVER** hardcode CORS headers outside of `app/cors_config.py`.

---

## THE PATTERN (MANDATORY)

### Single Source of Truth

**ALL** CORS configuration **MUST** live in `app/cors_config.py`:

```python
# backend/app/cors_config.py

CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "https://yourdomain.com",
    # ... all allowed origins
]

CORS_ALLOWED_METHODS = ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"]

CORS_ALLOWED_HEADERS = [
    "Content-Type",
    "Authorization",
    "Content-Range",  # For chunked uploads
    # Add new custom headers here
]

CORS_EXPOSED_HEADERS = [
    "Content-Range",
    "X-Request-ID",
]

CORS_ALLOW_CREDENTIALS = True
CORS_MAX_AGE = 3600
```

### Usage in Middleware

```python
# backend/app/rate_limiter/middleware.py
from app.cors_config import get_cors_headers_for_options

if method == "OPTIONS":
    response = Response(status_code=204)
    cors_headers = get_cors_headers_for_options()
    for header_name, header_value in cors_headers.items():
        response.headers[header_name] = header_value
    return response
```

### Usage in Main.py

```python
# backend/app/main.py
from app.cors_config import (
    CORS_ALLOWED_ORIGINS,
    CORS_ALLOWED_METHODS,
    CORS_ALLOWED_HEADERS,
    CORS_EXPOSED_HEADERS,
    CORS_ALLOW_CREDENTIALS,
    CORS_MAX_AGE,
    validate_cors_config
)

# Validate at startup
validate_cors_config()

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=CORS_ALLOW_CREDENTIALS,
    allow_methods=CORS_ALLOWED_METHODS,
    allow_headers=CORS_ALLOWED_HEADERS,
    expose_headers=CORS_EXPOSED_HEADERS,
    max_age=CORS_MAX_AGE
)
```

---

## FORBIDDEN PATTERNS

### ❌ WRONG: Hardcoded CORS Headers in Middleware

```python
# backend/app/rate_limiter/middleware.py
if method == "OPTIONS":
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    # ❌ Hardcoded! Will drift from main.py, missing custom headers
```

### ❌ WRONG: Route-Specific OPTIONS Handlers

```python
# backend/app/routes/my_route.py
@router.options("/upload/{upload_id}")
async def handle_options(upload_id: str):
    return JSONResponse(
        headers={
            "Access-Control-Allow-Headers": "Content-Type, Authorization"
            # ❌ Route-specific CORS! Conflicts with middleware, causes drift
        }
    )
```

### ❌ WRONG: Wildcard with Credentials

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ❌ Wildcard
    allow_credentials=True,  # ❌ Forbidden combo by CORS spec
)
```

**Why:** Browser rejects `Access-Control-Allow-Origin: *` when credentials are enabled.

---

## THE CHECKLIST (MANDATORY)

Before adding any endpoint that uses custom headers (e.g., `Content-Range`, `X-Custom-Header`):

1. ✅ **Add to centralized config:** Update `CORS_ALLOWED_HEADERS` in `app/cors_config.py`
2. ✅ **Add to exposed headers (if needed):** Update `CORS_EXPOSED_HEADERS` if client needs to read header from response
3. ✅ **Verify middleware uses centralized config:** Check that rate limiter imports from `cors_config.py`
4. ✅ **Remove route-specific OPTIONS handlers:** Middleware handles ALL OPTIONS requests
5. ✅ **Add test:** Create test in `tests/test_cors_headers.py` verifying new header is allowed
6. ✅ **Test preflight:** Use browser DevTools to verify OPTIONS response includes new header

---

## VERIFICATION PROTOCOL

### 1. No Hardcoded CORS Headers

```bash
grep -r "Access-Control-Allow-Headers.*=" backend/app/ --include="*.py" | grep -v "cors_config.py"
```

**Expected:** Zero matches (or only imports from `cors_config.py`)

**Violation:** Any hardcoded CORS headers outside `cors_config.py`

### 2. No Route-Specific OPTIONS Handlers

```bash
grep -r "@router.options" backend/app/routes/ --include="*.py"
```

**Expected:** Zero matches

**Violation:** Route-specific OPTIONS handlers conflict with middleware

### 3. All Middleware Uses Centralized Config

```bash
grep -r "from app.cors_config import" backend/app/ --include="*.py"
```

**Expected:** `middleware.py` and `main.py` import from `cors_config`

**Violation:** Missing imports mean hardcoded values exist

### 4. Custom Headers Are Listed

```bash
grep -r "Content-Range\|X-Custom-Header" backend/app/cors_config.py
```

**Expected:** All custom headers appear in `CORS_ALLOWED_HEADERS`

**Violation:** Custom headers missing = browser blocks preflight

---

## COMMON FAILURES

### Failure 1: Chunked Upload Blocked (chatgpt_upload_cors_failure_2025_11_10)

**Symptom:** Browser error: `Request header field Content-Range is not allowed by Access-Control-Allow-Headers`

**Root Cause:** Rate limiter middleware returned OPTIONS response without `Content-Range` in allowed headers

**Fix:** Added `Content-Range` to `CORS_ALLOWED_HEADERS` in centralized config

**Prevention:** All custom headers MUST be in centralized config, not hardcoded

### Failure 2: Route Handler Overrides Middleware

**Symptom:** Preflight works in development, fails in production (or vice versa)

**Root Cause:** Route-specific OPTIONS handler conflicts with middleware, execution order varies

**Fix:** Removed route-specific OPTIONS handler, let middleware handle all OPTIONS

**Prevention:** NEVER create route-specific OPTIONS handlers

### Failure 3: Wildcard with Credentials

**Symptom:** Browser error: `Access-Control-Allow-Origin: * is not allowed when credentials are enabled`

**Root Cause:** CORS spec forbids `allow_origins=["*"]` when `allow_credentials=True`

**Fix:** Use explicit origin allowlist instead of wildcard

**Prevention:** Always use explicit origin list, validate at startup

---

## DEBUGGING CORS ISSUES

### Browser DevTools Investigation

1. **Open DevTools → Network tab**
2. **Reproduce issue** (e.g., upload file)
3. **Find OPTIONS request** (preflight)
4. **Check Response Headers:**
   - `Access-Control-Allow-Headers` - Does it include your custom header?
   - `Access-Control-Allow-Methods` - Does it include your HTTP method?
   - `Access-Control-Allow-Origin` - Does it match your origin?
5. **Check actual request** (PUT, POST, etc.) - Does it get blocked?

### Backend Logs Investigation

```python
# Add to app/rate_limiter/middleware.py (development only)
if os.getenv("ENVIRONMENT") == "development":
    logger.debug(f"[CORS] OPTIONS {path} - Allowed headers: {cors_headers}")
```

### Common CORS Error Messages

| Browser Error | Root Cause | Fix |
|--------------|------------|-----|
| `Content-Range is not allowed by Access-Control-Allow-Headers` | Custom header missing from allowed list | Add to `CORS_ALLOWED_HEADERS` |
| `Method PUT is not allowed by Access-Control-Allow-Methods` | HTTP method missing from allowed list | Add to `CORS_ALLOWED_METHODS` |
| `Origin https://example.com is not allowed` | Origin not in allowlist | Add to `CORS_ALLOWED_ORIGINS` |
| `Wildcard * not allowed with credentials` | `allow_origins=["*"]` + `allow_credentials=True` | Use explicit origin list |

---

## STARTUP VALIDATION

The `validate_cors_config()` function prevents broken deployments:

```python
def validate_cors_config():
    """Validate CORS configuration at startup."""
    required_headers = ["Content-Type", "Authorization"]
    missing = [h for h in required_headers if h not in CORS_ALLOWED_HEADERS]
    
    if missing:
        raise ValueError(
            f"CORS configuration missing required headers: {missing}. "
            f"Update CORS_ALLOWED_HEADERS in app/cors_config.py"
        )
```

**Called in:** `app/main.py` before middleware setup

**Behavior:** Raises `ValueError` and prevents startup if critical headers missing

**Benefit:** Fails fast in development/staging, prevents production CORS failures

---

## TESTING

All CORS configurations MUST have automated tests:

```python
# backend/tests/test_cors_headers.py

def test_custom_header_allowed(client: TestClient):
    """Verify custom header is allowed in preflight."""
    response = client.options("/api/v1/my-endpoint")
    
    allowed_headers = response.headers.get("Access-Control-Allow-Headers", "")
    assert "X-Custom-Header" in allowed_headers, \
        f"X-Custom-Header missing from allowed headers: {allowed_headers}"
```

**Test Coverage:**
- ✅ All custom headers are in allowed list
- ✅ All HTTP methods are in allowed list
- ✅ Preflight returns correct headers
- ✅ Integration test simulates browser preflight flow

---

## WALL OF SHAME

- **2025-11-10:** CORS headers hardcoded in rate limiter middleware (missing `Content-Range`) → Feature broken for weeks, 100% failure rate for ChatGPT uploads >10MB
  - **Root Cause:** Rate limiter middleware intercepts OPTIONS with restrictive hardcoded header list
  - **Symptom:** Browser blocks chunked upload with `Content-Range not allowed` CORS error
  - **Pattern Violation:** CORS configuration scattered across 4 files with no centralization
  - **Prevention:** Centralized CORS in `cors_config.py`, removed route-specific OPTIONS handlers, added validation tests

---

## SUMMARY

**NEVER:**
- ❌ Hardcode CORS headers outside `cors_config.py`
- ❌ Create route-specific OPTIONS handlers
- ❌ Use wildcard origins with credentials enabled
- ❌ Forget to add custom headers to centralized config

**ALWAYS:**
- ✅ Import CORS constants from `cors_config.py`
- ✅ Add custom headers to `CORS_ALLOWED_HEADERS`
- ✅ Let middleware handle ALL OPTIONS requests
- ✅ Test preflight with browser DevTools
- ✅ Add automated tests for new headers
- ✅ Validate config at startup

**VERIFICATION:**
```bash
# Zero hardcoded CORS headers
grep -r "Access-Control-Allow-Headers.*=" backend/app/ --include="*.py" | grep -v "cors_config.py"

# Zero route-specific OPTIONS handlers
grep -r "@router.options" backend/app/routes/ --include="*.py"

# All custom headers in config
grep -r "Content-Range" backend/app/cors_config.py
```

**When in doubt:** Read `chatgpt_upload_cors_failure_2025_11_10.md` investigation report.

---

**END RULES**

