import os
import time
import json
import asyncio
import logging
from datetime import datetime
from typing import Optional, Dict, Any, Tuple

import redis.asyncio as redis
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .core import RateLimiter, create_rate_limiter, InMemoryRateLimitStrategy
from .redis_client import get_redis_client, execute_with_retry
from .auth_helpers import authenticate_request, _get_client_ip

logger = logging.getLogger("rate_limiter")

# Global telemetry counter for reporting usage
request_counters = {"total": 0, "allowed": 0, "blocked": 0, "errors": 0, "auth_failures": 0}

# Global rate limiter instance that will be updated during startup
_rate_limiter = RateLimiter(InMemoryRateLimitStrategy())
_redis_client = None

class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Middleware for authenticating requests and enforcing per-user or per-IP rate limits.
    Integrates with Redis for distributed rate limiting and provides circuit breaker fallback.
    """
    def __init__(self, app: FastAPI, rate_limiter: RateLimiter, redis_client: Optional[redis.Redis] = None):
        super().__init__(app)
        self.rate_limiter = rate_limiter
        self.redis_client = redis_client
        self._auth_circuit_open = False
        self._last_auth_failure = 0
        self._auth_failure_count = 0
        self._auth_circuit_reset_time = 30  # seconds
        self._auth_failure_threshold = 5
        asyncio.create_task(self._start_telemetry())

    async def dispatch(self, request: Request, call_next) -> Response:
        global _redis_client
        if self._is_public_path(request.url.path):
            return await call_next(request)

        request_counters["total"] += 1
        user_id = await self._get_user_id_with_fallback(request)

        if not user_id:
            request_counters["auth_failures"] += 1
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": "Authentication required", "detail": "Valid API key or token is required."},
                headers={"WWW-Authenticate": "Bearer error=\"invalid_token\""}
            )

        request.state.user_id = user_id

        try:
            is_allowed, retry_after, remaining = await self.rate_limiter.check_rate_limit(user_id, request.url.path)
        except Exception as e:
            logger.error(f"Rate limiter error: {e}")
            request_counters["errors"] += 1
            is_allowed, retry_after, remaining = True, 0, 0

        if not is_allowed:
            request_counters["blocked"] += 1
            await self._log_violation(user_id, request.url.path, retry_after)
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"error": f"Rate limit exceeded. Try again in {retry_after} seconds."},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(self.rate_limiter.requests_per_window),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time()) + retry_after)
                }
            )

        request_counters["allowed"] += 1
        response = await call_next(request)
        response.headers.update({
            "X-RateLimit-Limit": str(self.rate_limiter.requests_per_window),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(int(time.time() + self.rate_limiter.window_minutes * 60))
        })
        return response

    async def _get_user_id_with_fallback(self, request: Request) -> Optional[str]:
        now = time.time()
        if self._auth_circuit_open:
            if now - self._last_auth_failure > self._auth_circuit_reset_time:
                self._auth_circuit_open = False
                self._auth_failure_count = 0
            else:
                return self._fallback_to_ip(request)

        try:
            return await self._extract_user_id(request)
        except Exception as e:
            self._auth_failure_count += 1
            self._last_auth_failure = now
            logger.error(f"Auth error: {e}")
            if self._auth_failure_count >= self._auth_failure_threshold:
                self._auth_circuit_open = True
            return self._fallback_to_ip(request)

    async def _extract_user_id(self, request: Request) -> Optional[str]:
        try:
            identifier, _ = await authenticate_request(request)
            return identifier if identifier else None
        except Exception as e:
            logger.error(f"Failed to extract user ID: {e}", exc_info=True)
            return None

    def _fallback_to_ip(self, request: Request) -> Optional[str]:
        try:
            ip = _get_client_ip(request)
            return f"ip:{ip}" if ip and ip != "unknown" else None
        except Exception as e:
            logger.error(f"Fallback IP error: {e}")
            return None

    async def _log_violation(self, user_id: str, path: str, retry_after: int):
        global _redis_client
        if not _redis_client:
            return
        data = {
            "user_id": user_id,
            "path": path,
            "timestamp": datetime.utcnow().isoformat(),
            "retry_after": retry_after
        }
        async def _store(redis_client):
            await redis_client.lpush("rate_limit_violations", json.dumps(data))
            await redis_client.ltrim("rate_limit_violations", 0, 999)
        await execute_with_retry(_store, _redis_client)

    def _is_public_path(self, path: str) -> bool:
        return path.startswith("/docs") or path == "/health"

    async def _start_telemetry(self):
        """Report telemetry data periodically"""
        while True:
            try:
                await asyncio.sleep(60)
                logger.info(f"Rate Limit Telemetry: {request_counters}")
            except Exception as e:
                logger.error(f"Telemetry error: {e}")
                await asyncio.sleep(60)  # Still sleep on error

def configure_rate_limiter(app: FastAPI):
    """Configure the rate limiter middleware for the application"""
    # Add middleware with the global limiter
    app.add_middleware(
        RateLimitMiddleware, 
        rate_limiter=_rate_limiter, 
        redis_client=None
    )
    
    @app.on_event("startup")
    async def startup():
        """Initialize the rate limiter with Redis on startup"""
        global _rate_limiter, _redis_client
        try:
            _redis_client = await get_redis_client()
            if _redis_client:
                real_limiter = await create_rate_limiter(_redis_client)
                # Update the global rate limiter's strategy
                _rate_limiter.strategy = real_limiter.strategy
                logger.info("Rate limiter initialized with Redis")
            else:
                logger.warning("Redis unavailable, using in-memory rate limiting")
        except Exception as e:
            logger.error(f"Error initializing rate limiter: {e}")
    
    @app.on_event("shutdown")
    async def shutdown():
        """Close Redis connections on shutdown"""
        from app.rate_limiter.redis_client import close_redis_client
        await close_redis_client()
        logger.info("Rate limiter shutdown complete.")
