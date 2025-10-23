import os
from dotenv import load_dotenv

# Gmail OAuth scopes 
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
     "https://www.googleapis.com/auth/gmail.modify",
     "https://www.googleapis.com/auth/gmail.send",
     "openid",
     "https://www.googleapis.com/auth/userinfo.email",
     "https://www.googleapis.com/auth/userinfo.profile"
]

# YouTube OAuth scopes
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/youtube.upload",
    "openid",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/userinfo.email",
]

# Stripe configuration
STRIPE_API_KEY = os.getenv("STRIPE_API_KEY")

# Resend configuration
RESEND_API_KEY = os.getenv("RESEND_API_KEY")

# Groq configuration
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Grok configuration
GROK_API_KEY = os.getenv("GROK_API_KEY")
GROK_BASE_URL = os.getenv("GROK_BASE_URL")
GROK_DEPLOYMENT_NAME = os.getenv("GROK_DEPLOYMENT_NAME", "grok-4-fast-reasoning")

# Google AI configuration
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GOOGLE_EMBEDDING_URL = os.getenv("GOOGLE_EMBEDDING_URL", "https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent")

# Global backend URL
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")
# Global frontend URL
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")

# Instagram Configuration
INSTAGRAM_CLIENT_ID = os.getenv("INSTAGRAM_CLIENT_ID")
INSTAGRAM_CLIENT_SECRET = os.getenv("INSTAGRAM_CLIENT_SECRET")
INSTAGRAM_APP_SECRET = os.getenv("INSTAGRAM_APP_SECRET")  # For webhook signature verification
INSTAGRAM_WEBHOOK_VERIFY_TOKEN = os.getenv("INSTAGRAM_WEBHOOK_VERIFY_TOKEN", "your_verify_token_here")

# Azure Configuration (must be declared at module level before set_up())
AZURE_API_KEY = None
AZURE_ENDPOINT = None
AZURE_API_VERSION = None
AZURE_DEPLOYMENT_NAME = None
AZURE_MODEL_NAME = None

