import time
import logging
import json
from typing import Dict, Optional, Tuple, Union, Any
from datetime import datetime, timedelta
import os
import redis.asyncio as redis
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from abc import ABC, abstractmethod

# Configure logger
logger = logging.getLogger("rate_limiter")


class RateLimitStrategy(ABC):
    """Base strategy for rate limiting implementations"""

    @abstractmethod
    async def check_rate_limit(self, rate_limit_key: str, route: str) -> Tuple[bool, int]:
        """Check if a user has exceeded their rate limit

        Args:
            rate_limit_key: The unique identifier for rate limiting (format: user_id:date)
            route: The API route being accessed

        Returns:
            Tuple[bool, int]: (is_allowed, retry_after_seconds)
        """
        raise NotImplementedError()

    @abstractmethod
    async def get_remaining(self, rate_limit_key: str) -> int:
        """Get remaining requests for a rate limit key

        Args:
            rate_limit_key: The unique identifier for rate limiting (format: user_id:date)

        Returns:
            int: Number of remaining requests
        """
        raise NotImplementedError()


class InMemoryRateLimitStrategy(RateLimitStrategy):
    """In-memory implementation of rate limiting using a sliding window"""

    def __init__(self, requests_per_window: int = 100, window_minutes: int = 15):
        self.requests_per_window = requests_per_window
        self.window_seconds = window_minutes * 60
        # Dict to store request timestamps: {rate_limit_key: [timestamp1, timestamp2, ...]}
        self.request_log: Dict[str, list] = {}
        logger.debug(f"InMemoryRateLimitStrategy initialized: {requests_per_window} req/{window_minutes} min")

    async def check_rate_limit(self, rate_limit_key: str, route: str) -> Tuple[bool, int]:
        current_time = time.time()
        window_start_time = current_time - self.window_seconds

        # Initialize rate limit key's request log if not exists
        if rate_limit_key not in self.request_log:
            self.request_log[rate_limit_key] = []

        # Remove timestamps outside the current window
        self.request_log[rate_limit_key] = [t for t in self.request_log[rate_limit_key] if t > window_start_time]

        # Check if user has exceeded their limit
        if len(self.request_log[rate_limit_key]) >= self.requests_per_window:
            # Calculate retry-after in seconds
            oldest_timestamp = min(self.request_log[rate_limit_key])
            retry_after = max(1, int(oldest_timestamp + self.window_seconds - current_time))
            logger.warning(
                f"Rate limit exceeded (in-memory) for key: {rate_limit_key}, path: {route}. "
                f"Limit: {self.requests_per_window}/{self.window_seconds}s. Retry after: {retry_after}s"
            )
            return False, retry_after

        # Add current request timestamp to log
        self.request_log[rate_limit_key].append(current_time)
        logger.debug(f"Request allowed (in-memory) for key: {rate_limit_key}, path: {route}")
        return True, 0

    async def get_remaining(self, rate_limit_key: str) -> int:
        if rate_limit_key not in self.request_log:
            remaining = self.requests_per_window
        else:
            current_time = time.time()
            window_start_time = current_time - self.window_seconds
            # Count requests in current window
            valid_requests = [t for t in self.request_log[rate_limit_key] if t > window_start_time]
            remaining = max(0, self.requests_per_window - len(valid_requests))

        logger.debug(f"Remaining requests (in-memory) for key {rate_limit_key}: {remaining}")
        return remaining


