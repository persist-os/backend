import asyncio
import os
import pytest
import pytest_asyncio
import time
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

from app.rate_limiter.core import (
    InMemoryRateLimitStrategy,
    RedisRateLimitStrategy,
    RateLimiter,
    RateLimitMiddleware
)
from app.rate_limiter.redis_client import get_redis_client

# Create a test app with rate limiting
async def create_test_app_with_redis(requests_per_window=5, window_minutes=1, include_test_endpoint=True):
    # Small window and limit for faster testing
    app = FastAPI()
    
    # Create a custom test middleware with overridden _get_user_id method
    class TestRateLimitMiddleware(RateLimitMiddleware):
        async def _get_user_id(self, request: Request):
            # In tests, we'll use a simple header to identify the user
            return request.headers.get("user_id")
    
    # Load environment variables for Redis connection
    load_dotenv()
    
    # Connect to Redis
    redis_client = await get_redis_client()
    
    if redis_client:
        # Create a Redis-based rate limiter
        print("Using Redis for rate limiting tests")
        strategy = RedisRateLimitStrategy(redis_client, requests_per_window, window_minutes)
    else:
        # Fall back to in-memory
        print("Redis unavailable, falling back to in-memory")
        strategy = InMemoryRateLimitStrategy(requests_per_window, window_minutes)
    
    rate_limiter = RateLimiter(strategy, requests_per_window, window_minutes)
    
    # Add middleware with our test implementation
    app.add_middleware(TestRateLimitMiddleware, rate_limiter=rate_limiter)
    
    if include_test_endpoint:
        # Test endpoint
        @app.get("/test")
        async def test_endpoint():
            return {"status": "success"}
    
    return app, rate_limiter

# Create a test app with rate limiting (in-memory version for backward compatibility)
def create_test_app(requests_per_window=5, window_minutes=1):
    # Small window and limit for faster testing
    app = FastAPI()
    
    # Create a custom test middleware with overridden _get_user_id method
    class TestRateLimitMiddleware(RateLimitMiddleware):
        async def _get_user_id(self, request: Request):
            # In tests, we'll use a simple header to identify the user
            return request.headers.get("user_id")
    
    # Create an in-memory rate limiter with test settings
    strategy = InMemoryRateLimitStrategy(requests_per_window, window_minutes)
    rate_limiter = RateLimiter(strategy, requests_per_window, window_minutes)
    
    # Add middleware with our test implementation
    app.add_middleware(TestRateLimitMiddleware, rate_limiter=rate_limiter)
    
    # Test endpoint
    @app.get("/test")
    async def test_endpoint():
        return {"status": "success"}
    
    return app

# Test basic rate limiting functionality
def test_rate_limit_basic():
    app = create_test_app(requests_per_window=5, window_minutes=1)
    
    # Make requests up to the limit (should all succeed)
    for i in range(5):
        # Create a fresh client for each request to ensure no shared state
        client = TestClient(app)
        response = client.get("/test", headers={"user_id": "test_user"})
        assert response.status_code == 200
        assert "X-RateLimit-Remaining" in response.headers
        
        # Check that remaining count is decreasing
        remaining = int(response.headers["X-RateLimit-Remaining"])
        assert remaining == 5 - (i + 1)
    
    # Next request should be rate limited
    client = TestClient(app)
    response = client.get("/test", headers={"user_id": "test_user"})
    assert response.status_code == 429
    assert "error" in response.json()
    assert "Try again in" in response.json()["error"]
    
    # Different user should not be rate limited
    client = TestClient(app)
    response = client.get("/test", headers={"user_id": "different_user"})
    assert response.status_code == 200

