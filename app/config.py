import os
from dotenv import load_dotenv

# Stripe configuration
STRIPE_API_KEY = os.getenv("STRIPE_API_KEY")

# Resend configuration
RESEND_API_KEY = os.getenv("RESEND_API_KEY")

# Groq configuration
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Google AI configuration
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GOOGLE_EMBEDDING_URL = os.getenv("GOOGLE_EMBEDDING_URL", "https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent")

# Global backend URL
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")
# Global frontend URL
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")

# Gmail API scopes
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/userinfo.profile",
    "openid",
    "https://www.googleapis.com/auth/gmail.modify", 
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly"
]

# Azure Configuration (must be declared at module level before set_up())
AZURE_API_KEY = None
AZURE_ENDPOINT = None
AZURE_API_VERSION = None

def set_up():
    """Loads environment variables from .env and returns them as a tuple."""
    # Load .env and override any exported env vars (source of truth = .env)
    load_dotenv(override=True)

    global STRIPE_API_KEY, RESEND_API_KEY, GROQ_API_KEY, GOOGLE_API_KEY, GOOGLE_EMBEDDING_URL
    # Azure configuration (loaded from .env, not relying on exported env)
    global AZURE_API_KEY, AZURE_ENDPOINT, AZURE_API_VERSION
    STRIPE_API_KEY = os.getenv("STRIPE_API_KEY")
    RESEND_API_KEY = os.getenv("RESEND_API_KEY")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
    GOOGLE_EMBEDDING_URL = os.getenv("GOOGLE_EMBEDDING_URL", "https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent")
    
    AZURE_API_KEY = os.getenv("AZURE_API_KEY")
    AZURE_ENDPOINT = os.getenv("AZURE_ENDPOINT")
    AZURE_API_VERSION = os.getenv("AZURE_API_VERSION", "2024-12-01-preview")
    
    # Deployment names are hardcoded as they're part of the application config
    
    # Detect environment
    ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
    IS_CLOUD_RUN = os.getenv("K_SERVICE") is not None  # K_SERVICE is set in Cloud Run

    CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")
    GOOGLE_PROJECT_ID = os.getenv("GOOGLE_PROJECT_ID")
    GOOGLE_LOCATION = os.getenv("GOOGLE_LOCATION")
    GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID").replace('"','') if os.getenv("GOOGLE_CLIENT_ID") else None
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET").replace('"','') if os.getenv("GOOGLE_CLIENT_SECRET") else None
    
    # Google Cloud Redis configuration
    # Default to localhost for local dev, VPC IP for Cloud Run
    default_redis_host = "10.70.222.107" if IS_CLOUD_RUN else "localhost"
    REDIS_HOST = os.getenv("REDIS_HOST", default_redis_host)
    REDIS_PORT = os.getenv("REDIS_PORT", "6379")
    
    # Automatically disable Redis in local environments
    # Only enable Redis when explicitly set or running in Cloud Run
    default_redis_enabled = "true" if IS_CLOUD_RUN else "false"
    REDIS_ENABLED = os.getenv("REDIS_ENABLED", default_redis_enabled).lower() == "true"
    
    # New Redis settings for better Google Cloud Run compatibility
    # Reduce connection pool size for Cloud Run (5 vs 10) for efficiency
    default_max_connections = "5" if IS_CLOUD_RUN else "10"
    REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", default_max_connections))
    REDIS_TIMEOUT = float(os.getenv("REDIS_TIMEOUT", "3.0"))
    REDIS_RETRY_LIMIT = int(os.getenv("REDIS_RETRY_LIMIT", "2"))
    REDIS_POOL_TIMEOUT = float(os.getenv("REDIS_POOL_TIMEOUT", "5.0"))
    
    # Lua Script Feature Flag (Phase 2)
    # NOTE: Disabled by default - Redis doesn't allow BLOCK in Lua scripts
    # Lua scripts provide atomic operations but lose blocking benefit
    REDIS_USE_LUA_SCRIPTS = os.getenv("REDIS_USE_LUA_SCRIPTS", "false").lower() == "true"
    
    # Crystal OS Integration Feature Flag (Phase 5)
    # NOTE: Disabled by default - requires crystal-os package and gradual rollout
    # Enables Crystal OS in run_agent() for learning and evolution
    ENABLE_CRYSTAL_OS = os.getenv("ENABLE_CRYSTAL_OS", "false").lower() == "true"
    
    # Rate limiting configuration
    RATE_LIMIT_REQUESTS = os.getenv("RATE_LIMIT_REQUESTS", "100")
    RATE_LIMIT_WINDOW_MINUTES = os.getenv("RATE_LIMIT_WINDOW_MINUTES", "15")

    PUBLIC_ROUTE_PREFIXES = ["/public", "/health"]
    TEST_ROUTE_PREFIXES = ["/test"]
    DEBUG_ROUTE_PREFIXES = ["/debug"]
    DEFAULT_AUTH_USER_RATE_LIMIT = "100/minute"
    DEFAULT_UNAUTH_USER_RATE_LIMIT = "10/minute"

    return (
        CONVEX_HTTP_URL,
        GOOGLE_PROJECT_ID,
        GOOGLE_LOCATION,
        GOOGLE_APPLICATION_CREDENTIALS,
        REDIS_HOST,
        REDIS_PORT,
        REDIS_ENABLED,
        REDIS_MAX_CONNECTIONS,
        REDIS_TIMEOUT,
        REDIS_RETRY_LIMIT,
        REDIS_POOL_TIMEOUT,
        REDIS_USE_LUA_SCRIPTS,
        ENABLE_CRYSTAL_OS,
        RATE_LIMIT_REQUESTS,
        RATE_LIMIT_WINDOW_MINUTES,
        GOOGLE_CLIENT_ID,
        GOOGLE_CLIENT_SECRET,
        PUBLIC_ROUTE_PREFIXES,
        TEST_ROUTE_PREFIXES,
        DEBUG_ROUTE_PREFIXES,
        DEFAULT_AUTH_USER_RATE_LIMIT,
        DEFAULT_UNAUTH_USER_RATE_LIMIT,
        ENVIRONMENT,
        IS_CLOUD_RUN,
        STRIPE_API_KEY,
        GROQ_API_KEY,
        GOOGLE_API_KEY,
        GOOGLE_EMBEDDING_URL,
    )