def set_up():
    """Loads environment variables from .env and returns them as a tuple."""
    # Load .env and override any exported env vars (source of truth = .env)
    load_dotenv(override=True)

    global STRIPE_API_KEY, RESEND_API_KEY, GROQ_API_KEY, GROK_API_KEY, GROK_BASE_URL, GROK_DEPLOYMENT_NAME, GOOGLE_API_KEY, GOOGLE_EMBEDDING_URL
    # Azure configuration (loaded from .env, not relying on exported env)
    global AZURE_API_KEY, AZURE_ENDPOINT, AZURE_API_VERSION, AZURE_DEPLOYMENT_NAME, AZURE_MODEL_NAME
    STRIPE_API_KEY = os.getenv("STRIPE_API_KEY")
    RESEND_API_KEY = os.getenv("RESEND_API_KEY")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    
    # Grok configuration
    GROK_API_KEY = os.getenv("GROK_API_KEY")
    GROK_BASE_URL = os.getenv("GROK_BASE_URL")
    GROK_DEPLOYMENT_NAME = os.getenv("GROK_DEPLOYMENT_NAME", "grok-4-fast-reasoning")
    
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
    GOOGLE_EMBEDDING_URL = os.getenv("GOOGLE_EMBEDDING_URL", "https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent")
    
    AZURE_API_KEY = os.getenv("AZURE_API_KEY")
    
    AZURE_ENDPOINT = os.getenv("AZURE_ENDPOINT")
    AZURE_API_VERSION = os.getenv("AZURE_API_VERSION", "2024-12-01-preview")
    AZURE_DEPLOYMENT_NAME = os.getenv("AZURE_DEPLOYMENT_NAME")
    AZURE_MODEL_NAME = os.getenv("AZURE_MODEL_NAME", "gpt-4o")
    
    # Detect environment
    ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
    IS_CLOUD_RUN = os.getenv("K_SERVICE") is not None  # K_SERVICE is set in Cloud Run

    INSTAGRAM_REDIRECT_URI = os.getenv("INSTAGRAM_REDIRECT_URI")
    GMAIL_REDIRECT_URI = os.getenv("GMAIL_REDIRECT_URI")
    CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")
    GOOGLE_PROJECT_ID = os.getenv("GOOGLE_PROJECT_ID")
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
    GOOGLE_LOCATION = os.getenv("GOOGLE_LOCATION")
    GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID").replace('"','') if os.getenv("GOOGLE_CLIENT_ID") else None
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET").replace('"','') if os.getenv("GOOGLE_CLIENT_SECRET") else None
    
    # Google Cloud Redis configuration
    REDIS_HOST = os.getenv("REDIS_HOST", "10.70.222.107")  # Direct VPC IP
    REDIS_PORT = os.getenv("REDIS_PORT", "6379")
    
    # Automatically disable Redis in local environments
    # Only enable Redis when explicitly set or running in Cloud Run
    default_redis_enabled = "true" if IS_CLOUD_RUN else "false"
    REDIS_ENABLED = os.getenv("REDIS_ENABLED", default_redis_enabled).lower() == "true"
    
    # New Redis settings for better Google Cloud Run compatibility
    REDIS_MAX_CONNECTIONS = int(os.getenv("REDIS_MAX_CONNECTIONS", "10"))
    REDIS_TIMEOUT = float(os.getenv("REDIS_TIMEOUT", "3.0"))
    REDIS_RETRY_LIMIT = int(os.getenv("REDIS_RETRY_LIMIT", "2"))
    REDIS_POOL_TIMEOUT = float(os.getenv("REDIS_POOL_TIMEOUT", "5.0"))
    
    # Rate limiting configuration
    RATE_LIMIT_REQUESTS = os.getenv("RATE_LIMIT_REQUESTS", "100")
    RATE_LIMIT_WINDOW_MINUTES = os.getenv("RATE_LIMIT_WINDOW_MINUTES", "15")

    PUBLIC_ROUTE_PREFIXES = ["/public", "/health"]
    TEST_ROUTE_PREFIXES = ["/test"]
    DEBUG_ROUTE_PREFIXES = ["/debug"]
    DEFAULT_AUTH_USER_RATE_LIMIT = "100/minute"
    DEFAULT_UNAUTH_USER_RATE_LIMIT = "10/minute"

    return (
        INSTAGRAM_CLIENT_ID,
        INSTAGRAM_CLIENT_SECRET,
        INSTAGRAM_REDIRECT_URI,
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
        RATE_LIMIT_REQUESTS,
        RATE_LIMIT_WINDOW_MINUTES,
        GOOGLE_CLIENT_ID,
        GOOGLE_CLIENT_SECRET,
        GMAIL_REDIRECT_URI,
        PUBLIC_ROUTE_PREFIXES,
        TEST_ROUTE_PREFIXES,
        DEBUG_ROUTE_PREFIXES,
        DEFAULT_AUTH_USER_RATE_LIMIT,
        DEFAULT_UNAUTH_USER_RATE_LIMIT,
        ENVIRONMENT,
        IS_CLOUD_RUN,
        STRIPE_API_KEY,
        RESEND_API_KEY,
        GROQ_API_KEY,
        GOOGLE_API_KEY,
        GOOGLE_EMBEDDING_URL
    )

(
    INSTAGRAM_CLIENT_ID,
    INSTAGRAM_CLIENT_SECRET,
    INSTAGRAM_REDIRECT_URI,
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
    RATE_LIMIT_REQUESTS,
    RATE_LIMIT_WINDOW_MINUTES,
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GMAIL_REDIRECT_URI,
    PUBLIC_ROUTE_PREFIXES,
    TEST_ROUTE_PREFIXES,
    DEBUG_ROUTE_PREFIXES,
    DEFAULT_AUTH_USER_RATE_LIMIT,
    DEFAULT_UNAUTH_USER_RATE_LIMIT,
    ENVIRONMENT,
    IS_CLOUD_RUN,
    STRIPE_API_KEY,
    RESEND_API_KEY,
    GROQ_API_KEY,
    GOOGLE_API_KEY,
    GOOGLE_EMBEDDING_URL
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

# Log Azure config context (no secrets)
try:
    logger.info(
        f"Azure config: endpoint='{AZURE_ENDPOINT}', deployment='{AZURE_DEPLOYMENT_NAME}', api_version='{AZURE_API_VERSION}'"
    )
except Exception:
    pass
