from fastapi.applications import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.security import HTTPBearer, APIKeyHeader, HTTPAuthorizationCredentials
import os
import sys
import queue
import logging
import asyncio
import faulthandler
import signal
from fastapi import Request, Depends, HTTPException, status

from app.routes import chat, smart_note, api_keys, ambient_insights, feedback, markdown
from app.routes import smart_notes_inline, user
from app.routes import admin_emails
from app.routes import lattice_monitoring
from app.routes.text_refinement import router as text_refinement_router
from app.routes.file_upload import router as file_upload_router
from app.routes.embeddings import router as embeddings_router
from app.routes.background_jobs import router as background_jobs_router
from app.routes.chatgpt_import import router as chatgpt_import_router
from app.routes.content_sharing import router as content_sharing_router
from app.routes.convergence_testing import router as convergence_testing_router
from app.routes.convergence_config import router as convergence_config_router
from app.routes.intelligence_processing import router as intelligence_processing_router
from app.routes.multi_agent_testing import router as multi_agent_testing_router
from app.services.session_file_manager import session_file_manager


from app.subscription import endpoints as subscription_endpoints
from app.docs_config import setup_docs
from contextlib import asynccontextmanager
import httpx
from app.utility.async_resource_manager import get_shutdown_manager

# Configure logging at the start
# Get log level from environment variable (default: INFO for production)
LOG_LEVEL_STR = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_LEVEL = getattr(logging, LOG_LEVEL_STR, logging.INFO)

logging.basicConfig(
    level=LOG_LEVEL,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Silence noisy third-party libraries
logging.getLogger('httpcore').setLevel(logging.WARNING)
logging.getLogger('httpcore.http11').setLevel(logging.WARNING)
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('google_genai').setLevel(logging.WARNING)
logging.getLogger('google_genai.models').setLevel(logging.WARNING)
logging.getLogger('google.auth').setLevel(logging.WARNING)
logging.getLogger('google.auth.transport').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)

# Create logger for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# --- Pass-through authentication dependency ---
# Moved to app.auth.dependencies to prevent circular imports
from app.auth.dependencies import get_api_key_or_token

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

# --- Stack Trace Dump Handler for Debugging Hangs ---
def setup_stack_trace_handler():
    """
    Register SIGUSR1 handler for debugging hung processes.
    
    To dump stack traces when process hangs:
    1. Find PID: ps aux | grep uvicorn
    2. Send signal: kill -SIGUSR1 <PID>
    3. Check logs for stack trace dump
    
    Reference: Gemini Report Section 1, Method 2
    """
    def dump_stack_trace(sig, frame):
        stderr_fd = os.dup(2)
        with os.fdopen(stderr_fd, 'w') as f:
            f.write(f"--- STACK TRACE DUMP (Signal {sig}) ---\n")
            faulthandler.dump_traceback(file=f, all_threads=True)
            f.write("--- END STACK TRACE DUMP ---\n")
            f.flush()
    
    try:
        signal.signal(signal.SIGUSR1, dump_stack_trace)
        logger.info(f"[STARTUP] Stack trace handler registered. To dump: kill -SIGUSR1 {os.getpid()}")
    except Exception as e:
        logger.error(f"[STARTUP] Failed to setup signal handler: {e}")

def setup_shutdown_handler():
    """
    Note: Signal handlers are NOT registered here.
    
    Uvicorn handles SIGTERM/SIGINT signals automatically and triggers
    the lifespan shutdown handler, which contains all necessary cleanup logic.
    Registering custom signal handlers would interfere with uvicorn's shutdown mechanism.
    
    For Cloud Run: Uvicorn receives SIGTERM and gracefully shuts down through
    the lifespan handler, which cleans up all resources (aiohttp sessions, Redis, etc.).
    """
    # No signal handlers needed - uvicorn handles SIGTERM/SIGINT automatically
    logger.info("[STARTUP] Shutdown handled by uvicorn -> lifespan handler (no custom signal handlers)")

