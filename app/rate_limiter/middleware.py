import os
import time
import json
import asyncio
import logging
from datetime import datetime
from typing import Optional, Dict, Any

import redis.asyncio as redis
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .core import RateLimiter, create_rate_limiter, InMemoryRateLimitStrategy
from .redis_client import get_redis_client, execute_with_retry
from app.auth.auth_service import auth_service
from app.convex_toolkit.api.stripe_convex_usage import log_usage_event
from app.convex_toolkit.api.stripe_convex_usage import (
    get_usage_summary as convex_get_usage_summary,
)
from app.convex_toolkit.api.stripe_convex import get_subscription_from_db
from app.subscription.utility.price_config import get_price_info
import uuid

logger = logging.getLogger("rate_limiter")

# Global telemetry counter for reporting usage
request_counters = {"total": 0, "allowed": 0, "blocked": 0, "errors": 0, "auth_failures": 0}

# Global rate limiter instance - initialized with default in-memory
_rate_limiter: Optional[RateLimiter] = RateLimiter(InMemoryRateLimitStrategy())
_redis_client: Optional[redis.Redis] = None
_redis_initialized = False  # Track if Redis initialization has been attempted
_metered_request_seen = False  # Track if we've seen any metered requests

# Global batch sync worker tracking
batch_worker_task = None
batch_shutdown_event = None

# Constants
REDIS_SHORT_TIMEOUT = 2.0  # Short timeout for Redis operations

# -----------------------------------------------------------------------
# Strict helpers for scalar-only userId usage
# -----------------------------------------------------------------------
def _normalize_user_id(possible_user_id: Any) -> Optional[str]:
    """
    Return a scalar string userId if possible. If an object/dict is provided,
    attempt to extract common keys; otherwise return None.

    This helper must NEVER raise. It is used for building keys and for
    downstream logging calls to ensure we never interpolate dicts into URLs
    or identifiers.
    """
    try:
        if possible_user_id is None:
            return None
        if isinstance(possible_user_id, str):
            return possible_user_id.strip() or None
        if isinstance(possible_user_id, (int, float)):
            return str(possible_user_id)
        if isinstance(possible_user_id, dict):
            # Try common keys in order of likelihood
            for key in ("userId", "user_id", "id", "_id"):  # keep small and strict
                value = possible_user_id.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
                if isinstance(value, (int, float)):
                    return str(value)
            return None
        # Fallback for other objects: use their string only if it looks scalar-ish
        text = str(possible_user_id)
        # Heuristic: avoid logging obviously dict-like/obj-like strings
        if text.startswith("{") and text.endswith("}"):
            return None
        return text or None
    except Exception:
        # Be defensive; never raise from normalizer
        return None

# =======================================================================
# METERED_ROUTE_PREFIXES
# -----------------------------------------------------------------------
# CRITICAL: ONLY these route prefixes are counted towards ALL usage metering,
# quota, rate limiting, and Stripe billing. If a route is NOT listed here,
# it is FULLY EXCLUDED from all usage/quota/rate/billing logic.
#
# To meter a new AI-powered or billable route, add its prefix here.
#
# Matching is PREFIX-based (not exact match), so subpaths are included.
#
# WARNING: Changing this list affects billing and user quotas!
# =======================================================================
METERED_ROUTE_PREFIXES = [
    "/api/v1/chat",                        # AI chat endpoint
    "/api/v1/ambient_insights/generate",   # Ambient insights generation (AI)
    "/api/v1/smart-notes-inline/generic-writing",
    "/api/v1/smart-notes-inline/smart-note-analysis",
    "/api/v1/smart-notes-inline/note-idea-suggestions",
    "/api/v1/smart-notes/generate-metadata",
    "/api/v1/smart-notes/refine-text",     # Text refinement (AI)
    "/api/v1/widgets/run",                  # Widget execution (AI-powered)
    "/api/v1/crystal_intelligence/analyze", # Crystal analysis (AI)
    "/api/v1/project-discovery",           # Project discovery conversation (AI)
    "/api/v1/translate",                    # AI-powered translation
    "/api/v1/crystal-formation/manual",     # Manual crystal formation (AI)
    "/api/v1/project-widgets/generate",     # Widget generation (AI)
    "/api/v1/embeddings/generate",          # Embedding generation (AI)
    "/api/v1/convergence/context-enrichment" # Convergence testing (AI)
]

