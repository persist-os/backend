"""
Centralized CORS Configuration - SINGLE SOURCE OF TRUTH

All middleware and route handlers MUST use these constants.
This prevents CORS header drift and ensures consistency across the application.

Investigation: chatgpt_upload_cors_failure_2025_11_10.md
"""

# Allowed origins (production + development)
CORS_ALLOWED_ORIGINS = [
    # Development
    "http://localhost:8080", "http://127.0.0.1:8080",
    "http://localhost:3000", "http://127.0.0.1:3000",
    "http://localhost:8000", "http://127.0.0.1:8000",
    
    # Production (Cloud Run)
    "https://content-backend-216038426364.us-central1.run.app",
    "https://content-backend-216038426364.us-west1.run.app",
    "https://content-backend-216038426364.us-east1.run.app",
    
    # Production (Custom Domain)
    "https://backend.hicontent.co", 
    "http://backend.hicontent.co", 
    "backend.hicontent.co",
    
    # Frontend Domains (Production)
    "https://www.heycontent.co", "http://www.heycontent.co",
    "https://www.heycontext.co", "http://www.heycontext.co",
    "https://heycontext.co", "http://heycontext.co",
    
    # Frontend Domains (Staging/Preview - Vercel)
    "https://heycontent-web-git-dev-divertissement-ai.vercel.app",
]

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

