from fastapi.applications import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.security import HTTPBearer, APIKeyHeader, HTTPAuthorizationCredentials
import os
import queue
import logging
import asyncio
from fastapi import Request, Depends, HTTPException, status

from app.routes import chat, smart_note, api_keys, ambient_insights, feedback, markdown
from app.routes import smart_notes_inline, onboarding, project_discovery, admin
from app.routes.text_refinement import router as text_refinement_router
from app.routes.project_fingerprint import router as project_fingerprint_router
from app.routes.persona_crystallization import router as persona_crystallization_router

from app.subscription import endpoints as subscription_endpoints
from app.docs_config import setup_docs
from app.config_validation import validate_startup_config, validate_startup_services
from contextlib import asynccontextmanager
import httpx

# Configure logging at the start
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Create logger for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# --- Pass-through authentication dependency ---
async def get_api_key_or_token(request: Request):
    """Simple dependency that leverages the authentication from rate limiter middleware."""
    # Check if user is already authenticated by the rate limiter middleware
    if hasattr(request.state, "user_id") and request.state.user_id:
        return {"user_id": request.state.user_id, "from_middleware": True}
    
    # For public paths (already verified by middleware)
    from app.rate_limiter.middleware import _is_public_path
    if _is_public_path(request.url.path, request.method):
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
async def startup_validation():
    """Perform comprehensive startup validation"""
    logger.info("🚀 [STARTUP] Starting HeyContent Backend...")
    
    # Step 1: Validate configuration
    logger.info("📋 [STARTUP] Step 1: Validating configuration...")
    config_result = validate_startup_config()
    logger.info("✅ [STARTUP] Configuration validation completed")
    
    # Step 2: Validate services (in background to not block startup)
    logger.info("🏥 [STARTUP] Step 2: Validating service connectivity...")
    try:
        health_results = await validate_startup_services(config_result.config)
        logger.info("✅ [STARTUP] Service health checks completed")
    except Exception as e:
        logger.warning(f"⚠️ [STARTUP] Service health checks failed but continuing: {e}")
    
    logger.info("🎉 [STARTUP] Backend startup validation completed successfully!")
    
    return config_result

def log_registered_routes(app: FastAPI):
    """Log essential route information for health monitoring"""
    route_count = sum(1 for route in app.routes if hasattr(route, 'path') and hasattr(route, 'methods'))
    logger.info(f"📊 [ROUTES] Total routes registered: {route_count}")
    
    # Check critical service routes
    persona_routes = [r for r in app.routes if hasattr(r, 'path') and 'persona-crystallization' in r.path]
    if not persona_routes:
        logger.warning("⚠️ [ROUTES] No Persona Crystallization routes found!")

async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 [STARTUP] Application starting up...")
    
    # Perform startup validation
    config_result = await startup_validation()
    app.state.config = config_result.config
    
    # Initialize global async client
    app.state.async_client = httpx.AsyncClient(timeout=30.0)
    
    # Log essential route information
    log_registered_routes(app)
    
    logger.info("✅ [STARTUP] Application startup completed")
    
    yield
    
    # Cleanup on shutdown
    logger.info("🛑 [SHUTDOWN] Application shutdown initiated")
    await app.state.async_client.aclose()
    logger.info("✅ [SHUTDOWN] Application shutdown complete")

app = FastAPI(
    title="HeyContext Backend",
    description="Living Projects with AI",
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
    "https://www.heycontext.co", "http://www.heycontext.co",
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

# --- Project fingerprint payload validation middleware ---
@app.middleware("http")
async def log_project_fingerprint_payload(request: Request, call_next):
    try:
        if request.url.path == "/api/v1/project-fingerprint/generate" and request.method == "POST":
            raw = await request.body()
            try:
                import json
                data = json.loads(raw.decode() or "{}")
                transcript = data.get("conversation_transcript", [])
                # Only log errors or critical validation issues
                if not isinstance(transcript, list):
                    logging.getLogger("app.routes.project_fingerprint").warning(f"[generate:payload] Invalid transcript format")
                elif len(transcript) == 0:
                    logging.getLogger("app.routes.project_fingerprint").warning(f"[generate:payload] Empty transcript")
            except Exception as e:
                logging.getLogger("app.routes.project_fingerprint").warning(f"[generate:payload] Parse error: {e}")

            async def receive():
                return {"type": "http.request", "body": raw, "more_body": False}
            request._receive = receive  # type: ignore[attr-defined]
    except Exception:
        pass
    response = await call_next(request)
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
    logging.getLogger("rate_limiter").info("Redis client closed")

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

# API
app.include_router(api_keys.router, prefix="/api/v1", tags=["API Keys"])

# Subscription
app.include_router(subscription_endpoints.router, prefix="/api/v1", tags=["Subscription"])

# Ambient Insights
app.include_router(ambient_insights.router, prefix="/api/v1")
                   
# --- Feedback System ---
app.include_router(feedback.router, prefix="/api/v1/feedback", tags=["Feedback"])

# Project Fingerprint routes
app.include_router(project_fingerprint_router, tags=["Project Fingerprint"])

# Project Discovery routes (for conversing about projects)
app.include_router(project_discovery.router, prefix="/api/v1", tags=["Project Discovery"])

# Fingerprint Evolution routes (for processing conversation data)
from app.routes.fingerprint_evolution import router as fingerprint_evolution_router
app.include_router(fingerprint_evolution_router, prefix="/api/v1", tags=["Fingerprint Evolution"])

# Project Widgets routes
from app.routes.project_widgets import router as project_widgets_router
app.include_router(project_widgets_router, tags=["Project Widgets"])

# Persona Crystallization routes
app.include_router(persona_crystallization_router, prefix="/api/v1", tags=["Persona Crystallization"])

# Admin monitoring routes
app.include_router(admin.router, tags=["Admin Monitoring"])