(
    CONVEX_HTTP_URL,
    GOOGLE_PROJECT_ID,
    GOOGLE_LOCATION,
    GOOGLE_APPLICATION_CREDENTIALS,
    REDIS_HOST,
    REDIS_PORT,
    REDIS_ENABLED,
    REDIS_MAX_CONNECTIONS,
    REDIS_TIMEOUT,
    REDIS_RETRY_LIMIT,
    REDIS_POOL_TIMEOUT,
    REDIS_USE_LUA_SCRIPTS,
    ENABLE_CRYSTAL_OS,
    RATE_LIMIT_REQUESTS,
    RATE_LIMIT_WINDOW_MINUTES,
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    PUBLIC_ROUTE_PREFIXES,
    TEST_ROUTE_PREFIXES,
    DEBUG_ROUTE_PREFIXES,
    DEFAULT_AUTH_USER_RATE_LIMIT,
    DEFAULT_UNAUTH_USER_RATE_LIMIT,
    ENVIRONMENT,
    IS_CLOUD_RUN,
    STRIPE_API_KEY,
    GROQ_API_KEY,
    GOOGLE_API_KEY,
    GOOGLE_EMBEDDING_URL,
) = set_up()

# Log environment configuration when imported
import logging
logger = logging.getLogger("app.config")
logger.info(f"Environment: {ENVIRONMENT}")
logger.info(f"Running in Cloud Run: {IS_CLOUD_RUN}")
logger.info(f"Redis Enabled: {REDIS_ENABLED}")
if REDIS_ENABLED:
    logger.info(f"Redis Connection: {REDIS_HOST}:{REDIS_PORT}")
else:
    logger.info("Redis disabled - using in-memory rate limiting")