def is_metered_route(path: str) -> bool:
    """
    Return True if the given path should be counted towards ALL usage metering.
    ONLY these prefixes are considered for quota, rate limiting, and Stripe usage.
    """
    return any(path.startswith(prefix) for prefix in METERED_ROUTE_PREFIXES)

def _is_public_path(path: str, method: str = None) -> bool:
    """Checks if the path is considered public (no auth/rate limiting needed)."""
    # Allow all OPTIONS requests for CORS preflight
    if method == "OPTIONS":
        return True

    # Updated list of common public paths
    public_prefixes = [
        "/docs",
        "/redoc",
        "/favicon.ico",
        "/openapi.json",
        "/static",
        "/health",
        "/api/v1/chatgpt/upload/",  # ChatGPT file upload (upload_id is auth token)
        "/instagram/auth-url",
        "/instagram/full-profile-collect",
        "/instagram/batch-analyze-task",  # Background task endpoint
        "/instagram/oauth/callback",
        "/instagram/webhook",  # Instagram webhook endpoints
        "/instagram/patch-post-insights",  # ADDED for Cloud Tasks
        "/instagram/patch-profile-insights",  # ADDED for Cloud Tasks
        "/instagram/patch-posts-batch-insights",  # ADDED for Cloud Tasks (batch)
        "/youtube/oauth/callback",
        "/youtube/full-profile-collect",
        "/youtube/batch-analyze-task",   # Background task endpoint
        "/gmail/full-profile-collect",
        "/gmail/smart-refresh",     # Background task endpoint
        "/gmail/oauth/callback",
        "/gmail/batch-analyze-task",  # Gmail batch analysis background endpoint
        "/email-campaigns",  # Email campaigns background task endpoints
        "/api/v1/background-tasks",  # Background task endpoints (cron jobs, schedulers)
        "/api/v1/crystal_intelligence",  # Crystal intelligence analysis (system service)
        "/api/v1/subscription",
        "/subscription",
        "/api/v1/subscription/webhook",
        "/api/v1/test",  # Test endpoints (no auth required)
        "/.well-known/appspecific/com.chrome.devtools.json",
    ]

    # Allow API key creation without authentication
    if path == "/api-keys" or path == "/api/v1/api-keys" or path == "/api/v1/api-keys/":
        logger.debug(f"Allowing API key creation endpoint: {path}")
        return True

    # --- CUSTOM BYPASS ROUTES ---
    gmail_bypass_routes = [
        "/gmail/messages",
        "/gmail/message/",  # for /gmail/message/{message_id}
        "/gmail/labels",
        "/api/v1/gmail/messages",
        "/api/v1/gmail/message/",  # for /api/v1/gmail/message/{message_id}
        "/api/v1/gmail/labels",
    ]
    # Exact match or prefix match for routes with path params
    for bypass in gmail_bypass_routes:
        if path == bypass or path.startswith(bypass):
            logger.debug(f"Bypassing auth/rate limit for: {path}")
            return True

    return path == "/" or any(path.startswith(prefix) for prefix in public_prefixes)

