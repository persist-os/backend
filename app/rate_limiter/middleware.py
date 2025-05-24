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

logger = logging.getLogger("rate_limiter")

# Global telemetry counter for reporting usage
request_counters = {"total": 0, "allowed": 0, "blocked": 0, "errors": 0, "auth_failures": 0}

# Global rate limiter instance - initialized with default in-memory
_rate_limiter: Optional[RateLimiter] = None
_redis_client: Optional[redis.Redis] = None

# Constants
REDIS_SHORT_TIMEOUT = 2.0  # Short timeout for Redis operations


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
        # Note: Rate limiter and Redis client will be initialized during startup
        # We don't set them here as they may not be available yet
        asyncio.create_task(self._start_telemetry_reporter())

    async def dispatch(self, request: Request, call_next) -> Response:
        # Store request on self for _is_public_path to access
        self.request = request
        
        # Use the globally configured rate limiter, which will be set during startup
        current_rate_limiter = _rate_limiter
        if not current_rate_limiter:
            # This will happen until startup is complete
            logger.debug("Rate limiter not initialized yet. Allowing request.")
            return await call_next(request)

        path = request.url.path
        method = request.method

        if self._is_public_path(path):
            logger.debug(f"Skipping rate limit for public path: {method} {path}")
            # For OPTIONS requests, add CORS headers
            if method == "OPTIONS":
                response = Response(status_code=204)
                response.headers["Access-Control-Allow-Origin"] = "*"
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
                return response
            return await call_next(request)

        request_counters["total"] += 1
        user_id = None
        try:
            # Extract user ID using the auth service
            # The auth_service.authenticate_request internally:
            # 1. Gets API key from request header
            # 2. Hashes the API key
            # 3. Looks up the hashed key in Convex
            # 4. Retrieves the associated user_id
            # This ensures we rate limit by user identity, not by API key
            user_id = await auth_service.authenticate_request(request)
            if not user_id:
                raise ValueError("Authentication service returned None user ID.")
            logger.debug(f"Authenticated user ID: {user_id} for {method} {path}")
        except Exception as auth_error:
            logger.warning(f"Authentication failed for {method} {path}: {auth_error}")
            request_counters["auth_failures"] += 1
            # Let the auth dependency handle the response ideally, but provide fallback
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": "Authentication required", "detail": str(auth_error) or "Valid API key or token required.", "path": path},
                headers={"WWW-Authenticate": "Bearer error=\"invalid_token\""}
            )

        # Attach user_id to request state for potential use in route handlers
        request.state.user_id = user_id

        # Get current date in YYYYMMDD format for daily rate limiting
        today_date = datetime.utcnow().strftime("%Y%m%d")
        
        # Use user_id and date for rate limiting to enforce daily user limits
        # Format: ratelimit:{user_id}:{date}
        rate_limit_key = f"{user_id}:{today_date}"

        # Unified usage tracking: rate limit, Stripe billing (non-blocking), all via Redis
        is_allowed, retry_after, remaining = await track_usage(user_id, path)

        if not is_allowed:
            request_counters["blocked"] += 1
            await self._log_violation_to_redis(user_id, path, retry_after)
            logger.warning(f"Rate limit blocked for user {user_id}, path: {method} {path}. Retry after: {retry_after}s")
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

        # Request allowed
        request_counters["allowed"] += 1
        logger.debug(f"Rate limit allowed for user {user_id}, path: {method} {path}. Remaining: {remaining}")
        response = await call_next(request)
        response.headers.update({
            "X-RateLimit-Limit": str(current_rate_limiter.requests_per_window),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(int(time.time() + current_rate_limiter.window_minutes * 60))
        })
        return response

    def _is_public_path(self, path: str) -> bool:
        """Checks if the path is considered public (no auth/rate limiting needed)."""
        # Allow all OPTIONS requests for CORS preflight
        if hasattr(self, 'request') and self.request.method == "OPTIONS":
            return True
            
        # Updated list of common public paths
        public_prefixes = [
            "/docs",
            "/redoc",
            "/favicon.ico",
            "/openapi.json",
            "/static",
            "/health",
            "/instagram/auth-url",
            "/instagram/full-profile-collect",
            "/instagram/oauth/callback",
            "/youtube/oauth/callback",
            "/youtube/full-profile-collect",
            "/gmail/full-profile-collect",
            "/gmail/oauth/callback",
            "/api/v1/subscription/webhook",
        ]

        # Allow API key creation without authentication
        if path == "/api-keys" or path == "/api/v1/api-keys" or path == "/api/v1/api-keys/":
            logger.debug(f"Allowing API key creation endpoint: {path}")
            return True

        # --- CUSTOM BYPASS ROUTES ---
        gmail_bypass_routes = [
            "/gmail/messages",
            "/gmail/send",
            "/gmail/message/",  # for /gmail/message/{message_id}
            "/gmail/labels",
            "/gmail/test",
            "/api/v1/gmail/messages",
            "/api/v1/gmail/send",
            "/api/v1/gmail/message/",  # for /api/v1/gmail/message/{message_id}
            "/api/v1/gmail/labels",
            "/api/v1/gmail/test",
        ]
        # Exact match or prefix match for routes with path params
        for bypass in gmail_bypass_routes:
            if path == bypass or path.startswith(bypass):
                logger.debug(f"Bypassing auth/rate limit for: {path}")
                return True

        return path == "/" or any(path.startswith(prefix) for prefix in public_prefixes)

    async def _start_telemetry_reporter(self):
        """Background task to report telemetry data periodically."""
        while True:
            await asyncio.sleep(60) # Report every 60 seconds
            try:
                # Log telemetry data (could also send to monitoring system)
                logger.info(f"Rate Limit Telemetry (last 60s): {request_counters}")
                # Optionally reset counters here if reporting interval totals
                # for key in request_counters: request_counters[key] = 0
            except Exception as e:
                logger.error(f"Telemetry reporting error: {e}")
                # Avoid tight loop on error
                await asyncio.sleep(60)

    async def _log_violation_to_redis(self, user_id: str, path: str, retry_after: int):
        """Logs rate limit violation details to Redis if available."""
        # Use the globally stored Redis client
        if not _redis_client:
            logger.debug("Redis client not available, skipping violation logging to Redis.")
            return

        violation_data = {
            "user_id": user_id,
            "path": path,
            "timestamp_utc": datetime.utcnow().isoformat(),
            "retry_after_seconds": retry_after
        }
        log_key = "rate_limit_violations"
        max_log_entries = 1000 # Keep the last 1000 violations

        async def _store(redis_client):
            try:
                # LPUSH adds to the head, LTRIM keeps the newest entries
                await redis_client.lpush(log_key, json.dumps(violation_data))
                await redis_client.ltrim(log_key, 0, max_log_entries - 1)
                logger.debug(f"Logged rate limit violation to Redis list '{log_key}' for user {user_id}")
                return True
            except Exception as e:
                logger.warning(f"Error in Redis violation logging operation: {str(e)}")
                return False

        try:
            # Use the retry utility with timeout for potential transient Redis issues
            store_task = execute_with_retry(_store, _redis_client, max_retries=1)
            await asyncio.wait_for(store_task, timeout=REDIS_SHORT_TIMEOUT)
        except asyncio.TimeoutError:
            logger.warning(f"Timeout logging rate limit violation to Redis for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to log rate limit violation to Redis for user {user_id}: {e}")