# --- FastAPI Initialization ---
async def lifespan(app: FastAPI):
    # Initialize application resources
    app.state.async_client = httpx.AsyncClient(timeout=30.0)
    
    # Register shutdown callback for the app's HTTP client
    shutdown_manager = get_shutdown_manager()
    
    async def cleanup_http_client():
        await app.state.async_client.aclose()
    
    async def cleanup_embedding_service():
        from app.agents.shared_services.embedding_service import embedding_service
        await embedding_service.cleanup()
    
    shutdown_manager.register_shutdown_callback(cleanup_http_client)
    shutdown_manager.register_shutdown_callback(cleanup_embedding_service)
    
    # Clean up old session files on startup
    try:
        session_file_manager.cleanup_old_sessions(max_age_hours=24)
        logger.info("Cleaned up old session files on startup")
    except Exception as e:
        logger.error(f"Error cleaning up session files on startup: {e}")
    
    # Setup stack trace dump handler for debugging hangs
    setup_stack_trace_handler()
    
    # Setup graceful shutdown handlers for Cloud Run
    setup_shutdown_handler()
    
    # === RATE LIMITER INITIALIZATION ===
    try:
        from app.rate_limiter.middleware import initialize_rate_limiter_startup
        await initialize_rate_limiter_startup(app)
        logger.info("[STARTUP] ✅ Rate limiter initialized")
    except Exception as e:
        logger.error(f"[STARTUP] ❌ Failed to initialize rate limiter: {e}", exc_info=True)
        # Continue startup even if rate limiter fails (graceful degradation)
    
    # === TOOL REGISTRATION ===
    try:
        from app.services.tool_registry import register_all_tools
        register_all_tools()
        logger.info("[STARTUP] ✅ Tools registered")
    except Exception as e:
        logger.error(f"[STARTUP] ❌ Failed to register tools: {e}", exc_info=True)
        # Continue startup even if tool registration fails (graceful degradation)
    
    # === SYNC SUBSCRIPTION PLANS TO CONVEX ===
    logger.info("[STARTUP] Syncing subscription plans to Convex")
    try:
        from app.subscription.utility.price_config import PRICE_CONFIG
        from app.convex_toolkit.api.subscription_plans_convex import sync_plans
        
        # Transform price config to plan format for Convex
        plans_to_sync = []
        sort_order = {"free": 0, "basic": 1, "pro": 2}
        
        for plan_key, plan_data in PRICE_CONFIG.items():
            for interval_key, interval_data in plan_data.items():
                plans_to_sync.append({
                    "planKey": plan_key,
                    "planName": plan_key.capitalize(),
                    "interval": "month" if interval_key == "monthly" else "year",
                    "priceId": interval_data["flat_price_id"],
                    "productId": interval_data["product_id"],
                    "meteredPriceId": interval_data.get("metered_price_id"),
                    "amount": interval_data["flat_fee"],
                    "currency": interval_data["currency"],
                    "includedRequests": interval_data["included_requests"],
                    "overage": interval_data["overage_rate"],
                    "features": [
                        f"{interval_data['included_requests']} requests/{'year' if interval_key == 'yearly' else 'month'}",
                        f"${interval_data['overage_rate']:.3f} per additional request" if interval_data['overage_rate'] > 0 else "No overage charges",
                        "Priority support" if plan_key == "pro" else "Standard support",
                        "All features included"
                    ],
                    "isMetered": interval_data.get("metered_price_id") is not None,
                    "active": True,
                    "sortOrder": sort_order.get(plan_key, 99)
                })
        
        sync_result = await asyncio.wait_for(
            sync_plans(plans_to_sync),
            timeout=30.0
        )
        if sync_result.get("success"):
            logger.info(f"[STARTUP] ✅ Synced {sync_result.get('syncedCount', 0)} plans to Convex")
        else:
            logger.error(f"[STARTUP] ❌ Failed to sync plans: {sync_result.get('error')}")
    except asyncio.TimeoutError:
        logger.error(f"[STARTUP] ❌ Timeout syncing plans to Convex (30s timeout exceeded)")
        # Continue startup even if plan sync fails
    except Exception as e:
        logger.error(f"[STARTUP] ❌ Error syncing plans to Convex: {e}")
        # Continue startup even if plan sync fails
    
    # === BACKGROUND JOB SYSTEM STARTUP ===
    logger.info("[STARTUP] Initializing background job system")
    
    try:
        from app.background_jobs.redis_job_queue import get_redis_job_queue
        from app.background_jobs.worker_pool import get_worker_pool
        from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
        
        # 🚀 Auto-discovery: Import executors package to trigger decorator registration
        # All executors in executors/ directory are automatically discovered and registered!
        from app.background_jobs.executors import EXECUTORS, HOOKS
        
        # 1. Initialize Redis Stream
        queue = get_redis_job_queue()
        try:
            await asyncio.wait_for(
                queue.initialize_stream(),
                timeout=10.0
            )
            logger.info("[STARTUP] ✅ Redis job queue initialized")
        except asyncio.TimeoutError:
            logger.error("[STARTUP] ❌ Timeout initializing Redis job queue (10s timeout exceeded)")
            raise  # Re-raise to trigger graceful degradation in outer try/except
        
        # 2. Create and configure workers
        worker_pool = get_worker_pool()
        workers = worker_pool.create_workers()
        
        # 3. Auto-register ALL executors and hooks (no manual imports needed!)
        for worker in workers:
            # Register all executors from registry
            for job_type, executor_fn in EXECUTORS.items():
                worker.register_executor(job_type, executor_fn)
            
            # Register all hooks from registry
            for job_type, hook_fn in HOOKS.items():
                worker.register_hook(job_type, hook_fn)
        
        # 3. Start worker pool
        try:
            await asyncio.wait_for(
                worker_pool.start(),
                timeout=15.0
            )
            logger.info("[STARTUP] ✅ Background job workers started")
        except asyncio.TimeoutError:
            logger.error("[STARTUP] ❌ Timeout starting worker pool (15s timeout exceeded)")
            raise  # Re-raise to trigger graceful degradation in outer try/except
        
        # 4. Start delayed job scheduler
        scheduler = get_delayed_job_scheduler()
        scheduler_task = asyncio.create_task(scheduler.start())
        app.state.scheduler_task = scheduler_task  # Track for cleanup
        logger.info("[STARTUP] ✅ Delayed job scheduler started")
        
        # 5. Recover stuck jobs from previous restarts (non-blocking)
        # Run in background to prevent startup hang if Convex is slow
        try:
            from app.background_jobs.job_recovery import recover_stuck_jobs
            async def _recover_jobs():
                try:
                    recovery_result = await recover_stuck_jobs(max_age_minutes=10)
                    if recovery_result.get("recovered", 0) > 0:
                        logger.info(f"[JOB_RECOVERY] ✅ Recovered {recovery_result['recovered']} stuck jobs")
                except Exception as e:
                    logger.warning(f"[JOB_RECOVERY] ⚠️ Job recovery failed (non-critical): {e}")
            
            asyncio.create_task(_recover_jobs())
            logger.info("[STARTUP] ✅ Job recovery started (background)")
        except Exception as recovery_error:
            logger.warning(f"[STARTUP] ⚠️ Job recovery initialization failed: {recovery_error}")
        
    except Exception as e:
        logger.error(f"[STARTUP] ❌ Failed to initialize background job system: {e}")
        # Continue startup even if background jobs fail (graceful degradation)
    
    # === CONVERGENCE RUNTIME INITIALIZATION ===
    try:
        from app.services.convergence_runtime_service import (
            convergence_runtime_service,
            CHAT_CONTEXT_ARMS,
        )
        await asyncio.wait_for(
            convergence_runtime_service.configure_system("chat", CHAT_CONTEXT_ARMS),
            timeout=20.0
        )
        logger.info("[STARTUP] ✅ Configured Convergence runtime for agent_type='chat'")
    except asyncio.TimeoutError:
        logger.error("[STARTUP] ❌ Timeout configuring Convergence runtime (20s timeout exceeded)")
        # Continue startup even if Convergence runtime fails (graceful degradation)
    except Exception as e:
        logger.error(f"[STARTUP] ❌ Failed to configure Convergence runtime: {e}", exc_info=True)
        # Continue startup even if Convergence runtime fails (graceful degradation)
    
    # === ADAPTIVE MODEL SELECTOR INITIALIZATION ===
    try:
        from app.services.adaptive_model_selector import adaptive_model_selector
        from app.agents.agent_registry import AGENT_REGISTRY
        
        # Get initial arms from registry (replaces INITIAL_CHAT_MODEL_ARMS)
        agent_def = AGENT_REGISTRY.get("chat")
        if agent_def and agent_def.variants:
            initial_arms = []
            for variant_id, variant in agent_def.variants.items():
                initial_arms.append({
                    "arm_id": variant_id,
                    "name": variant.name,
                    "params": {
                        "provider": variant.provider,
                        "model_id": variant.model_id,
                        "temperature": variant.model_settings.temperature if variant.model_settings else 0.7,
                        "max_tokens": variant.model_settings.max_tokens if variant.model_settings else 2048,
                        "top_p": variant.model_settings.top_p if variant.model_settings else 0.95,
                    },
                    "description": variant.description
                })
            
            await asyncio.wait_for(
                adaptive_model_selector.configure_system("chat", initial_arms),
                timeout=20.0
            )
            logger.info("[STARTUP] ✅ Configured Adaptive Model Selector for agent_type='chat'")
        else:
            logger.warning("[STARTUP] ⚠️ No variants found for 'chat' agent in registry, skipping Adaptive Model Selector configuration")
    except asyncio.TimeoutError:
        logger.error("[STARTUP] ❌ Timeout configuring Adaptive Model Selector (20s timeout exceeded)")
        # Continue startup even if model selector fails (graceful degradation)
    except Exception as e:
        logger.error(f"[STARTUP] ❌ Failed to configure Adaptive Model Selector: {e}", exc_info=True)
        # Continue startup even if model selector fails (graceful degradation)
    
    # === LATTICE AGENTS STARTUP (Phase 1 + Phase 2) ===
    try:
        from app.lattice.agents.implementations.orchestrator_agent import OrchestratorAgent
        from app.lattice.agents.implementations.widget_agent import WidgetAgent
        
        # Start OrchestratorAgent (Phase 1)
        orchestrator_agent = OrchestratorAgent()
        await orchestrator_agent.start()
        app.state.orchestrator_agent = orchestrator_agent
        logger.info("[STARTUP] ✅ OrchestratorAgent started")
        
        # Start WidgetAgent (Phase 2)
        widget_agent = WidgetAgent()
        await widget_agent.start()
        app.state.widget_agent = widget_agent
        logger.info("[STARTUP] ✅ WidgetAgent started")
    except Exception as e:
        logger.error(f"[STARTUP] ❌ Failed to start lattice agents: {e}", exc_info=True)
        # Continue startup even if lattice agents fail (graceful degradation)
    
    yield
    
    # === LATTICE AGENTS SHUTDOWN (Phase 1 + Phase 2) ===
    try:
        if hasattr(app.state, 'orchestrator_agent') and app.state.orchestrator_agent:
            await app.state.orchestrator_agent.stop()
            logger.info("[SHUTDOWN] ✅ OrchestratorAgent stopped")
    except Exception as e:
        logger.error(f"[SHUTDOWN] Error stopping OrchestratorAgent: {e}")
    
    try:
        if hasattr(app.state, 'widget_agent') and app.state.widget_agent:
            await app.state.widget_agent.stop()
            logger.info("[SHUTDOWN] ✅ WidgetAgent stopped")
    except Exception as e:
        logger.error(f"[SHUTDOWN] Error stopping WidgetAgent: {e}")
    
    # === BACKGROUND JOB SYSTEM SHUTDOWN ===
    logger.info("[SHUTDOWN] Stopping background job system")
    try:
        from app.background_jobs.worker_pool import get_worker_pool
        from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
        
        # Stop worker pool
        worker_pool = get_worker_pool()
        await worker_pool.stop()
        logger.info("[SHUTDOWN] ✅ Workers stopped")
        
        # Stop delayed job scheduler
        scheduler = get_delayed_job_scheduler()
        scheduler.stop()
        logger.info("[SHUTDOWN] ✅ Delayed job scheduler stopped")
        
        # Note: Redis connection is managed by the global redis client
        
    except Exception as e:
        logger.error(f"[SHUTDOWN] Error stopping background job system: {e}")
    
    # Graceful shutdown of all resources
    await shutdown_manager.shutdown(timeout=30.0)
    
    # === RATE LIMITER CLEANUP ===
    try:
        from app.rate_limiter.middleware import cleanup_rate_limiter_shutdown
        await cleanup_rate_limiter_shutdown(app)
    except Exception as e:
        logger.error(f"[SHUTDOWN] Error during rate limiter cleanup: {e}")
    
    # Cleanup Redis client (moved from deprecated @app.on_event("shutdown"))
    try:
        from app.rate_limiter.redis_client import close_redis_client
        await close_redis_client()
        logging.getLogger("rate_limiter").info("Redis client closed during shutdown")
    except Exception as e:
        logger.error(f"[SHUTDOWN] Error closing Redis client: {e}")
    
    # Cleanup app's HTTP client if not already closed
    if not app.state.async_client.is_closed:
        await app.state.async_client.aclose()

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