async def _lazy_init_redis():
    """Lazy initialization of Redis client only when first metered request is seen."""
    global _redis_client, _rate_limiter, _redis_initialized
    
    if _redis_initialized:
        return _redis_client
    
    _redis_initialized = True
    logger.info("Lazy initializing Redis client for first metered request...")
    
    try:
        redis_client_task = get_redis_client()
        _redis_client = await asyncio.wait_for(redis_client_task, timeout=5.0)
        if _redis_client:
            # Create the Redis-based rate limiter 
            redis_rate_limiter = await create_rate_limiter(_redis_client)
            # Only replace the default if Redis connection succeeded
            _rate_limiter = redis_rate_limiter
            logger.info("Redis-based rate limiter initialized successfully via lazy loading.")
        else:
            logger.warning("Redis client not available during lazy init. Continuing with in-memory rate limiter.")
    except asyncio.TimeoutError:
        logger.error("Timeout connecting to Redis during lazy init. Continuing with in-memory rate limiter.")
    except Exception as redis_error:
        logger.error(f"Redis connection failed during lazy init: {redis_error}. Continuing with in-memory rate limiter.")
    
    return _redis_client


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Middleware for authenticating requests and enforcing per-user rate limits.
    Integrates with Redis for distributed rate limiting if available.
    
    IMPORTANT: This middleware uses the user_id as the single source of truth for rate limiting,
    NOT the API key itself. This ensures consistent rate limiting even when API keys are rotated
    or when users have multiple keys, all mapping back to the same user identity.
    """
    def __init__(self, app: FastAPI):
        super().__init__(app)
        # Note: Rate limiter and Redis client will be lazily initialized when needed

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        method = request.method
        
        # **OPTIMIZATION 1: Check public paths FIRST - bypass ALL processing for public routes**
        if _is_public_path(path, method):
            logger.debug(f"[USAGE] Skipping ALL processing for public path: {method} {path}")
            # For OPTIONS requests, add CORS headers
            if method == "OPTIONS":
                response = Response(status_code=204)
                response.headers["Access-Control-Allow-Origin"] = "*"
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
                return response
            return await call_next(request)

        # **OPTIMIZATION 2: Only initialize rate limiter for non-public routes**
        logger.debug(f"Processing {method} {path}")
        current_rate_limiter = _rate_limiter
        if not current_rate_limiter:
            logger.debug("Rate limiter not initialized yet. Allowing request.")
            return await call_next(request)

        # --- AUTHENTICATION FOR ALL NON-PUBLIC ROUTES ---
        user_id = None
        try:
            user_id = await auth_service.authenticate_request(request)
            if not user_id:
                raise ValueError("Authentication service returned None user ID.")
        except Exception as auth_error:
            logger.warning(f"Authentication failed for {method} {path}: {auth_error}")
            request_counters["auth_failures"] += 1
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": "Authentication required", "detail": str(auth_error) or "Valid API key or token required.", "path": path},
                headers={"WWW-Authenticate": "Bearer error=\"invalid_token\""}
            )

        # Attach user_id to request state for potential use in route handlers
        request.state.user_id = user_id.get("user_id") if isinstance(user_id, dict) else user_id
        normalized_user_id = _normalize_user_id(request.state.user_id)
        if not normalized_user_id:
            logger.warning("[USAGE] user_id is not a scalar string; using 'invalid-user' placeholder for keys; logging will be skipped.")
            normalized_user_id = "invalid-user"
        request.state.normalized_user_id = normalized_user_id

        # --- ONLY APPLY USAGE/QUOTA/RATE LOGIC FOR METERED ROUTES ---
        if not is_metered_route(path):
            logger.debug(f"Skipping rate limiting for non-metered path: {method} {path}")
            return await call_next(request)

        # **OPTIMIZATION 3: Lazy initialize Redis only when first metered request is seen**
        global _metered_request_seen, batch_worker_task, batch_shutdown_event
        if not _metered_request_seen:
            _metered_request_seen = True
            redis_client = await _lazy_init_redis()
            # Re-get the potentially updated rate limiter
            current_rate_limiter = _rate_limiter
            
            # Start batch sync worker only if Redis is available
            if redis_client and batch_shutdown_event and not batch_worker_task:
                batch_worker_task = asyncio.create_task(batch_sync_worker(redis_client, batch_shutdown_event))
                logger.info("Batch sync worker started after lazy Redis initialization.")

        # Metered route: apply quota, billing, rate limiting, etc.
        request_counters["total"] += 1
        meter_name = getattr(request.state, "meter_name", "api_requests")
        should_meter = True
        today_date = datetime.utcnow().strftime("%Y%m%d")
        rate_limit_key = f"{normalized_user_id}:{today_date}"

        # First check rate limiting without tracking usage
        is_allowed, retry_after, remaining = await current_rate_limiter.check_rate_limit(rate_limit_key, path)

        if not is_allowed:
            request_counters["blocked"] += 1
            await self._log_violation_to_redis(normalized_user_id, path, retry_after)
            logger.warning(f"Rate limit blocked for user {normalized_user_id}, path: {method} {path}. Retry after: {retry_after}s")
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"error": f"Rate limit exceeded. Try again in {retry_after} seconds.", "path": path},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(current_rate_limiter.requests_per_window),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time()) + retry_after)
                }
            )

        # Request allowed, process it first
        request_counters["allowed"] += 1
        logger.debug(f"Rate limit allowed for user {normalized_user_id}, path: {method} {path}. Remaining: {remaining}")
        
        # --- FREE-TIER ENFORCEMENT: Block requests after free quota is exhausted ---
        try:
            # Determine included requests based on subscription
            included_requests = 50  # Default free tier
            plan_key = "free"
            interval_key = "monthly"

            # Skip external lookups if user id is invalid placeholder
            subscription_data = None
            if normalized_user_id != "invalid-user":
                try:
                    subscription_data = await get_subscription_from_db(normalized_user_id)
                except Exception as sub_e:
                    subscription_data = None
                    logger.warning(f"Failed to fetch subscription for user {normalized_user_id}: {sub_e}")

            if subscription_data:
                # CRITICAL FIX: Use includedRequests from Convex directly
                # This is the ACTUAL user's quota from their subscription record
                if "includedRequests" in subscription_data:
                    included_requests = int(subscription_data.get("includedRequests"))
                    logger.info(f"Using includedRequests from Convex for user {normalized_user_id}: {included_requests}")
                else:
                    # Fallback: Look up in price_config only if field missing
                    plan_id = subscription_data.get("planId") or subscription_data.get("plan")
                    interval = subscription_data.get("interval") or "monthly"
                    
                    if isinstance(plan_id, str):
                        if plan_id.startswith("monthly_"):
                            plan_key = plan_id.replace("monthly_", "")
                            interval_key = "monthly"
                        elif plan_id.startswith("yearly_"):
                            plan_key = plan_id.replace("yearly_", "")
                            interval_key = "yearly"
                        else:
                            plan_key = plan_id
                            interval_key = interval
                            
                    try:
                        price_info = get_price_info(plan_key, interval_key)
                        included_requests = int(price_info.get("included_requests", 50))
                        logger.info(f"Using includedRequests from price_config for user {normalized_user_id}: {included_requests}")
                    except Exception as price_e:
                        logger.warning(f"Price config lookup failed for user {normalized_user_id}: {price_e}. Using default 50.")
                        included_requests = 50

            # Only enforce hard cap for free tier users
            if included_requests <= 50:
                # Fetch current period usage total from Convex
                current_usage = 0
                if normalized_user_id != "invalid-user":
                    try:
                        import httpx
                        async with httpx.AsyncClient() as client:
                            usage_summary = await convex_get_usage_summary(normalized_user_id, client)
                        # Convex returns keys like total/total_usage
                        current_usage = int(
                            usage_summary.get("total")
                            or usage_summary.get("total_usage")
                            or 0
                        )
                    except Exception as usage_e:
                        logger.error(f"Failed to load usage summary for user {normalized_user_id}: {usage_e}")
                        current_usage = 0

                # If user already reached free quota, block this request
                # 50th request is last allowed → block when current_usage >= included_requests
                if current_usage >= included_requests:
                    request_counters["blocked"] += 1
                    logger.info(
                        f"Blocking request for user {normalized_user_id}: free tier limit reached ({current_usage}/{included_requests})"
                    )
                    return JSONResponse(
                        status_code=status.HTTP_402_PAYMENT_REQUIRED,
                        content={
                            "error": "Free tier limit reached. Please upgrade to continue.",
                            "code": "FREE_LIMIT_EXCEEDED",
                            "included": included_requests,
                            "used": current_usage,
                            "upgrade_path": "/dashboard/subscribe-tab/subscription",
                        },
                        headers={
                            "X-Free-Tier-Limit": str(included_requests),
                            "X-Free-Tier-Used": str(current_usage),
                        },
                    )
        except Exception as gate_e:
            logger.error(f"Error during free-tier enforcement for user {normalized_user_id}: {gate_e}")

        # Process the request and get the response
        response = await call_next(request)
        
        # Now that we have the response, track the usage with the status code
        try:
            await self.track_usage_after_response(
                rate_limiter=current_rate_limiter,
                user_id=normalized_user_id,
                rate_limit_key=rate_limit_key,
                request=request,
                response=response,
                meter_name=meter_name,
                should_meter=should_meter
            )
        except Exception as e:
            logger.error(f"Error tracking usage after response: {e}")
            
        # Update rate limit headers with remaining count
        remaining_after_request = remaining - 1 if remaining > 0 else 0
        response.headers.update({
            "X-RateLimit-Limit": str(current_rate_limiter.requests_per_window),
            "X-RateLimit-Remaining": str(remaining_after_request),
            "X-RateLimit-Reset": str(int(time.time() + current_rate_limiter.window_minutes * 60))
        })
        
        return response

    async def track_and_log_usage(self, rate_limiter, user_id, rate_limit_key, request, meter_name, should_meter: bool = False):
        """
        Centralized usage tracker. Checks rate limits and returns (is_allowed, retry_after, remaining).
        Note: Convex logging is handled in track_usage_after_response.
        """
        return await rate_limiter.check_rate_limit(rate_limit_key, request.url.path)

    async def _start_telemetry_reporter(self):
        """Background task to report telemetry data periodically - only runs if Redis is active."""
        while True:
            await asyncio.sleep(60) # Report every 60 seconds
            try:
                # **OPTIMIZATION 4: Only report telemetry if we're actually using Redis**
                if _redis_client and _metered_request_seen:
                    # Log telemetry data (could also send to monitoring system)
                    logger.info(f"Rate Limit Telemetry (last 60s): {request_counters}")
                    try:
                        await _redis_client.ping()
                        logger.debug("Redis connection is healthy")
                    except Exception as e:
                        logger.warning(f"Redis ping failed: {str(e)}")
                else:
                    logger.debug("Skipping telemetry - Redis not active or no metered requests seen")
            except Exception as e:
                logger.error(f"Error in telemetry reporter: {e}")

    async def track_usage_after_response(self, rate_limiter, user_id, rate_limit_key, request, response, meter_name, should_meter=False):
        """
        Track usage after the response is available, so we can include the status code.
        """
        try:
            import httpx
            from app.convex_toolkit.api.stripe_convex_usage import log_usage_event
            
            request_id = str(uuid.uuid4())
            now = int(datetime.utcnow().timestamp() * 1000)  # CRITICAL: Convert to milliseconds for Convex
            
            # Get client IP and user agent from request headers
            client_ip = request.client.host if request.client else "0.0.0.0"
            user_agent = request.headers.get("user-agent", "unknown")
            
            # Get the full URL and path
            url = str(request.url)
            path = request.url.path
            method = request.method
            
            # Get response status code
            status_code = response.status_code
            
            # Determine status based on status code
            status = "success" if status_code < 400 else "error"
            
            # Do not attempt external logging if user_id is invalid placeholder
            if user_id == "invalid-user":
                logger.warning("[USAGE] Skipping external usage logging due to invalid user_id placeholder.")
                return

            # Log the usage event with all available context (no retries, no raise)
            async with httpx.AsyncClient() as client:
                try:
                    result = await log_usage_event(
                        user_id=user_id,
                        timestamp=now,
                        model=meter_name,
                        status=status,
                        qty=1,
                        client=client,
                        request_id=request_id,
                        endpoint=request.url.hostname,
                        method=method,
                        path=path,
                        status_code=status_code,
                        user_agent=user_agent,
                        ip_address=client_ip
                    )
                except Exception as log_err:
                    logger.warning(f"Convex usage log exception (non-fatal): {log_err}")
                    result = {"success": False, "error": str(log_err)}

                if not result.get("success", True):
                    logger.warning(f"Convex usage log failed (non-fatal): {result}")
                
                # Report to Stripe for successful metered requests
                if should_meter and status == "success":
                    try:
                        await report_usage(user_id, meter_name, 1)
                    except Exception as e:
                        logger.error(f"Error reporting usage to Stripe: {e}")
                        
                # Note: Rate limiting usage is already tracked in check_rate_limit call above
                # No need to increment again here as it would double-count the usage
            
        except Exception as e:
            # Never raise from usage tracking; logging must not cause 500s
            logger.error(f"Error in track_usage_after_response (non-fatal): {e}")
            return

    async def _log_violation_to_redis(self, user_id: str, path: str, retry_after: int):
        """Logs rate limit violation details to Redis if available."""
        if not _redis_client:
            logger.debug("Redis client not available, skipping violation logging to Redis.")
            return

        violation_key = f"rate_limit:violations:{user_id}"
        violation_data = {
            "path": path,
            "timestamp": int(time.time()),
            "retry_after": retry_after
        }
        
        try:
            async with _redis_client.pipeline(transaction=True) as pipe:
                pipe.rpush(violation_key, json.dumps(violation_data))
                # Keep only the last 100 violations
                pipe.ltrim(violation_key, -100, -1)
                # Set expiration (1 week)
                pipe.expire(violation_key, 7 * 24 * 3600)
                await pipe.execute()
        except Exception as e:
            logger.error(f"Failed to log violation to Redis: {e}")

# --- Unified usage tracking function ---
from app.subscription.usage.stripe_usage import report_usage
from app.rate_limiter.batch_sync import batch_sync_worker

async def track_usage(rate_limiter, user_id: str, route: str, meter_name: str = "api_requests"):
    """
    Check rate limits in Redis.
    
    Args:
        rate_limiter: The rate limiter instance to use
        user_id: The ID of the user to track usage for
        route: The API route being accessed
        meter_name: The name of the meter (kept for backward compatibility)
        
    Returns:
        Tuple[bool, int, int]: (is_allowed, retry_after_seconds, remaining_requests)
    """
    # Use the current date for daily rate limiting
    today_date = datetime.utcnow().strftime("%Y%m%d")
    rate_limit_key = f"{user_id}:{today_date}"
    # Check/increment rate limit in Redis
    is_allowed, retry_after, remaining = await rate_limiter.check_rate_limit(rate_limit_key, route)
    return is_allowed, retry_after, remaining


def configure_rate_limiter(app: FastAPI):
    """Configures rate limiting middleware and initializes resources on startup/shutdown."""
    global _redis_client, batch_worker_task, batch_shutdown_event
    from app.rate_limiter.batch_sync import batch_sync_worker
    import asyncio
    # Add the middleware BEFORE the startup event
    app.add_middleware(RateLimitMiddleware)
    logger.info("Rate limiter middleware added successfully.")

    # Initialize batch sync shutdown event
    batch_shutdown_event = asyncio.Event()

    @app.on_event("startup")
    async def startup_event():
        """Initialize minimal components on startup - Redis will be lazily initialized when needed."""
        global _rate_limiter
        logger.info("Rate limiter startup sequence initiated - using lazy Redis initialization.")
        
        # Always ensure a default rate limiter is set immediately
        _rate_limiter = RateLimiter(InMemoryRateLimitStrategy())
        logger.info("Default in-memory rate limiter initialized. Redis will be initialized lazily when first metered request is received.")
        
        # **OPTIMIZATION 5: Start telemetry reporter but make it conditional**
        async def telemetry_reporter():
            middleware_instance = RateLimitMiddleware(app)
            await middleware_instance._start_telemetry_reporter()
        
        # Start the conditional telemetry reporter
        app.state.telemetry_task = asyncio.create_task(telemetry_reporter())
        logger.info("Conditional telemetry reporter started (will only report when Redis is active).")

    @app.on_event("shutdown")
    async def shutdown_event():
        """Cleanly close Redis, Convex connections, and telemetry reporter on application shutdown."""
        logger.info("Rate limiter shutdown sequence initiated.")
        
        # Cancel telemetry task if it exists
        if hasattr(app.state, 'telemetry_task'):
            try:
                app.state.telemetry_task.cancel()
                await asyncio.wait_for(app.state.telemetry_task, timeout=2.0)
                logger.info("Telemetry reporter shut down successfully.")
            except asyncio.CancelledError:
                pass
            except asyncio.TimeoutError:
                logger.warning("Timeout while waiting for telemetry reporter to shut down.")
            except Exception as e:
                logger.error(f"Error shutting down telemetry reporter: {e}")
        
        # Signal batch sync worker to shut down (if it was started)
        batch_shutdown_event.set()
        if batch_worker_task:
            try:
                await asyncio.wait_for(batch_worker_task, timeout=5.0)
                logger.info("Batch sync worker shut down successfully.")
            except asyncio.TimeoutError:
                logger.warning("Timeout while shutting down batch sync worker.")
            except Exception as e:
                logger.error(f"Error shutting down batch sync worker: {e}")
                
        # Close Redis client if it exists
        try:
            from app.rate_limiter.redis_client import close_redis_client
            await asyncio.wait_for(close_redis_client(), timeout=3.0)
            logger.info("Redis client closed successfully.")
        except asyncio.TimeoutError:
            logger.warning("Timeout while closing Redis client during shutdown.")
        except Exception as e:
            logger.error(f"Error closing Redis client: {e}")
            
        logger.info("Rate limiter shutdown complete.")
