"""
Centralized CORS Configuration - SINGLE SOURCE OF TRUTH

All middleware and route handlers MUST use these constants.
This prevents CORS header drift and ensures consistency across the application.

Investigation: chatgpt_upload_cors_failure_2025_11_10.md

Environment Variables:
- CORS_ALLOWED_ORIGINS: Comma-separated list of additional allowed origins
- BACKEND_DOMAIN: Production backend domain (e.g., backend.example.com)
- FRONTEND_DOMAIN: Production frontend domain (e.g., example.com)
- VERCEL_PREVIEW_URL: Vercel preview deployment URL
"""
import os

def _get_cors_origins() -> list[str]:
    """
    Build CORS allowed origins from environment variables.

    Returns a list of allowed origins including:
    - Development localhost origins (always included)
    - Production origins from environment variables
    - Any additional origins from CORS_ALLOWED_ORIGINS env var
    """
    # Development origins (always included)
    origins = [
        "http://localhost:8080", "http://127.0.0.1:8080",
        "http://localhost:3000", "http://127.0.0.1:3000",
        "http://localhost:8000", "http://127.0.0.1:8000",
    ]

    # Production backend domain (e.g., backend.hicontent.co)
    backend_domain = os.getenv("BACKEND_DOMAIN")
    if backend_domain:
        origins.extend([
            f"https://{backend_domain}",
            f"http://{backend_domain}",
            backend_domain,
        ])

    # Production frontend domain (e.g., heycontext.co)
    frontend_domain = os.getenv("FRONTEND_DOMAIN")
    if frontend_domain:
        origins.extend([
            f"https://www.{frontend_domain}", f"http://www.{frontend_domain}",
            f"https://{frontend_domain}", f"http://{frontend_domain}",
        ])

    # Vercel preview URL
    vercel_preview_url = os.getenv("VERCEL_PREVIEW_URL")
    if vercel_preview_url:
        origins.append(vercel_preview_url)

    # Additional origins from CORS_ALLOWED_ORIGINS env var (comma-separated)
    additional_origins = os.getenv("CORS_ALLOWED_ORIGINS", "")
    if additional_origins:
        origins.extend([o.strip() for o in additional_origins.split(",") if o.strip()])

    return origins

# Allowed origins (built from environment variables)
CORS_ALLOWED_ORIGINS = _get_cors_origins()

# Allowed methods (standard REST + OPTIONS for preflight)
CORS_ALLOWED_METHODS = ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"]

# Allowed headers (COMPREHENSIVE - add new headers here as needed)
# CRITICAL: Any custom header used by frontend MUST be listed here
CORS_ALLOWED_HEADERS = [
    "Content-Type",          # Standard body content type
    "Authorization",         # API key / JWT auth
    "Content-Range",         # For chunked uploads (ChatGPT import, large files)
    "X-Request-ID",          # Request tracing
    "X-Api-Key",             # Legacy API key header (if used)
]

# Expose headers (for client to read from response)
# These headers are normally hidden from JavaScript but we allow reading them
CORS_EXPOSED_HEADERS = [
    "Content-Range",         # For chunked upload progress
    "X-Request-ID",          # For request tracing
]

# Credentials flag (cookies, authorization headers)
CORS_ALLOW_CREDENTIALS = True

# Max age for preflight cache (1 hour = 3600 seconds)
# Browser caches preflight response for this duration
CORS_MAX_AGE = 3600


def get_cors_headers_for_options() -> dict[str, str]:
    """
    Get CORS headers for OPTIONS (preflight) responses.
    
    Use this in middleware when manually handling OPTIONS requests.
    
    Returns:
        Dict of header name -> value for preflight responses
    """
    return {
        "Access-Control-Allow-Origin": "*",  # Will be overridden by CORSMiddleware for credential requests
        "Access-Control-Allow-Methods": ", ".join(CORS_ALLOWED_METHODS),
        "Access-Control-Allow-Headers": ", ".join(CORS_ALLOWED_HEADERS),
        "Access-Control-Max-Age": str(CORS_MAX_AGE),
    }


def validate_cors_config():
    """
    Validate CORS configuration at startup.
    
    Raises:
        ValueError: If critical headers are missing
    """
    required_headers = ["Content-Type", "Authorization"]
    missing = [h for h in required_headers if h not in CORS_ALLOWED_HEADERS]
    
    if missing:
        raise ValueError(
            f"CORS configuration missing required headers: {missing}. "
            f"Update CORS_ALLOWED_HEADERS in app/cors_config.py"
        )

