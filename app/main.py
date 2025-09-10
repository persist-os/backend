from fastapi.applications import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, APIKeyHeader, HTTPAuthorizationCredentials
import os
import queue
import logging
from fastapi import Request, Depends, HTTPException, status

from app.routes import chat, smart_note, api_keys, gmail, gmail_oauth_callback, gmail_analysis, youtube, youtube_oauth_callback, youtube_analysis, youtube_batch_analysis, youtube_channel_insights, instagram, instagram_batch_analysis, instagram_oauth_callback, instagram_delete, instagram_webhooks, markdown, platform_metadata, prompt_playground, ambient_insights, content_hub, email_test, email_campaigns, feedback
from app.routes import smart_notes_inline, onboarding
from app.routes import youtube_batch_tasks
from app.routes.text_refinement import router as text_refinement_router

from app.subscription import endpoints as subscription_endpoints
from app.routes.youtube_refresh import router as youtube_refresh_router
from app.routes.gmail_refresh import router as gmail_refresh_router
from app.docs_config import setup_docs
from contextlib import asynccontextmanager
import httpx

# Configure logging at the start
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Create logger for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

# --- Pass-through authentication dependency ---
async def get_api_key_or_token(request: Request):
    """Simple dependency that leverages the authentication from rate limiter middleware."""
    # Check if user is already authenticated by the rate limiter middleware
    if hasattr(request.state, "user_id") and request.state.user_id:
        logger.debug(f"✅ Using authentication from middleware: {request.state.user_id}")
        return {"user_id": request.state.user_id, "from_middleware": True}
    
    # For public paths (already verified by middleware)
    from app.rate_limiter.middleware import _is_public_path
    if _is_public_path(request.url.path, request.method):
        logger.debug(f"🟢 Public path access: {request.url.path}")
        return {"public": True}
    
    # This should not happen as rate limiter middleware should have authenticated or rejected the request already
    logger.warning(f"⚠️ Request reached route handler without authentication: {request.url.path}")
    return {}

# --- Logging setup ---
log_queue = queue.Queue()
class QueueHandler(logging.Handler):
    def emit(self, record):
        try:
            msg = self.format(record)
            log_queue.put(msg)
        except Exception:
            self.handleError(record)

handler = QueueHandler()
formatter = logging.Formatter('LOG: %(message)s')
handler.setFormatter(formatter)
logging.getLogger().addHandler(handler)

# --- FastAPI Initialization ---
async def lifespan(app: FastAPI):
    app.state.async_client = httpx.AsyncClient(timeout=30.0)
    yield
    await app.state.async_client.aclose()

app = FastAPI(
    title="Content Backend",
    description="AI-powered content creation and optimization platform",
    version="0.0.1",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    dependencies=[Depends(get_api_key_or_token)],
    swagger_ui_parameters={"persistAuthorization": True},
    lifespan=lifespan
)

# Custom OpenAPI schema with security settings
setup_docs(app)

# --- Mount Static Files ---
static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# --- CORS Configuration ---
origins = [
    "http://localhost:8080", "http://127.0.0.1:8080",
    "http://localhost:3000", "http://127.0.0.1:3000",
    "http://localhost:8000", "http://127.0.0.1:8000",
    "https://content-backend-216038426364.us-central1.run.app",
    "https://content-backend-216038426364.us-west1.run.app",
    "https://content-backend-216038426364.us-east1.run.app",
    "https://backend.hicontent.co", 
    "http://backend.hicontent.co", 
    "backend.hicontent.co",
    "https://www.heycontent.co", "http://www.heycontent.co",
    # Allow all origins in development mode for easier testing
    #"*"
]

is_production = os.getenv("ENVIRONMENT", "development").lower() == "production"

if is_production:
    app.add_middleware(HTTPSRedirectMiddleware)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[
            "content-backend-216038426364.us-central1.run.app",
            "backend.hicontent.co",
            "*.hicontent.co"
        ]
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600
)

# --- Security Headers Middleware ---
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    if is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; script-src 'self';"
    return response