class RedisRateLimitStrategy(RateLimitStrategy):
    """Redis-based implementation of rate limiting using a sliding window"""

    def __init__(self, redis_client: redis.Redis, requests_per_window: int = 100, window_minutes: int = 15):
        self.redis = redis_client
        self.requests_per_window = requests_per_window
        self.window_seconds = window_minutes * 60
        logger.debug(f"RedisRateLimitStrategy initialized: {requests_per_window} req/{window_minutes} min")

    async def check_rate_limit(self, rate_limit_key: str, route: str) -> Tuple[bool, int]:
        # Use Redis sorted set to store timestamps of user requests
        # Format the Redis key to include the 'ratelimit:' prefix
        key = f"ratelimit:{rate_limit_key}"
        now = time.time()
        window_start = now - self.window_seconds

        try:
            # Multi-operation atomic transaction
            async with self.redis.pipeline(transaction=True) as tr:
                # Remove expired timestamps (outside current window)
                await tr.zremrangebyscore(key, 0, window_start)
                # Count number of requests in current window
                await tr.zcard(key)
                # Get the oldest timestamp if any exist
                await tr.zrange(key, 0, 0, withscores=True)
                # Add current request timestamp
                await tr.zadd(key, {str(now): now})
                # Set expiry on the sorted set - ensuring it doesn't stay forever if inactive
                await tr.expire(key, self.window_seconds)
                # Execute pipeline
                results = await tr.execute()

            # Unpack results
            _, current_count, oldest_result, _, _ = results

            # Check if rate limit exceeded
            if current_count >= self.requests_per_window:
                # Calculate retry-after in seconds
                if oldest_result and oldest_result[0]: # Ensure oldest_result and its score exist
                    oldest_score = oldest_result[0][1]
                    retry_after = max(1, int(self.window_seconds - (now - oldest_score))) # Ensure retry_after >= 1
                else:
                    # If no oldest timestamp (e.g., all expired or first request over limit),
                    # use the full window duration as a safe default retry_after.
                    retry_after = self.window_seconds

                # Log the violation attempt before returning False
                logger.warning(
                    f"Rate limit exceeded (Redis) for key: {rate_limit_key}, path: {route}. "
                    f"Limit: {self.requests_per_window}/{self.window_seconds}s. Retry after: {retry_after}s"
                )
                return False, retry_after

            logger.debug(f"Request allowed (Redis) for key: {rate_limit_key}, path: {route}")
            return True, 0

        except redis.RedisError as e:
            logger.error(f"Redis error during rate limit check for key {rate_limit_key}, path: {route}. Allowing request (fail-open). Error: {e}")
            # Fail open: Allow the request but log the error
            return True, 0
        except Exception as e:
            logger.error(f"Unexpected error during rate limit check for key {rate_limit_key}, path: {route}. Allowing request (fail-open). Error: {e}")
            # Fail open: Allow the request but log the error
            return True, 0

    async def get_remaining(self, rate_limit_key: str) -> int:
        key = f"ratelimit:{rate_limit_key}"
        now = time.time()
        window_start = now - self.window_seconds

        try:
            # Use a pipeline for atomic execution (though less critical than check_rate_limit)
            async with self.redis.pipeline(transaction=False) as pipe:
                # Remove expired timestamps
                await pipe.zremrangebyscore(key, 0, window_start)
                # Count remaining
                await pipe.zcard(key)
                results = await pipe.execute()

            count = results[1] # zcard result
            remaining = max(0, self.requests_per_window - count)
            logger.debug(f"Remaining requests (Redis) for key {rate_limit_key}: {remaining}")
            return remaining

        except redis.RedisError as e:
            logger.error(f"Redis error getting remaining count for key {rate_limit_key}. Returning 0 (fail-safe). Error: {e}")
            # Return a safe default (0) on error
            return 0
        except Exception as e:
            logger.error(f"Unexpected error getting remaining count for key {rate_limit_key}. Returning 0 (fail-safe). Error: {e}")
            # Return a safe default (0) on error
            return 0


class RateLimiter:
    """Main rate limiter class that handles checking limits and logging violations"""

    def __init__(self,
                 strategy: RateLimitStrategy,
                 requests_per_window: int = 100,
                 window_minutes: int = 15):

        if not isinstance(strategy, RateLimitStrategy):
            raise TypeError("Strategy must be an instance of RateLimitStrategy")

        self.strategy = strategy
        self.requests_per_window = requests_per_window
        self.window_minutes = window_minutes
        self.redis_client = None
        logger.info(f"RateLimiter initialized with strategy: {type(strategy).__name__}, Limit: {requests_per_window} req/{window_minutes} min")

        # Check if strategy is Redis-based (optional, for potential future use)
        # if isinstance(strategy, RedisRateLimitStrategy):
        #     self.redis_client = strategy.redis

    async def check_rate_limit(self, rate_limit_key: str, route: str) -> Tuple[bool, int, int]:
        """Check if a request should be rate limited

        Args:
            rate_limit_key: The unique identifier for rate limiting (format: user_id:date)
            route: The API route being accessed

        Returns:
            Tuple[bool, int, int]: (is_allowed, retry_after_seconds, remaining_requests)
        """
        try:
            # Check if user has exceeded rate limit using the strategy
            is_allowed, retry_after = await self.strategy.check_rate_limit(rate_limit_key, route)
            # Avoid calling get_remaining if already denied, slightly more efficient
            remaining = 0
            if is_allowed:
                 remaining = await self.strategy.get_remaining(rate_limit_key)
            return is_allowed, retry_after, remaining
        except Exception as e:
            # Log unexpected errors from strategy methods
            logger.error(f"Error during strategy execution ({type(self.strategy).__name__}) for key {rate_limit_key}, path: {route}. Allowing request (fail-open). Error: {e}")
            # Fail open principle: If the rate limiter itself fails, allow the request
            # but return default values indicating potential issue (e.g., 0 remaining).
            return True, 0, 0


