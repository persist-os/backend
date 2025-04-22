import logging
import queue
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
from app.routes import chat, content, smart_note, ig_api, youtube, example_auth
from app.docs_config import custom_openapi
from app.rate_limiter.middleware import setup_rate_limiter
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware


# --- Log Capturing Setup ---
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

# --- FastAPI App Initialization ---
app = FastAPI(
    title="Content Backend",
    description="AI-powered content creation and optimization platform",
    version="0.0.1",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# Set custom OpenAPI schema
app.openapi = lambda: custom_openapi(app)

# Initialize rate limiter middleware - must be done before startup
import asyncio
loop = asyncio.get_event_loop()
loop.run_until_complete(setup_rate_limiter(app))

# Include routers
app.include_router(chat.router, prefix="/api/v1", tags=["Chat"])
app.include_router(content.router, prefix="/api/v1", tags=["Content"])
app.include_router(ig_api.router, prefix="/api/v1", tags=["Instagram"])
app.include_router(smart_note.router, prefix="/api/v1", tags=["Smart Note"])
app.include_router(youtube.router, prefix="/api/v1", tags=["YouTube Analysis"])
app.include_router(example_auth.router, prefix="/api/v1/auth", tags=["Authentication"])

# Get the absolute path to the static directory
static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")

# Mount static files for documentation assets
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Configure CORS based on environment
origins = [
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:3000",  # For frontend development
    "http://127.0.0.1:3000",  # For frontend development
    "https://content-backend-216038426364.us-central1.run.app",  # Production HTTPS
    "http://content-backend-216038426364.us-central1.run.app",   # Production HTTP
    "content-backend-216038426364.us-central1.run.app",          # Production without protocol
    "https://backend.hicontent.co",                              # Production Content domain
    "http://backend.hicontent.co",                               # Production Content domain HTTP
    "backend.hicontent.co",                                      # Production Content domain without protocol
]

# Add security middleware based on environment
is_production = os.getenv("ENVIRONMENT", "development").lower() == "production"

# In production, add HTTPS redirect middleware
if is_production:
    app.add_middleware(HTTPSRedirectMiddleware)
    # Add trusted host middleware
    app.add_middleware(
        TrustedHostMiddleware, 
        allowed_hosts=[
            "content-backend-216038426364.us-central1.run.app",
            "backend.hicontent.co",
            "*.hicontent.co"
        ]
    )

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600,  # Cache preflight requests for 1 hour
)

# Set up default security headers to be added to all responses
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    # Security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    # Only in production, add strict security headers
    if is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; script-src 'self';"
    return response

# Setup startup and shutdown events
@app.on_event("startup")
async def startup_event():
    # Log rate limiter initialization
    logger = logging.getLogger("rate_limiter")
    logger.info("Application starting with rate limiter already initialized")

@app.on_event("shutdown")
async def shutdown_event():
    # Shutdown handling is now in the rate_limiter module
    logger = logging.getLogger("rate_limiter")
    logger.info("Application shutting down")

# --- API Routes ---
@app.get("/")
async def root():
    return {
        "message": "Content Backend API",
        "version": "0.0.1",
        "status": "running"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": "0.0.1"
    }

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