# --- Rate Limiter Setup ---
from app.rate_limiter.middleware import configure_rate_limiter
configure_rate_limiter(app)

# --- Subscription Enforcement Setup (must be after rate limiter to access user_id) ---
from app.subscription.middleware import SubscriptionEnforcementMiddleware
app.add_middleware(SubscriptionEnforcementMiddleware)

# --- Shutdown hook for Redis ---
@app.on_event("shutdown")
async def shutdown_event():
    from app.rate_limiter.redis_client import close_redis_client
    await close_redis_client()
    logging.getLogger("rate_limiter").info("Application shutting down")

# --- Root Routes ---
@app.get("/")
async def root():
    return {"message": "Content Backend API", "version": "0.0.1", "status": "running"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "0.0.1"}

# --- Routers ---
# Main 
app.include_router(chat.router, prefix="/api/v1", tags=["Chat"])
app.include_router(onboarding.router)
app.include_router(smart_note.router, prefix="/api/v1")
app.include_router(smart_notes_inline.router, prefix="/api/v1")
app.include_router(text_refinement_router, tags=["Text Refinement"])

# Utilities
app.include_router(markdown.router, prefix="/api/v1", tags=["Markdown"])

# Social media - Instagram (Consolidated)
app.include_router(instagram.router, prefix="/api/v1/instagram", tags=["Instagram"])  # All API endpoints
app.include_router(instagram_batch_analysis.router, prefix="/api/v1", tags=["Instagram"])  # Batch analysis - restored separate file
app.include_router(instagram.background_router)  # Background tasks - no prefix (/instagram/full-profile-collect)
app.include_router(instagram_batch_analysis.background_router)  # Batch analysis background tasks
app.include_router(instagram_oauth_callback.router)  # Auth endpoints - no prefix (/instagram/oauth/callback)
app.include_router(instagram_delete.router)  # Webhook endpoints - no prefix (/instagram/delete, /instagram/deauthorize)
app.include_router(instagram_webhooks.router)  # Instagram webhook endpoints - no prefix (/instagram/webhook)

# Social media - YouTube
app.include_router(youtube.router)
app.include_router(youtube_analysis.router, prefix="/api/v1", tags=["Youtube"])
app.include_router(youtube_batch_analysis.router, prefix="/api/v1", tags=["Youtube"])
app.include_router(youtube_batch_tasks.background_router)  # YouTube batch analysis background tasks
app.include_router(youtube_channel_insights.router, prefix="/api/v1", tags=["Youtube"])
app.include_router(youtube_oauth_callback.router)
app.include_router(youtube_refresh_router, prefix="/api/v1", tags=["Youtube"])

# Social media - Gmail
app.include_router(gmail.router)
app.include_router(gmail_analysis.router, prefix="/api/v1", tags=["Gmail"])
app.include_router(gmail_analysis.background_router)  # Gmail batch analysis background tasks
app.include_router(gmail_oauth_callback.router)
app.include_router(gmail_refresh_router, prefix="/api/v1", tags=["Gmail"])

# API
app.include_router(api_keys.router, prefix="/api/v1", tags=["API Keys"])

# Platform metadata endpoints
app.include_router(platform_metadata.router, prefix="/api/v1", tags=["Platform Metadata"])

# Subscription
app.include_router(subscription_endpoints.router, prefix="/api/v1", tags=["Subscription"])

# Prompt Playground
app.include_router(prompt_playground.router, prefix="/api/v1")

# Ambient Insights
app.include_router(ambient_insights.router, prefix="/api/v1")

# Content Hub
app.include_router(content_hub.router, prefix="/api/v1")

# Test endpoints
app.include_router(email_test.router, prefix="/api/v1", tags=["Test"])

# --- Email Campaigns ---
app.include_router(email_campaigns.background_router)  # No prefix for background tasks
app.include_router(email_campaigns.testing_router, prefix="/api/v1", tags=["Email Testing"])  # Test endpoints with prefix

# --- Feedback System ---
app.include_router(feedback.router, prefix="/api/v1/feedback", tags=["Feedback"])
