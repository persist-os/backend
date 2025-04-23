import os
import logging
from typing import Optional, Dict, Any
import json
import time
from datetime import datetime # Added: Used in _log_violation_to_storage
import redis.asyncio as redis # Added: Used in ProductionRateLimitMiddleware.__init__ type hint

from fastapi import FastAPI, Request, Response, HTTPException, status
from fastapi.responses import JSONResponse # Added: Used in dispatch
from starlette.middleware.base import BaseHTTPMiddleware
# Removed jwt and PyJWTError imports

from .core import RateLimiter, RateLimitMiddleware, create_rate_limiter # Added RateLimiter: Used in ProductionRateLimitMiddleware.__init__ type hint
from .redis_client import get_redis_client
# Import the combined authentication helper
from .auth_helpers import authenticate_request

logger = logging.getLogger("rate_limiter")

# Define the ProductionRateLimitMiddleware class first so it's in scope for configure_rate_limiter
class ProductionRateLimitMiddleware(RateLimitMiddleware):
    """
    Production-ready middleware combining Authentication and Rate Limiting.
    Features:
    - User ID extraction from API Key (x-api-key) or JWT (Authorization: Bearer).
    - Authentication check for non-public paths.
    - Rate limiting based on the extracted user ID or fallback to IP address.
    - Violation logging to Redis.
    - Configurable exemptions for specific users or roles (via overriding methods).
    """
    def __init__(self, app, rate_limiter: RateLimiter, redis_client: Optional[redis.Redis]):
        super().__init__(app, rate_limiter)
        # Store redis client specifically for logging violations
        self.redis_client = redis_client

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip processing for public paths (like /docs, /health)
        # Uses _is_public_path defined in the base RateLimitMiddleware (core.py)
        if self._is_public_path(request.url.path):
            logger.debug(f"Skipping auth/rate limit for public path: {request.url.path}")
            return await call_next(request)
            
        # Log all API requests - helps with debugging
        if request.url.path.startswith('/api/'):
            logger.debug(f"Processing API request: {request.method} {request.url.path}")

        # --- Authentication and User ID Extraction ---
        user_id = await self._get_user_id(request)

        # If authentication failed or was missing for a protected route, deny access
        if not user_id:
            logger.warning(f"Authentication failed or missing for protected path: {request.url.path}")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "error": "Authentication required",
                    "detail": "Valid API key or Bearer token is required for this endpoint."
                },
                # Indicate required auth methods
                headers={"WWW-Authenticate": "Bearer error=\"invalid_token\", Bearer error=\"invalid_request\""} 
            )
        
        # Store the validated user_id in request state for potential use in endpoints
        request.state.user_id = user_id
        logger.debug(f"Authenticated request for user: {user_id}, path: {request.url.path}")

        # --- Rate Limiting ---
        # Now that we have a valid user_id (could be api_key:<id>, user:<id>, or ip:<ip>)
        is_allowed, retry_after, remaining = await self.rate_limiter.check_rate_limit(
            user_id, request.url.path
        )

        if not is_allowed:
            # Log the violation
            violation_data = {
                "user_id": user_id,
                "path": request.url.path,
                "timestamp": datetime.utcnow().isoformat(),
                "retry_after": retry_after
            }
            await self._log_violation_to_storage(violation_data)
            logger.warning(f"Rate limit exceeded for user: {user_id}, path: {request.url.path}")

            # Return 429 Too Many Requests
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": f"Rate limit exceeded. Try again in {retry_after} seconds."
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(self.rate_limiter.requests_per_window),
                    "X-RateLimit-Remaining": "0",
                    # Estimate reset time based on when the window likely clears
                    "X-RateLimit-Reset": str(int(time.time()) + retry_after) 
                }
            )

        # --- Process Request and Add Headers ---
        # If allowed, proceed with the request
        response = await call_next(request)

        # Add rate limit headers to the successful response
        response.headers["X-RateLimit-Limit"] = str(self.rate_limiter.requests_per_window)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        # Calculate approximate time when the window resets fully
        # Note: This is an estimate; the actual reset depends on the sliding window
        reset_time_estimate = int(time.time() + self.rate_limiter.window_minutes * 60)
        response.headers["X-RateLimit-Reset"] = str(reset_time_estimate)

        return response

    async def _log_violation_to_storage(self, violation_data: Dict[str, Any]) -> None:
        """
        Store rate limit violation details in Redis.
        
        Args:
            violation_data: Dictionary with violation details.
        """
        if not self.redis_client:
            logger.warning(f"Redis client not available. Skipping violation storage for user: {violation_data.get('user_id')}")
            return
        try:
            log_key = "rate_limit_violations"
            violation_json = json.dumps(violation_data)
            # Add to the head of the list
            await self.redis_client.lpush(log_key, violation_json)
            # Keep only the most recent 1000 violations
            await self.redis_client.ltrim(log_key, 0, 999)
            logger.debug(f"Stored rate limit violation in Redis for user: {violation_data.get('user_id')}")
        except Exception as e:
            # Log error but don't fail the request
            logger.error(f"Failed to store rate limit violation in Redis: {str(e)}", exc_info=True)
            
    async def _get_user_id(self, request: Request) -> Optional[str]:
        """
        Extracts User ID for rate limiting using the authenticate_request helper.
        This centralizes the logic for API Key, JWT, and IP fallback.
        
        Args:
            request: FastAPI request object.
        
        Returns:
            Optional[str]: A prefixed identifier (e.g., 'api_key:<id>', 'user:<id>', 'ip:<ip>') 
                           or None if authentication failed or identifier couldn't be determined.
        """
        try:
            # --- Call Combined Authentication Helper --- 
            # This handles API Key, JWT, and IP fallback logic
            identifier, _ = await authenticate_request(request)
            # The second return value (api_key_data) is ignored here, 
            # as we only need the final identifier for rate limiting.
            
            # If authenticate_request returns None, it means authentication failed 
            # (e.g., invalid key/token) or IP couldn't be determined.
            if not identifier:
                logger.warning("Authentication failed or identifier could not be determined.")
                # Returning None here will trigger the 401 Unauthorized response in the dispatch method
                return None
            
            logger.debug(f"Using identifier for rate limiting: {identifier}")
            return identifier
            
        except Exception as e:
            # Catch-all for unexpected errors during ID extraction
            logger.error(f"Unexpected error extracting user ID: {str(e)}", exc_info=True)
            return None # Fail securely
            
    def _is_test_route(self, path: str) -> bool:
        """Check if the path is a test/development route allowing alternative auth methods."""
        # Keep this for potential testing overrides, but ensure it's not exploitable in production.
        return False