async def create_rate_limiter(redis_client: Optional[redis.Redis] = None) -> RateLimiter:
    """Factory function to create a RateLimiter instance with proper fallback strategy

    Implements a cascade of fallbacks: Redis -> Convex -> In-Memory
    
    Args:
        redis_client: Optional Redis client instance. If provided, use Redis implementation
                     otherwise attempt to use Convex, then fallback to in-memory

    Returns:
        RateLimiter: Configured rate limiter instance with the appropriate strategy
    """
    # Get configuration from environment variables or use defaults
    try:
        requests_per_window = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
        window_minutes = int(os.getenv("RATE_LIMIT_WINDOW_MINUTES", "15"))
        if requests_per_window <= 0 or window_minutes <= 0:
            raise ValueError("Rate limit requests and window must be positive integers")
    except (ValueError, TypeError) as e:
        logger.error(f"Invalid rate limit configuration from environment variables: {e}. Using defaults.")
        requests_per_window = 100
        window_minutes = 15

    # Import here to avoid circular imports
    from app.config import CONVEX_HTTP_URL, IS_CLOUD_RUN
    from app.rate_limiter.convex_fallback import ConvexRateLimitStrategy
    
    strategy: RateLimitStrategy
    
    # Attempt Redis first if client is provided
    if redis_client:
        try:
            # Test connection
            await redis_client.ping()
            # Use Redis-based implementation
            strategy = RedisRateLimitStrategy(redis_client, requests_per_window, window_minutes)
            logger.info(
                f"Using Redis-based rate limiting strategy: {requests_per_window} requests per {window_minutes} minutes")
            return RateLimiter(strategy, requests_per_window, window_minutes)
        except (redis.RedisError, ConnectionRefusedError, TimeoutError, asyncio.TimeoutError) as e:
            logger.warning(f"Redis connection failed: {e}. Trying Convex fallback.")
            # Continue to Convex fallback
        except Exception as e:  # Catch other potential Redis init errors
            logger.error(f"Failed to initialize Redis rate limiter: {e}. Trying Convex fallback.")
            # Continue to Convex fallback
    elif IS_CLOUD_RUN:
        logger.warning("No Redis client provided in Cloud Run environment. This is unusual and may indicate a configuration issue.")
    
    # Attempt Convex fallback if available
    if CONVEX_HTTP_URL:
        try:
            # Use Convex-based implementation
            strategy = ConvexRateLimitStrategy(requests_per_window, window_minutes)
            logger.info(
                f"Using Convex-based rate limiting strategy: {requests_per_window} requests per {window_minutes} minutes")
            return RateLimiter(strategy, requests_per_window, window_minutes)
        except Exception as e:
            logger.error(f"Failed to initialize Convex rate limiter: {e}. Falling back to in-memory implementation")
            # Continue to in-memory fallback
    else:
        logger.warning("CONVEX_HTTP_URL not configured. Skipping Convex fallback.")
    
    # Final fallback to in-memory implementation
    strategy = InMemoryRateLimitStrategy(requests_per_window, window_minutes)
    logger.info(
        f"Using in-memory rate limiting strategy (last resort): {requests_per_window} requests per {window_minutes} minutes")

    return RateLimiter(strategy, requests_per_window, window_minutes)