# --- CORS Configuration (Centralized) ---
from app.cors_config import (
    CORS_ALLOWED_ORIGINS,
    CORS_ALLOWED_METHODS,
    CORS_ALLOWED_HEADERS,
    CORS_EXPOSED_HEADERS,
    CORS_ALLOW_CREDENTIALS,
    CORS_MAX_AGE,
    validate_cors_config
)

# Validate CORS config at startup (raises ValueError if invalid)
validate_cors_config()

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
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=CORS_ALLOW_CREDENTIALS,
    allow_methods=CORS_ALLOWED_METHODS,
    allow_headers=CORS_ALLOWED_HEADERS,
    expose_headers=CORS_EXPOSED_HEADERS,
    max_age=CORS_MAX_AGE
)

# Add middleware to handle CORS on error responses (like 413)
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response as StarletteResponse

class CORSErrorMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        try:
            response = await call_next(request)
            # If it's an error status, ensure CORS headers are present
            if response.status_code >= 400:
                origin = request.headers.get("origin")
                if origin and origin in CORS_ALLOWED_ORIGINS:
                    response.headers["Access-Control-Allow-Origin"] = origin
                    response.headers["Access-Control-Allow-Credentials"] = "true"
            return response
        except Exception as e:
            # If an exception occurs, return error with CORS headers
            origin = request.headers.get("origin", "")
            headers = {}
            if origin in CORS_ALLOWED_ORIGINS:
                headers["Access-Control-Allow-Origin"] = origin
                headers["Access-Control-Allow-Credentials"] = "true"
            return StarletteResponse(
                content=str(e),
                status_code=500,
                headers=headers
            )