def configure_rate_limiter(app: FastAPI) -> None:
    """
    Configure the rate limiter middleware structure for the FastAPI application.
    This must be called during application creation, before the app is started.
    
    Args:
        app: FastAPI application instance
    """
    from .core import RateLimiter, InMemoryRateLimitStrategy
    
    # Initially set up with a dummy in-memory rate limiter that will be replaced at startup
    # Create a simple in-memory rate limiter directly (not using async create_rate_limiter)
    strategy = InMemoryRateLimitStrategy()
    dummy_rate_limiter = RateLimiter(strategy)
    
    # Add the middleware with the initial dummy rate limiter
    app.add_middleware(ProductionRateLimitMiddleware, 
                       rate_limiter=dummy_rate_limiter, 
                       redis_client=None)
    
    # Register Redis close handler for app shutdown
    @app.on_event("shutdown")
    async def shutdown_redis():
        # Close Redis connections
        from app.rate_limiter.redis_client import close_redis_client
        await close_redis_client()
        logger.info("Rate limiter connections closed during shutdown")
    
    # Real initialization happens during startup
    @app.on_event("startup")
    async def initialize_rate_limiter():
        # Get configuration from environment variables, or use defaults
        requests_per_window = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
        window_minutes = int(os.getenv("RATE_LIMIT_WINDOW_MINUTES", "15"))
        
        # Log configuration
        logger.info(f"Initializing rate limiter: {requests_per_window} requests per {window_minutes} minutes")
        
        # Connect to Redis if available
        redis_client = await get_redis_client()
        if redis_client:
            logger.info("Using Redis for distributed rate limiting")
        else:
            logger.warning("Redis unavailable, falling back to in-memory rate limiting")
            
        # Create the real rate limiter instance with the connected Redis client
        real_rate_limiter = await create_rate_limiter(redis_client)
        
        # Update the middleware with the real rate limiter
        # This is a bit of a hack but works because we're targeting the first instance of our middleware class
        for middleware in app.user_middleware:
            if hasattr(middleware, 'cls') and middleware.cls == ProductionRateLimitMiddleware:
                # Get the instance from middleware
                if hasattr(middleware, 'app'):
                    # Find our middleware in the middleware stack
                    current_app = middleware.app
                    while hasattr(current_app, 'app'):
                        if isinstance(current_app, ProductionRateLimitMiddleware):
                            # Update the rate limiter and redis client
                            current_app.rate_limiter = real_rate_limiter
                            current_app.redis_client = redis_client
                            logger.info("Rate limiter middleware updated with real implementation")
                            break
                        current_app = current_app.app
                break
        
        logger.info("Rate limiter initialization complete")
    
    logger.info("Combined authentication and rate limiting middleware configured.")
