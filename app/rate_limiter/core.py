import time
import logging
import json
from typing import Dict, Optional, Tuple, Union, Any
from datetime import datetime, timedelta
import os
import redis.asyncio as redis
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

# Configure logger
logger = logging.getLogger("rate_limiter")

class RateLimitStrategy:
    """Base strategy for rate limiting implementations"""
    async def check_rate_limit(self, user_id: str, route: str) -> Tuple[bool, int]:
        """Check if a user has exceeded their rate limit
        
        Args:
            user_id: The user's unique identifier
            route: The API route being accessed
            
        Returns:
            Tuple[bool, int]: (is_allowed, retry_after_seconds)
        """
        raise NotImplementedError()
        
    async def get_remaining(self, user_id: str) -> int:
        """Get remaining requests for a user
        
        Args:
            user_id: The user's unique identifier
            
        Returns:
            int: Number of remaining requests
        """
        raise NotImplementedError()

class InMemoryRateLimitStrategy(RateLimitStrategy):
    """In-memory implementation of rate limiting using a sliding window"""
    def __init__(self, requests_per_window: int = 100, window_minutes: int = 15):
        self.requests_per_window = requests_per_window
        self.window_seconds = window_minutes * 60
        # Dict to store user request timestamps: {user_id: [timestamp1, timestamp2, ...]}
        self.request_log: Dict[str, list] = {}
        
    async def check_rate_limit(self, user_id: str, route: str) -> Tuple[bool, int]:
        current_time = time.time()
        window_start_time = current_time - self.window_seconds
        
        # Initialize user's request log if not exists
        if user_id not in self.request_log:
            self.request_log[user_id] = []
            
        # Remove timestamps outside the current window
        self.request_log[user_id] = [t for t in self.request_log[user_id] if t > window_start_time]
        
        # Check if user has exceeded their limit
        if len(self.request_log[user_id]) >= self.requests_per_window:
            # Calculate retry-after in seconds
            oldest_timestamp = min(self.request_log[user_id])
            retry_after = int(oldest_timestamp + self.window_seconds - current_time) + 1
            return False, retry_after
        
        # Add current request timestamp to log
        self.request_log[user_id].append(current_time)
        return True, 0
    
    async def get_remaining(self, user_id: str) -> int:
        if user_id not in self.request_log:
            return self.requests_per_window
            
        current_time = time.time()
        window_start_time = current_time - self.window_seconds
        # Count requests in current window
        valid_requests = [t for t in self.request_log[user_id] if t > window_start_time]
        return max(0, self.requests_per_window - len(valid_requests))

class RedisRateLimitStrategy(RateLimitStrategy):
    """Redis-based implementation of rate limiting using a sliding window"""
    def __init__(self, redis_client: redis.Redis, requests_per_window: int = 100, window_minutes: int = 15):
        self.redis = redis_client
        self.requests_per_window = requests_per_window
        self.window_seconds = window_minutes * 60
    
    async def check_rate_limit(self, user_id: str, route: str) -> Tuple[bool, int]:
        # Use Redis sorted set to store timestamps of user requests
        # The user_id may contain api_key information if it was passed
        key = f"ratelimit:{user_id}"
        now = time.time()
        window_start = now - self.window_seconds
        
        # Multi-operation atomic transaction
        tr = self.redis.pipeline()
        
        # Remove expired timestamps (outside current window)
        await tr.zremrangebyscore(key, 0, window_start)
        
        # Count number of requests in current window
        await tr.zcard(key)
        
        # Get the oldest timestamp if any exist
        await tr.zrange(key, 0, 0, withscores=True)
        
        # Add current request timestamp
        await tr.zadd(key, {str(now): now})
        
        # Set expiry on the sorted set
        await tr.expire(key, self.window_seconds)
        
        # Execute pipeline
        _, current_count, oldest, _ = await tr.execute()
        
        # Check if rate limit exceeded
        if current_count >= self.requests_per_window:
            # Calculate retry-after in seconds
            retry_after = int(self.window_seconds - (now - oldest[0][1])) if oldest else self.window_seconds
            return False, retry_after + 1
        
        return True, 0
    
    async def get_remaining(self, user_id: str) -> int:
        key = f"ratelimit:{user_id}"
        now = time.time()
        window_start = now - self.window_seconds
        
        # Remove expired timestamps and count remaining
        await self.redis.zremrangebyscore(key, 0, window_start)
        count = await self.redis.zcard(key)
        
        return max(0, self.requests_per_window - count)