app.add_middleware(CORSErrorMiddleware)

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

# --- Debug logging for assignment fingerprint payloads (captures even on 422) ---
@app.middleware("http")
async def log_assignment_fingerprint_payload(request: Request, call_next):
    try:
        if request.url.path == "/api/v1/assignment-fingerprint/generate" and request.method == "POST":
            raw = await request.body()
            try:
                import json
                data = json.loads(raw.decode() or "{}")
                transcript = data.get("conversation_transcript", [])
                preview = {
                    "keys": list(data.keys()),
                    "project_id": data.get("project_id"),
                    "project_name": data.get("project_name"),
                    "transcript_len": len(transcript) if isinstance(transcript, list) else "n/a",
                    "first": (transcript[0] if isinstance(transcript, list) and len(transcript) > 0 else None),
                    "last": (transcript[-1] if isinstance(transcript, list) and len(transcript) > 0 else None),
                    "roles_ok": (all(isinstance(m.get("role"), str) for m in transcript) if isinstance(transcript, list) else None),
                    "contents_ok": (all(isinstance(m.get("content"), str) for m in transcript) if isinstance(transcript, list) else None),
                    "timestamps_ok": (all((m.get("timestamp") is None) or isinstance(m.get("timestamp"), (int, float)) for m in transcript) if isinstance(transcript, list) else None),
                }
                logging.getLogger("app.routes.assignment_fingerprint").info(f"[generate:payload] {preview}")
            except Exception as e:
                logging.getLogger("app.routes.assignment_fingerprint").warning(f"[generate:payload] parse error: {e}; raw_len={len(raw)}")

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
# REMOVED: Deprecated @app.on_event("shutdown") handler
# Redis cleanup is now handled in the lifespan shutdown section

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
app.include_router(smart_note.router, prefix="/api/v1")
app.include_router(smart_notes_inline.router, prefix="/api/v1")
app.include_router(text_refinement_router, tags=["Text Refinement"])

