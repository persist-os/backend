import json
import logging
import queue
import os
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
from app.routes import chat, content
from app.docs_config import custom_openapi

import weave

# --- Initialize Weave for Monitoring ---
weave.init("content-backend")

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

# Set custom OpenAPI schema
app.openapi = custom_openapi

# Include routers
app.include_router(chat.router, prefix="/api/v1", tags=["Chat"])
app.include_router(content.router, prefix="/api/v1", tags=["Content"])

# Mount static files for documentation assets
app.mount("/static", StaticFiles(directory="static"), name="static")

# Configure CORS based on environment
origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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

# --- Run the Server ---
if __name__ == '__main__':
    port = int(os.getenv("PORT", "8080"))
    host = os.getenv("HOST", "0.0.0.0")
    uvicorn.run("app.main:app", host=host, port=port, reload=True)
