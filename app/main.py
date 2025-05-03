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
from app.routes import chat, content, smart_note, ig_api, youtube, api_keys, gmail, gmail_oauth_callback, youtube_oauth_callback
from app.docs_config import setup_docs

# Configure logging at the start
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Create logger for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

# --- Security dependencies ---
api_key_header = APIKeyHeader(name="x-api-key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)

# For development/test ease of use only
DEV_MODE_BYPASS_AUTH = os.getenv("DEV_MODE_BYPASS_AUTH", "false").lower() == "true"

async def get_api_key_or_token(request: Request, api_key: str = Depends(api_key_header), bearer_token: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    """Global authentication dependency that checks for API key or bearer token."""
    logger.debug(f"🔐 Authentication check for {request.method} {request.url.path}")
    
    # Check if user is already authenticated by the rate limiter middleware
    if hasattr(request.state, "user_id") and request.state.user_id:
        logger.info(f"✅ User already authenticated by middleware: {request.state.user_id}")
        return {"user_id": request.state.user_id, "from_middleware": True}
    
    logger.debug(f"📨 Request headers: {dict(request.headers)}")
    
    # In development, we can bypass auth completely if the env var is set
    if DEV_MODE_BYPASS_AUTH and not is_production:
        logger.warning("⚠️ Authentication bypass is enabled in development mode")
        return {"api_key": "dev_bypass_auth"}
    
    # First check if API key exists in any case variation (Swagger UI uses exact case)
    if not api_key:
        # Try different case variants since header names are case-insensitive in HTTP
        possible_headers = [
            "x-api-key", "X-API-Key", "x-api-key",
            "api-key", "Api-Key", "API-Key",
            "apikey", "ApiKey", "APIKey"
        ]
        for header in possible_headers:
            if header in request.headers:
                api_key = request.headers[header]
                logger.info(f"✅ Found API key in header: {header}")
                break
        
        # If still not found, try case-insensitive matching
        if not api_key:
            for header_name, value in request.headers.items():
                header_lower = header_name.lower()
                if header_lower in ["x-api-key", "api-key", "apikey"]:
                    api_key = value
                    logger.info(f"✅ Found API key in case-insensitive header: {header_name}")
                    break
    
    if api_key:
        logger.info(f"🔑 Attempting to validate API key (prefix: {api_key[:8]}...)")
        # Import here to avoid circular imports
        from app.auth.api_keys.validation_utility import validate_api_key_with_cache
        
        try:
            is_valid, key_data = await validate_api_key_with_cache(api_key)
            if is_valid and key_data:
                logger.info(f"✅ API key validated successfully for user: {key_data.get('user_id')}")
                return {"api_key": api_key, **key_data}
            else:
                logger.warning(f"❌ API key validation failed (prefix: {api_key[:8]}...)")
        except Exception as e:
            logger.error(f"💥 Error validating API key: {str(e)}", exc_info=True)
    else:
        logger.debug("ℹ️ No API key found in request")
    
    if bearer_token and bearer_token.credentials:
        logger.info("🎟️ Found bearer token, using it for authentication")
        return {"token": bearer_token.credentials}
    
    # For debugging - log all headers if authentication fails
    logger.warning("❌ Authentication failed - no valid credentials found")
    logger.debug(f"📨 Final headers state: {dict(request.headers)}")
    
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials or missing authentication",
        headers={"WWW-Authenticate": "Bearer,ApiKey"},
    )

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
app = FastAPI(
    title="Content Backend",
    description="AI-powered content creation and optimization platform",
    version="0.0.1",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    dependencies=[Depends(get_api_key_or_token)],
    swagger_ui_parameters={"persistAuthorization": True}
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
    "http://content-backend-216038426364.us-central1.run.app",
    "content-backend-216038426364.us-central1.run.app",
    "https://backend.hicontent.co", "http://backend.hicontent.co", "backend.hicontent.co"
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
app.include_router(chat.router, prefix="/api/v1", tags=["Chat"])
app.include_router(content.router, prefix="/api/v1", tags=["Content"])
from fastapi import APIRouter

# Create a separate router for routes that require authentication
authenticated_router = APIRouter(dependencies=[Depends(get_api_key_or_token)])

authenticated_router.include_router(smart_note.router, prefix="/api/v1", tags=["Smart Note"])

# Create a separate router for ig_api without authentication
ig_api_router = APIRouter()
ig_api_router.include_router(ig_api.router, prefix="/api/v1", tags=["Instagram"])
app.include_router(ig_api_router)
app.include_router(youtube.router, prefix="/api/v1", tags=["YouTube Analysis"])
app.include_router(youtube_oauth_callback.router)
app.include_router(gmail.router, prefix="/api/v1", tags=["Gmail"])
app.include_router(gmail_oauth_callback.router)
app.include_router(api_keys.router, prefix="/api/v1", tags=["API Keys"])


# Special route for Instagram OAuth callback without the /api/v1 prefix
@app.get("/instagram-callback")
async def root_instagram_callback(code: str):
    """
    Special route for Instagram callback to handle OAuth redirects without the /api/v1 prefix.
    This directly processes the Instagram code using the Instagram agent.
    """
    logging.info(f"Received callback at root /instagram-callback with code length: {len(code)}")
    print(f"Received callback at root /instagram-callback with code length: {len(code)}")

    try:
        from app.agents.instagram_agent import instagram_agent
        logging.info("Processing Instagram code using the agent")
        # Process the code directly
        instagram_data = await instagram_agent.store_instagram_data(code)

        logging.info(f"Successfully retrieved data for user: {instagram_data.username}")
        # Return data as JSON
        return {
            "access_token": instagram_data.access_token,
            "user_id": instagram_data.user_id,
            "username": instagram_data.username,
            "user_data": instagram_data.user_data,
            "media_data": instagram_data.media_data
        }
    except Exception as e:
        error_message = str(e)
        logging.error(f"Error in root Instagram callback: {error_message}")
        print(f"Error in root Instagram callback: {error_message}")

        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error_message
        )

# Add debug middleware to log all requests
@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.debug(f"📥 {request.method} {request.url.path}")
    logger.debug(f"📨 Headers: {dict(request.headers)}")
    response = await call_next(request)
    logger.debug(f"📤 Response status: {response.status_code}")
    return response