class RateLimiter:
    """Main rate limiter class that handles checking limits and logging violations"""
    def __init__(self, 
                 strategy: RateLimitStrategy, 
                 requests_per_window: int = 100, 
                 window_minutes: int = 15):
        self.strategy = strategy
        self.requests_per_window = requests_per_window
        self.window_minutes = window_minutes
        self.redis_client = None
        
        # If strategy is Redis-based, store the client for logging
        if isinstance(strategy, RedisRateLimitStrategy):
            self.redis_client = strategy.redis
    
    async def check_rate_limit(self, user_id: str, route: str) -> Tuple[bool, int, int]:
        """Check if a request should be rate limited
        
        Args:
            user_id: The user's unique identifier
            route: The API route being accessed
            
        Returns:
            Tuple[bool, int, int]: (is_allowed, retry_after_seconds, remaining_requests)
        """
        # Check if user has exceeded rate limit
        is_allowed, retry_after = await self.strategy.check_rate_limit(user_id, route)
        remaining = await self.strategy.get_remaining(user_id)
        
        # Violation logging is handled by the middleware
        return is_allowed, retry_after, remaining

class RateLimitMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware for user-based rate limiting"""
    def __init__(self, app, rate_limiter: RateLimiter):
        super().__init__(app)
        self.rate_limiter = rate_limiter
        
    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip rate limiting for certain paths
        if self._should_skip_path(request.url.path):
            return await call_next(request)
        
        # Extract user ID from request
        user_id = await self._get_user_id(request)
        
        # If no valid user ID found and this is not a public path,
        # return 401 Unauthorized
        if not user_id and not self._is_public_path(request.url.path):
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=401,
                content={
                    "error": "Authentication required",
                    "detail": "Valid authentication is required for this endpoint"
                },
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        # For public paths or paths with valid user ID, proceed with rate limiting
        if user_id:
            # Check rate limit
            is_allowed, retry_after, remaining = await self.rate_limiter.check_rate_limit(
                user_id, request.url.path
            )
        
        if not is_allowed:
            # Return 429 Too Many Requests
            from fastapi.responses import JSONResponse
            violation_data = {
                "user_id": user_id,
                "path": request.url.path,
                "timestamp": datetime.utcnow().isoformat(),
                "retry_after": retry_after
            }
            # Logging should be handled by the specific middleware implementation
            # (e.g., ProductionRateLimitMiddleware._log_violation_to_storage)
            # This base class does not log.
            
            return JSONResponse(
                status_code=429,
                content={
                    "error": f"Rate limit exceeded. Try again in {retry_after} seconds."
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(self.rate_limiter.requests_per_window),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time()) + retry_after)
                }
            )
        
        # Process the request
        response = await call_next(request)
        
        # Add rate limit headers to response if user_id exists
        if user_id:
            response.headers["X-RateLimit-Limit"] = str(self.rate_limiter.requests_per_window)
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            response.headers["X-RateLimit-Reset"] = str(int(time.time()) + self.rate_limiter.window_minutes * 60)
        
        return response
    
    async def _log_violation_to_storage(self, violation_data: Dict[str, Any]) -> None:
        """Store rate limit violation in persistent storage
        
        This is overridden in the ProductionRateLimitMiddleware class
        to store violations in Redis or other databases.
        
        Args:
            violation_data: Dictionary with violation details
        """
        # Base implementation does nothing. Override in subclasses.
        pass
    
    async def _get_user_id(self, request: Request) -> Optional[str]:
        """Extract user ID from request
        
        Extract user ID from request.
        
        NOTE: This base implementation is intended for development/testing ONLY.
        It defaults to using the client's IP address if no other identifier is found.
        Production environments should override this method with robust authentication logic.
        
        Args:
            request: FastAPI request object
            
        Returns:
            Optional[str]: User ID (e.g., 'ip_127.0.0.1') or None on error.
        """
        # This base implementation defaults to IP address for rate limiting.
        # Override in production middleware (like ProductionRateLimitMiddleware).
        try:
            forwarded_for = request.headers.get("X-Forwarded-For")
            if forwarded_for:
                client_ip = forwarded_for.split(",")[0].strip()
            else:
                client_ip = request.client.host if request.client else "unknown"
            return f"ip_{client_ip}"
        except Exception as e:
            logger.error(f"Error extracting user ID in base middleware: {str(e)}")
            return None
    
    def _should_skip_path(self, path: str) -> bool:
        """Check if rate limiting should be skipped for this path
        
        Args:
            path: The request path
            
        Returns:
            bool: True if rate limiting should be skipped
        """
        # Skip rate limiting for documentation and health check endpoints
        return self._is_public_path(path)
    
    def _is_public_path(self, path: str) -> bool:
        """Check if the path is public and doesn't require authentication
        
        Args:
            path: The request path
            
        Returns:
            bool: True if the path is public
        """
        # Public paths that don't need authentication - strictly limited
        public_paths = [
            "/docs", 
            "/redoc", 
            "/openapi.json", 
            "/health",
            "/static/",
            "/",  # Root endpoint
            "/instagram-callback"  # OAuth callback for Instagram
        ]
        
        # Explicitly ensure API paths require authentication
        if path.startswith("/api/v1/"):
            # Exception for specific public API endpoints that don't require authentication
            # These are needed to bootstrap authentication
            public_api_paths = [
                "/api/v1/auth/test-token/",  # For getting test tokens
                "/api/v1/auth/debug-auth",  # Debugging authentication
                "/api/v1/auth/doc",         # Documentation for auth
                "/api/v1/auth/schema"        # Schema for auth
            ]
            for prefix in public_api_paths:
                if path.startswith(prefix):
                    return True
            return False
        
        return any(path.startswith(prefix) for prefix in public_paths)

async def create_rate_limiter(redis_client: Optional[redis.Redis] = None) -> RateLimiter:

    """Factory function to create a RateLimiter instance
    
    Args:
        redis_client: Optional Redis client instance. If provided, use Redis implementation
                     otherwise fall back to in-memory implementation
                  
    Returns:
        RateLimiter: Configured rate limiter instance
    """
    # Get configuration from environment variables or use defaults
    requests_per_window = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
    window_minutes = int(os.getenv("RATE_LIMIT_WINDOW_MINUTES", "15"))
    
    try:
        if redis_client:
            # Use Redis-based implementation
            strategy = RedisRateLimitStrategy(redis_client, requests_per_window, window_minutes)
            logger.info(f"Using Redis-based rate limiting strategy: {requests_per_window} requests per {window_minutes} minutes")
        else:
            # Fall back to in-memory implementation
            strategy = InMemoryRateLimitStrategy(requests_per_window, window_minutes)
            logger.info(f"Using in-memory rate limiting strategy: {requests_per_window} requests per {window_minutes} minutes")
            
        return RateLimiter(strategy, requests_per_window, window_minutes)
    except Exception as e:
        # Fall back to in-memory implementation on Redis connection failure
        logger.warning(f"Failed to initialize Redis rate limiter: {str(e)}. Falling back to in-memory implementation")
        strategy = InMemoryRateLimitStrategy(requests_per_window, window_minutes)
        return RateLimiter(strategy, requests_per_window, window_minutes)
