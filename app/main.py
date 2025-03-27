import json
import logging
import queue
import os
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
from app.routes import chat, content, ig_api
from app.docs_config import custom_openapi

import weave

# --- Initialize Weave for Monitoring ---
try:
    weave.init("content-backend")
except Exception as e:
    logging.warning(f"Failed to initialize Weave monitoring: {e}")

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
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

port = int(os.environ.get("PORT", 8080))

# Set custom OpenAPI schema
app.openapi = lambda: custom_openapi(app)

# Include routers
app.include_router(chat.router, prefix="/api/v1", tags=["Chat"])
app.include_router(content.router, prefix="/api/v1", tags=["Content"])
app.include_router(ig_api.router, prefix="/api/v1", tags=["Instagram"])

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
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600,  # Cache preflight requests for 1 hour
)

# --- API Routes ---
@app.get("/")
async def root():
    return {
        "message": "Content Backend API",
        "version": "1.0.0",
        "status": "running"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": "1.0.0"
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=port)