# Utilities
app.include_router(markdown.router, prefix="/api/v1", tags=["Markdown"])

# API
app.include_router(api_keys.router, prefix="/api/v1", tags=["API Keys"])

# User Management
app.include_router(user.router, prefix="/api/v1", tags=["User"])

# Subscription
app.include_router(subscription_endpoints.router, prefix="/api/v1", tags=["Subscription"])

# Ambient Insights
app.include_router(ambient_insights.router, prefix="/api/v1")
                   
# --- Feedback System ---
app.include_router(feedback.router, prefix="/api/v1/feedback", tags=["Feedback"])
# Project Widgets routes
from app.routes.project_widgets import router as project_widgets_router
app.include_router(project_widgets_router, tags=["Project Widgets"])

# Execution Plans routes (AI-generated widget execution plans)
# TODO: Re-enable when execution_plans route is implemented
# from app.routes.execution_plans import router as execution_plans_router
# app.include_router(execution_plans_router)

# Widget Runner routes (widget execution and outputs)
from app.routes.widget_runner import router as widget_runner_router
app.include_router(widget_runner_router, tags=["Widget Runner"])

# System Health routes
from app.routes.system_health import router as system_health_router
app.include_router(system_health_router, prefix="/api/v1", tags=["System Health"])

# Cognitive Field Formation routes
from app.routes.cognitive_field_formation import router as cognitive_field_formation_router
app.include_router(cognitive_field_formation_router, tags=["Cognitive Field Formation"])