# --- Unified usage tracking function ---
from app.subscription.usage.stripe_usage import report_usage
from app.rate_limiter.batch_sync import batch_sync_worker

async def track_usage(user_id: str, route: str, meter_name: str = "api_requests"):
    """
    Unified rate limit + billing tracker. Increments Redis, triggers Stripe usage (non-blocking), returns (is_allowed, retry_after, remaining).
    """
    global _rate_limiter
    # Use the current date for daily rate limiting
    today_date = datetime.utcnow().strftime("%Y%m%d")
    rate_limit_key = f"{user_id}:{today_date}"
    # 1. Check/increment rate limit in Redis
    is_allowed, retry_after, remaining = await _rate_limiter.check_rate_limit(rate_limit_key, route)
    # 2. Fire-and-forget Stripe usage reporting if allowed
    if is_allowed:
        try:
            asyncio.create_task(report_usage(user_id, meter_name, 1))
        except Exception as e:
            logger.error(f"Stripe usage reporting error (non-blocking): {e}")
    return is_allowed, retry_after, remaining


def configure_rate_limiter(app: FastAPI):
    """Configures rate limiting middleware and initializes resources on startup/shutdown."""
    global _redis_client
    from app.rate_limiter.batch_sync import batch_sync_worker
    import asyncio
    # Add the middleware BEFORE the startup event
    app.add_middleware(RateLimitMiddleware)
    logger.info("Rate limiter middleware added successfully.")

    # Batch sync shutdown event
    batch_shutdown_event = asyncio.Event()
    batch_worker_task = None

    @app.on_event("startup")
    async def startup_event():
        """Initialize Redis client and rate limiter strategy on application startup."""
        global _rate_limiter, _redis_client
        logger.info("Rate limiter startup sequence initiated.")
        # Always ensure a default rate limiter is set immediately
        _rate_limiter = RateLimiter(InMemoryRateLimitStrategy())
        logger.info("Default in-memory rate limiter initialized as fallback.")
        try:
            # Attempt to get Redis client with timeout
            try:
                redis_client_task = get_redis_client()
                _redis_client = await asyncio.wait_for(redis_client_task, timeout=5.0)
                if _redis_client:
                    # Create the Redis-based rate limiter 
                    redis_rate_limiter = await create_rate_limiter(_redis_client)
                    # Only replace the default if Redis connection succeeded
                    _rate_limiter = redis_rate_limiter
                    logger.info("Redis-based rate limiter initialized successfully.")
                    # Start batch sync worker for Redis ➜ Convex
                    nonlocal batch_worker_task
                    batch_worker_task = asyncio.create_task(batch_sync_worker(_redis_client, batch_shutdown_event))
                    logger.info("Batch sync worker started.")
                else:
                    logger.warning("Redis client not available. Using default in-memory rate limiter.")
            except asyncio.TimeoutError:
                logger.error("Timeout connecting to Redis during startup. Using default in-memory rate limiter.")
            except Exception as redis_error:
                logger.error(f"Redis connection failed during startup: {redis_error}. Using default in-memory rate limiter.")
        except Exception as e:
            logger.error(f"Error during rate limiter startup: {e}. Using default in-memory rate limiter.")

    @app.on_event("shutdown")
    async def shutdown_event():
        """Cleanly close Redis and Convex connections on application shutdown."""
        logger.info("Rate limiter shutdown sequence initiated.")
        # Signal batch sync worker to shut down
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

    """Configures rate limiting middleware and initializes resources on startup/shutdown."""
    
    # Add the middleware BEFORE the startup event
    app.add_middleware(RateLimitMiddleware)
    logger.info("Rate limiter middleware added successfully.")

    @app.on_event("startup")
    async def startup_event():
        """Initialize Redis client and rate limiter strategy on application startup."""
        global _rate_limiter, _redis_client
        logger.info("Rate limiter startup sequence initiated.")
        
        # Always ensure a default rate limiter is set immediately
        _rate_limiter = RateLimiter(InMemoryRateLimitStrategy())
        logger.info("Default in-memory rate limiter initialized as fallback.")
        
        try:
            # Attempt to get Redis client with timeout
            try:
                redis_client_task = get_redis_client()
                _redis_client = await asyncio.wait_for(redis_client_task, timeout=5.0)
                
                if _redis_client:
                    # Create the Redis-based rate limiter 
                    redis_rate_limiter = await create_rate_limiter(_redis_client)
                    # Only replace the default if Redis connection succeeded
                    _rate_limiter = redis_rate_limiter
                    logger.info("Redis-based rate limiter initialized successfully.")
                else:
                    logger.warning("Redis client not available. Using default in-memory rate limiter.")
            except asyncio.TimeoutError:
                logger.error("Timeout connecting to Redis during startup. Using default in-memory rate limiter.")
            except Exception as redis_error:
                logger.error(f"Redis connection failed during startup: {redis_error}. Using default in-memory rate limiter.")
                
        except Exception as e:
            logger.error(f"Error during rate limiter startup: {e}. Using default in-memory rate limiter.")

    @app.on_event("shutdown")
    async def shutdown_event():
        """Cleanly close Redis and Convex connections on application shutdown."""
        logger.info("Rate limiter shutdown sequence initiated.")
        
        # Close Redis client if it exists
        try:
            from app.rate_limiter.redis_client import close_redis_client
            await asyncio.wait_for(close_redis_client(), timeout=3.0)
            logger.info("Redis client closed successfully.")
        except asyncio.TimeoutError:
            logger.warning("Timeout while closing Redis client during shutdown.")
        except Exception as e:
            logger.error(f"Error closing Redis client: {e}")
            
        # Close Convex HTTP client if using ConvexRateLimitStrategy
        if _rate_limiter and hasattr(_rate_limiter.strategy, "cleanup"):
            try:
                logger.info("Closing Convex rate limiter HTTP client...")
                await asyncio.wait_for(_rate_limiter.strategy.cleanup(), timeout=3.0)
                logger.info("Convex HTTP client closed successfully.")
            except asyncio.TimeoutError:
                logger.warning("Timeout while closing Convex HTTP client during shutdown.")
            except Exception as e:
                logger.error(f"Error closing Convex HTTP client: {e}")
        
        logger.info("Rate limiter shutdown complete.")