# Test rate limit window expiration
def test_rate_limit_window_reset():
    # Very short window for testing (2 seconds)
    app = create_test_app(requests_per_window=3, window_minutes=1/30)  # 2 second window
    
    # Use up the limit
    for _ in range(3):
        client = TestClient(app)
        client.get("/test", headers={"user_id": "test_user"})
    
    # Verify we're rate limited
    client = TestClient(app)
    response = client.get("/test", headers={"user_id": "test_user"})
    assert response.status_code == 429
    
    # Wait for window to reset
    time.sleep(2.1)
    
    # Should be allowed again
    client = TestClient(app)
    response = client.get("/test", headers={"user_id": "test_user"})
    assert response.status_code == 200

# Test Redis rate limiting functionality
@pytest.mark.asyncio
async def test_redis_rate_limiter():
    # Create test app with Redis-based rate limiting
    app, rate_limiter = await create_test_app_with_redis(requests_per_window=5, window_minutes=1)
    
    if not isinstance(rate_limiter.strategy, RedisRateLimitStrategy):
        pytest.skip("Redis is not available for testing")
        
    print("Testing with Redis-based rate limiter")
    
    # Create test client
    client = TestClient(app)
    
    # Clear any existing rate limit data for our test user
    if hasattr(rate_limiter.strategy, 'redis'):
        redis_client = rate_limiter.strategy.redis
        await redis_client.delete("ratelimit:redis_test_user")
    
    # Make requests up to the limit (should all succeed)
    for i in range(5):
        response = client.get("/test", headers={"user_id": "redis_test_user"})
        assert response.status_code == 200
        assert "X-RateLimit-Remaining" in response.headers
        remaining = int(response.headers["X-RateLimit-Remaining"])
        assert remaining == 5 - (i + 1)
    
    # Next request should be rate limited
    response = client.get("/test", headers={"user_id": "redis_test_user"})
    assert response.status_code == 429
    assert "error" in response.json()
    assert "Try again in" in response.json()["error"]
    
    # Different user should not be rate limited
    response = client.get("/test", headers={"user_id": "redis_different_user"})
    assert response.status_code == 200
    
    # Clean up Redis keys
    if hasattr(rate_limiter.strategy, 'redis'):
        redis_client = rate_limiter.strategy.redis
        await redis_client.delete("ratelimit:redis_test_user")
        await redis_client.delete("ratelimit:redis_different_user")

# Test burst limits by making concurrent requests
@pytest.mark.asyncio
async def test_rate_limit_burst():
    app = create_test_app(requests_per_window=5, window_minutes=1)
    
    async def make_request(user_id):
        # We need to create a new client for each request since TestClient is not thread-safe
        client = TestClient(app)
        return client.get("/test", headers={"user_id": user_id})
    
    # Make 10 concurrent requests for the same user
    user_id = "burst_test_user"
    tasks = [make_request(user_id) for _ in range(10)]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Count successful and rate-limited responses
    success_count = sum(1 for r in results if hasattr(r, 'status_code') and r.status_code == 200)
    rate_limited_count = sum(1 for r in results if hasattr(r, 'status_code') and r.status_code == 429)
    
    # We should have exactly our limit of successful requests
    assert success_count == 5
    assert rate_limited_count == 5

# Test skipped paths
def test_skip_paths():
    app = create_test_app(requests_per_window=3, window_minutes=1)
    
    # Add docs endpoint that should be skipped
    @app.get("/docs")
    async def docs():
        return {"docs": "content"}
    
    # Add health endpoint that should be skipped
    @app.get("/health")
    async def health():
        return {"status": "healthy"}
    
    # Make many requests to skipped paths (should not be rate limited)
    for _ in range(10):
        client = TestClient(app)
        response = client.get("/docs", headers={"user_id": "test_user"})
        assert response.status_code == 200
        
        client = TestClient(app)
        response = client.get("/health", headers={"user_id": "test_user"})
        assert response.status_code == 200
    
    # Test endpoint should still be rate limited after 3 requests
    for _ in range(3):
        client = TestClient(app)
        client.get("/test", headers={"user_id": "test_user"})
    
    client = TestClient(app)
    response = client.get("/test", headers={"user_id": "test_user"})
    assert response.status_code == 429