from app.routes.stardust import router as stardust_router
app.include_router(stardust_router, tags=["Stardust"])


# Intelligence processing test routes
app.include_router(intelligence_processing_router, tags=["Intelligence Processing"])

# ChatGPT Import routes
app.include_router(chatgpt_import_router, tags=["ChatGPT Import"])

# Chat routes (with context cognitive_field_intelligence)
from app.routes.chat import router as chat_router
app.include_router(chat_router, tags=["Chat"])

# File Upload routes
app.include_router(file_upload_router, prefix="/api/v1/files", tags=["File Upload"])

# Embeddings routes
app.include_router(embeddings_router, tags=["Embeddings"])

# Background Jobs Monitoring
app.include_router(background_jobs_router, prefix="/api/v1")

# Content Sharing Routes
app.include_router(content_sharing_router, prefix="/api/v1/content-sharing", tags=["Content Sharing"])

# Convergence Testing Routes (internal, for optimization)
app.include_router(convergence_testing_router, tags=["Convergence Testing"])
app.include_router(convergence_config_router, prefix="/api/v1/convergence", tags=["Convergence Config"])
app.include_router(multi_agent_testing_router, tags=["Multi-Agent Testing"])

# Translation routes (AI-powered translation with caching)
from app.routes.translation import router as translation_router
app.include_router(translation_router, tags=["Translation"])

# Widget Scheduling routes (user control over widget execution schedules)
from app.routes.widget_scheduling import router as widget_scheduling_router
app.include_router(widget_scheduling_router, prefix="/api/v1", tags=["Widget Scheduling"])

# Gmail routes (OAuth, sending, data collection)
from app.routes.gmail import router as gmail_router
from app.routes.gmail_oauth_callback import router as gmail_oauth_callback_router
from app.routes.email_artifacts import router as email_artifacts_router
from app.routes.artifact_export import router as artifact_export_router
from app.routes.link_metadata import router as link_metadata_router
app.include_router(gmail_router, tags=["Gmail"])

# Admin email routes
app.include_router(admin_emails.router, prefix="/api/v1", tags=["Admin Emails"])
# Lattice monitoring routes
app.include_router(lattice_monitoring.router, prefix="/api/v1", tags=["Lattice Monitoring"])
app.include_router(gmail_oauth_callback_router, tags=["Gmail"])
app.include_router(email_artifacts_router, tags=["Email Artifacts"])
app.include_router(artifact_export_router, tags=["Artifact Export"])
app.include_router(link_metadata_router, tags=["Link Metadata"])
