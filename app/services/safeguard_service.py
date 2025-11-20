"""
Unified Safeguard Service

Centralized safeguard service that handles all safeguard patterns:
- Rate limiting (HTTP requests, job creation, mutations)
- Retry logic with exponential backoff
- Circuit breakers (Redis, Convex, external APIs)
- Concurrency control (batch processing, semaphores)
- Distributed locking (mutations, artifacts, resources)
- Deduplication (jobs, tool calls, mutations)
- Mutation locks (prevent concurrent mutations overwriting)

This service consolidates all safeguard logic from 15+ files into a single,
reusable service following PT:5 (Centralized Abstraction) and L:VI (Innovation Principle).
"""

import asyncio
import functools
import logging
import random
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple, AsyncIterator, Awaitable

import redis.asyncio as redis

from app.services.safeguard_config import (
    RATE_LIMIT_CONFIG,
    RETRY_CONFIG,
    CIRCUIT_BREAKER_CONFIG,
    CONCURRENCY_CONFIG,
    LOCKING_CONFIG,
    DEDUPLICATION_CONFIG,
    MUTATION_LOCKING_CONFIG,
)
# Lazy imports to avoid circular dependency (rate_limiter.redis_client imports safeguard_service)
# Import moved inside methods where needed
# from app.rate_limiter.core import create_rate_limiter
# from app.rate_limiter.redis_client import get_redis_client, execute_with_retry
from app.config import CONVEX_HTTP_URL

logger = logging.getLogger(__name__)

# ============================================================================
# RATE LIMITING
# ============================================================================


@dataclass
class RateLimitResult:
    """Result of a rate limit check."""
    is_allowed: bool
    remaining: int
    retry_after: int  # Seconds until retry allowed
    limit_type: str


@dataclass
class LockInfo:
    """Information about a distributed lock."""
    lock_id: str
    resource_key: str
    acquired_at: float
    expires_at: float
    timeout_seconds: int


@dataclass
class DeduplicationResult:
    """Result of a deduplication check."""
    is_duplicate: bool
    duplicate_count: int
    window_seconds: int


class UnifiedSafeguardService:
    """
    Unified Safeguard Service - Single source of truth for all safeguards.
    
    Handles:
    - Rate limiting (HTTP requests, job creation, mutations)
    - Retry logic with exponential backoff
    - Circuit breakers (Redis, Convex, external APIs)
    - Concurrency control (batch processing, semaphores)
    - Distributed locking (mutations, artifacts, resources)
    - Deduplication (jobs, tool calls, mutations)
    - Mutation locks (prevent concurrent mutations overwriting)
    """
    
    def __init__(self):
        """Initialize the Unified Safeguard Service."""
        # Rate limiters per limit type (lazy initialization)
        self._rate_limiters: Dict[str, Any] = {}
        self._rate_limiter_lock = asyncio.Lock()
        
        # Circuit breakers per circuit key (lazy initialization)
        self._circuit_breakers: Dict[str, 'CircuitBreaker'] = {}
        self._circuit_breaker_lock = asyncio.Lock()
        
        # Semaphores per limit key (lazy initialization)
        self._semaphores: Dict[str, asyncio.Semaphore] = {}
        self._semaphore_lock = asyncio.Lock()
        
        # Deduplication cache (in-memory fallback when Redis unavailable)
        self._dedup_cache: Dict[str, List[float]] = {}
        self._dedup_cache_lock = asyncio.Lock()
        
        logger.info("UnifiedSafeguardService initialized")
    
    # ============================================================================
    # RATE LIMITING
    # ============================================================================
    
    async def check_rate_limit(
        self,
        identifier: str,
        limit_type: str = "http_request",
        window_seconds: Optional[int] = None,
        max_requests: Optional[int] = None
    ) -> RateLimitResult:
        """
        Check if a request should be rate limited.
        
        Args:
            identifier: Unique identifier (e.g., user_id:date or user_id:resource)
            limit_type: Type of rate limit ("http_request", "job_creation", "mutation")
            window_seconds: Optional window override (defaults to config)
            max_requests: Optional max requests override (defaults to config)
        
        Returns:
            RateLimitResult with is_allowed, remaining, retry_after
        """
        # Get configuration for limit type
        config = RATE_LIMIT_CONFIG.get(limit_type, RATE_LIMIT_CONFIG["http_request"])
        window = window_seconds or config["window_seconds"]
        max_req = max_requests or config["max_requests"]
        
        # Get or create rate limiter for this limit type (lazy initialization)
        rate_limiter = await self._get_rate_limiter(limit_type, window, max_req)
        
        # Check rate limit using existing strategy pattern
        try:
            # Format rate limit key (use date for http_request, resource for others)
            if limit_type == "http_request":
                from datetime import datetime
                today = datetime.now().strftime("%Y-%m-%d")
                rate_limit_key = f"{identifier}:{today}"
            else:
                rate_limit_key = identifier
            
            is_allowed, retry_after, remaining = await rate_limiter.check_rate_limit(
                rate_limit_key,
                route=limit_type
            )
            
            return RateLimitResult(
                is_allowed=is_allowed,
                remaining=remaining,
                retry_after=retry_after,
                limit_type=limit_type
            )
        except Exception as e:
            logger.error(f"Error checking rate limit for {identifier} ({limit_type}): {e}")
            # Fail-open: Allow request on error
            return RateLimitResult(
                is_allowed=True,
                remaining=max_req,
                retry_after=0,
                limit_type=limit_type
            )
    
    async def _get_rate_limiter(self, limit_type: str, window_seconds: int, max_requests: int):
        """Get or create rate limiter for limit type (lazy initialization)."""
        async with self._rate_limiter_lock:
            cache_key = f"{limit_type}:{window_seconds}:{max_requests}"
            if cache_key not in self._rate_limiters:
                # Lazy import to avoid circular dependency
                from app.rate_limiter.core import create_rate_limiter
                from app.rate_limiter.redis_client import get_redis_client
                
                # Use existing create_rate_limiter with Redis fallback
                redis_client = await get_redis_client()
                rate_limiter = await create_rate_limiter(redis_client)
                # Override window and max requests from config
                rate_limiter.requests_per_window = max_requests
                rate_limiter.window_minutes = window_seconds // 60
                rate_limiter.strategy.requests_per_window = max_requests
                rate_limiter.strategy.window_seconds = window_seconds
                self._rate_limiters[cache_key] = rate_limiter
            return self._rate_limiters[cache_key]
    
    # ============================================================================
    # RETRY LOGIC
    # ============================================================================
    
    async def with_retry(
        self,
        operation: Callable,
        max_retries: Optional[int] = None,
        base_delay: Optional[float] = None,
        max_delay: Optional[float] = None,
        jitter: Optional[bool] = None,
        operation_type: str = "default"
    ) -> Any:
        """
        Execute operation with retry logic and exponential backoff.
        
        Args:
            operation: Async function to execute
            max_retries: Max retry attempts (defaults to config)
            base_delay: Base delay in seconds (defaults to config)
            max_delay: Max delay in seconds (defaults to config)
            jitter: Add jitter to prevent thundering herd (defaults to config)
            operation_type: Operation type for config lookup ("default", "convex_api", "redis_operations", "embedding_api")
        
        Returns:
            Result of operation
        """
        # Get configuration for operation type
        config = RETRY_CONFIG.get(operation_type, RETRY_CONFIG)
        max_ret = max_retries or config.get("default_max_retries", config.get("max_retries", 3))
        base = base_delay or config.get("default_base_delay", config.get("base_delay", 1.0))
        max_del = max_delay or config.get("default_max_delay", config.get("max_delay", 10.0))
        use_jitter = jitter if jitter is not None else config.get("jitter", True)
        
        last_exception = None
        
        for attempt in range(max_ret + 1):
            try:
                if asyncio.iscoroutinefunction(operation):
                    return await operation()
                else:
                    return operation()
            except Exception as e:
                last_exception = e
                if attempt < max_ret:
                    # Calculate exponential backoff delay
                    delay = base * (2 ** attempt)
                    delay = min(delay, max_del)
                    
                    # Add jitter to prevent thundering herd
                    if use_jitter:
                        delay = random.uniform(0, delay)
                    
                    logger.warning(
                        f"[USS_RETRY] {operation.__name__ if hasattr(operation, '__name__') else 'operation'} "
                        f"attempt {attempt + 1} failed, retrying in {delay:.2f}s: {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        f"[USS_RETRY] {operation.__name__ if hasattr(operation, '__name__') else 'operation'} "
                        f"failed after {max_ret + 1} attempts"
                    )
        
        raise last_exception
    
    def with_retry_decorator(
        self,
        max_retries: Optional[int] = None,
        base_delay: Optional[float] = None,
        max_delay: Optional[float] = None,
        jitter: Optional[bool] = None,
        operation_type: str = "default"
    ):
        """
        Decorator version of with_retry for function decoration.
        
        Usage:
            @safeguard_service.with_retry_decorator(max_retries=3)
            async def my_function():
                ...
        """
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            async def wrapper(*args, **kwargs):
                async def operation():
                    return await func(*args, **kwargs)
                return await self.with_retry(
                    operation,
                    max_retries=max_retries,
                    base_delay=base_delay,
                    max_delay=max_delay,
                    jitter=jitter,
                    operation_type=operation_type
                )
            return wrapper
        return decorator
    
    # ============================================================================
    # CIRCUIT BREAKER
    # ============================================================================
    
    async def with_circuit_breaker(
        self,
        operation: Callable,
        circuit_key: str,
        failure_threshold: Optional[int] = None,
        recovery_timeout: Optional[int] = None,
        fallback: Optional[Callable] = None
    ) -> Any:
        """
        Execute operation with circuit breaker protection.
        
        Args:
            operation: Async function to execute
            circuit_key: Unique identifier for circuit breaker
            failure_threshold: Max consecutive failures before opening (defaults to config)
            recovery_timeout: Seconds to wait before attempting recovery (defaults to config)
            fallback: Optional fallback function when circuit is open
        
        Returns:
            Result of operation or fallback
        """
        # Get circuit breaker for this key (lazy initialization)
        circuit_breaker = await self._get_circuit_breaker(
            circuit_key,
            failure_threshold,
            recovery_timeout
        )
        
        # Use circuit breaker to execute operation
        return await circuit_breaker.call(operation, fallback=fallback)
    
    async def _get_circuit_breaker(
        self,
        circuit_key: str,
        failure_threshold: Optional[int],
        recovery_timeout: Optional[int]
    ) -> 'CircuitBreaker':
        """Get or create circuit breaker for circuit key (lazy initialization)."""
        async with self._circuit_breaker_lock:
            if circuit_key not in self._circuit_breakers:
                # Get configuration
                config = CIRCUIT_BREAKER_CONFIG.get("general", CIRCUIT_BREAKER_CONFIG)
                failure_thresh = failure_threshold or config.get("default_failure_threshold", 5)
                recovery_to = recovery_timeout or config.get("default_recovery_timeout", 60)
                
                # Create circuit breaker (process-local for now, Redis-backed in Phase 4)
                circuit_breaker = CircuitBreaker(
                    failure_threshold=failure_thresh,
                    timeout_seconds=recovery_to,
                    name=circuit_key
                )
                self._circuit_breakers[circuit_key] = circuit_breaker
            return self._circuit_breakers[circuit_key]
    
    # ============================================================================
    # CONCURRENCY CONTROL
    # ============================================================================
    
    async def with_concurrency_limit(
        self,
        operation: Callable,
        limit_key: str,
        max_concurrent: Optional[int] = None
    ) -> Any:
        """
        Execute operation with concurrency limit (semaphore).
        
        Args:
            operation: Async function to execute
            limit_key: Unique identifier for concurrency limit
            max_concurrent: Max concurrent operations (defaults to config)
        
        Returns:
            Result of operation
        """
        # Get semaphore for limit key (lazy initialization)
        semaphore = await self._get_semaphore(limit_key, max_concurrent)
        
        async with semaphore:
            if asyncio.iscoroutinefunction(operation):
                return await operation()
            else:
                return operation()
    
    async def _get_semaphore(self, limit_key: str, max_concurrent: Optional[int]) -> asyncio.Semaphore:
        """Get or create semaphore for limit key (lazy initialization)."""
        async with self._semaphore_lock:
            if limit_key not in self._semaphores:
                config = CONCURRENCY_CONFIG.get("default_max_concurrent", 3)
                max_conc = max_concurrent or config
                self._semaphores[limit_key] = asyncio.Semaphore(max_conc)
            return self._semaphores[limit_key]
    
    # ============================================================================
    # DISTRIBUTED LOCKING
    # ============================================================================
    
    @asynccontextmanager
    async def with_lock(
        self,
        resource_key: str,
        timeout_seconds: Optional[int] = None
    ) -> AsyncIterator[LockInfo]:
        """
        Context manager for distributed locking.
        
        Args:
            resource_key: Unique identifier for resource to lock
            timeout_seconds: Lock timeout in seconds (defaults to config)
        
        Yields:
            LockInfo with lock details
        
        Usage:
            async with safeguard_service.with_lock("artifact:123"):
                # Critical section - update artifact
                pass
        """
        config = LOCKING_CONFIG.get("default_timeout_seconds", 30)
        timeout = timeout_seconds or config
        
        lock_key = f"lock:{resource_key}"
        lock_id = f"{resource_key}:{time.time()}"
        
        acquired = False
        retries = 0
        max_retries = LOCKING_CONFIG.get("default_max_retries", 10)
        retry_delay = LOCKING_CONFIG.get("default_retry_delay", 0.1)
        
        # Lazy import to avoid circular dependency
        from app.rate_limiter.redis_client import execute_with_retry
        
        # Try to acquire lock with retries
        while not acquired and retries < max_retries:
            # Use Redis SETNX for distributed locking
            acquired = await execute_with_retry(
                lambda redis_client: redis_client.set(
                    lock_key,
                    lock_id,
                    nx=True,  # Only set if not exists
                    ex=timeout  # Expire after timeout
                )
            )
            
            if not acquired:
                retries += 1
                await asyncio.sleep(retry_delay)
        
        if not acquired:
            raise RuntimeError(f"Failed to acquire lock for {resource_key} after {max_retries} retries")
        
        lock_info = LockInfo(
            lock_id=lock_id,
            resource_key=resource_key,
            acquired_at=time.time(),
            expires_at=time.time() + timeout,
            timeout_seconds=timeout
        )
        
        try:
            yield lock_info
        finally:
            # Always release lock, even if exception occurs
            await execute_with_retry(
                lambda redis_client: redis_client.delete(lock_key)
            )
            logger.debug(f"[USS_LOCK] Released lock for {resource_key}")
    
    # ============================================================================
    # DEDUPLICATION
    # ============================================================================
    
    async def check_deduplication(
        self,
        dedup_key: str,
        window_seconds: Optional[int] = None,
        max_duplicates: Optional[int] = None
    ) -> DeduplicationResult:
        """
        Check if operation is a duplicate within time window.
        
        Args:
            dedup_key: Unique identifier for deduplication (e.g., "operation:identifier:stable_key")
            window_seconds: Time window in seconds (defaults to config)
            max_duplicates: Max duplicates allowed within window (defaults to config)
        
        Returns:
            DeduplicationResult with is_duplicate, duplicate_count
        """
        config = DEDUPLICATION_CONFIG.get("default_window_seconds", 60)
        window = window_seconds or config
        max_dup = max_duplicates or DEDUPLICATION_CONFIG.get("default_max_duplicates", 3)
        
        current_time = time.time()
        window_start = current_time - window
        
        # Try Redis first for distributed deduplication
        # Lazy import to avoid circular dependency
        from app.rate_limiter.redis_client import get_redis_client
        redis_client = await get_redis_client()
        if redis_client:
            try:
                # Use Redis sorted set for distributed deduplication
                redis_key = f"dedup:{dedup_key}"
                async with redis_client.pipeline(transaction=True) as tr:
                    # Remove expired timestamps
                    await tr.zremrangebyscore(redis_key, 0, window_start)
                    # Count duplicates in window
                    await tr.zcard(redis_key)
                    # Add current timestamp
                    await tr.zadd(redis_key, {str(current_time): current_time})
                    # Set expiry
                    await tr.expire(redis_key, window)
                    results = await tr.execute()
                
                duplicate_count = results[1]  # zcard result
                is_duplicate = duplicate_count >= max_dup
                
                return DeduplicationResult(
                    is_duplicate=is_duplicate,
                    duplicate_count=duplicate_count,
                    window_seconds=window
                )
            except Exception as e:
                logger.warning(f"[USS_DEDUP] Redis deduplication failed, using in-memory fallback: {e}")
                # Fall through to in-memory fallback
        
        # In-memory fallback when Redis unavailable
        async with self._dedup_cache_lock:
            if dedup_key not in self._dedup_cache:
                self._dedup_cache[dedup_key] = []
            
            # Remove expired timestamps
            self._dedup_cache[dedup_key] = [
                t for t in self._dedup_cache[dedup_key] if t > window_start
            ]
            
            # Check if duplicate
            duplicate_count = len(self._dedup_cache[dedup_key])
            is_duplicate = duplicate_count >= max_dup
            
            # Add current timestamp
            self._dedup_cache[dedup_key].append(current_time)
            
            return DeduplicationResult(
                is_duplicate=is_duplicate,
                duplicate_count=duplicate_count,
                window_seconds=window
            )
    
    # ============================================================================
    # MUTATION LOCKING (NEW)
    # ============================================================================
    
    @asynccontextmanager
    async def with_mutation_lock(
        self,
        mutation_key: str,
        timeout_seconds: Optional[int] = None
    ) -> AsyncIterator[LockInfo]:
        """
        Context manager for mutation locking (prevents concurrent mutations).
        
        Args:
            mutation_key: Unique identifier for mutation (e.g., "syncPlans:userId:projectId")
            timeout_seconds: Lock timeout in seconds (defaults to config)
        
        Yields:
            LockInfo with lock details
        
        Usage:
            async with safeguard_service.with_mutation_lock("syncPlans:user123:proj456"):
                # Critical section - execute mutation
                await sync_plans(user_id, project_id)
        """
        config = MUTATION_LOCKING_CONFIG.get("default_timeout_seconds", 30)
        timeout = timeout_seconds or config
        
        # Use distributed locking with mutation-specific prefix
        async with self.with_lock(f"mutation:{mutation_key}", timeout_seconds=timeout) as lock_info:
            yield lock_info


# ============================================================================
# CIRCUIT BREAKER IMPLEMENTATION (Internal)
# ============================================================================

class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerException(Exception):
    """Exception raised when circuit breaker is open."""
    pass


class CircuitBreaker:
    """
    Circuit breaker implementation for protecting against cascading failures.
    
    Features:
    - Configurable failure threshold and timeout
    - Metrics tracking for monitoring
    - Graceful degradation with fallback support
    - Health check in HALF_OPEN state
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        timeout_seconds: int = 60,
        name: str = "circuit_breaker"
    ):
        self.failure_threshold = failure_threshold
        self.timeout_seconds = timeout_seconds
        self.name = name
        
        self.state = CircuitBreakerState.CLOSED
        self._consecutive_failures = 0
        self._state_change_time = time.time()
        self._lock = asyncio.Lock()
        
        logger.info(f"[USS_CIRCUIT_BREAKER] {name} initialized (threshold={failure_threshold}, timeout={timeout_seconds}s)")
    
    async def call(self, func: Callable, *args, fallback: Optional[Callable] = None, **kwargs) -> Any:
        """
        Execute function with circuit breaker protection.
        
        Args:
            func: The function to call
            *args: Function arguments
            fallback: Optional fallback function to call when circuit is open
            **kwargs: Function keyword arguments
        
        Returns:
            Function result or fallback result
        
        Raises:
            CircuitBreakerException: When circuit is open and no fallback provided
        """
        async with self._lock:
            # Check if timeout period has elapsed and we should attempt recovery
            await self._check_state_transition()
            
            if self.state == CircuitBreakerState.OPEN:
                if fallback:
                    logger.warning(f"[USS_CIRCUIT_BREAKER] {self.name} is OPEN, using fallback")
                    if asyncio.iscoroutinefunction(fallback):
                        return await fallback(*args, **kwargs)
                    else:
                        return fallback(*args, **kwargs)
                else:
                    logger.error(f"[USS_CIRCUIT_BREAKER] {self.name} is OPEN, no fallback available")
                    raise RuntimeError(f"Circuit breaker {self.name} is OPEN")
            
            # Execute the function and track results
            return await self._execute_function(func, *args, **kwargs)
    
    async def _execute_function(self, func: Callable, *args, **kwargs) -> Any:
        """Execute the protected function and handle results."""
        try:
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)
            
            # Success
            await self._record_success()
            return result
            
        except Exception as e:
            # Failure
            await self._record_failure(e)
            raise
    
    async def _record_success(self):
        """Record a successful call."""
        self._consecutive_failures = 0
        
        # If we're in HALF_OPEN state, transition back to CLOSED
        if self.state == CircuitBreakerState.HALF_OPEN:
            await self._transition_to_closed()
    
    async def _record_failure(self, exception: Exception):
        """Record a failed call and determine if circuit should open."""
        self._consecutive_failures += 1
        
        # Check if we should open the circuit based on failure threshold
        if (self.state == CircuitBreakerState.CLOSED and 
            self._consecutive_failures >= self.failure_threshold):
            await self._transition_to_open()
        elif self.state == CircuitBreakerState.HALF_OPEN:
            # Health check failed - service is still down, return to OPEN
            await self._transition_to_open()
    
    async def _check_state_transition(self):
        """Check if we should transition from OPEN to HALF_OPEN."""
        if (self.state == CircuitBreakerState.OPEN and 
            time.time() - self._state_change_time >= self.timeout_seconds):
            await self._transition_to_half_open()
    
    async def _transition_to_open(self):
        """Transition circuit breaker to OPEN state."""
        if self.state != CircuitBreakerState.OPEN:
            old_state = self.state
            self.state = CircuitBreakerState.OPEN
            self._state_change_time = time.time()
            logger.warning(f"[USS_CIRCUIT_BREAKER] {self.name} transitioned {old_state.value} -> OPEN (failures: {self._consecutive_failures})")
    
    async def _transition_to_half_open(self):
        """Transition circuit breaker to HALF_OPEN state."""
        if self.state == CircuitBreakerState.OPEN:
            self.state = CircuitBreakerState.HALF_OPEN
            self._state_change_time = time.time()
            logger.info(f"[USS_CIRCUIT_BREAKER] {self.name} transitioned OPEN -> HALF_OPEN (health check)")
    
    async def _transition_to_closed(self):
        """Transition circuit breaker to CLOSED state."""
        if self.state != CircuitBreakerState.CLOSED:
            old_state = self.state
            self.state = CircuitBreakerState.CLOSED
            self._state_change_time = time.time()
            logger.info(f"[USS_CIRCUIT_BREAKER] {self.name} transitioned {old_state.value} -> CLOSED (healthy)")


    # ============================================================================
    # CONCURRENCY CONTROL
    # ============================================================================
    
    async def with_concurrency_limit(
        self,
        operation: Callable,
        limit_key: str,
        max_concurrent: Optional[int] = None
    ) -> Any:
        """
        Execute operation with concurrency limit (semaphore).
        
        Args:
            operation: Async function to execute
            limit_key: Unique identifier for concurrency limit
            max_concurrent: Max concurrent operations (defaults to config)
        
        Returns:
            Result of operation
        """
        # Get semaphore for limit key (lazy initialization)
        semaphore = await self._get_semaphore(limit_key, max_concurrent)
        
        async with semaphore:
            if asyncio.iscoroutinefunction(operation):
                return await operation()
            else:
                return operation()
    
    async def _get_semaphore(self, limit_key: str, max_concurrent: Optional[int]) -> asyncio.Semaphore:
        """Get or create semaphore for limit key (lazy initialization)."""
        async with self._semaphore_lock:
            if limit_key not in self._semaphores:
                config = CONCURRENCY_CONFIG.get("default_max_concurrent", 3)
                max_conc = max_concurrent or config
                self._semaphores[limit_key] = asyncio.Semaphore(max_conc)
            return self._semaphores[limit_key]
    
    # ============================================================================
    # DISTRIBUTED LOCKING
    # ============================================================================
    
    @asynccontextmanager
    async def with_lock(
        self,
        resource_key: str,
        timeout_seconds: Optional[int] = None
    ) -> AsyncIterator[LockInfo]:
        """
        Context manager for distributed locking.
        
        Args:
            resource_key: Unique identifier for resource to lock
            timeout_seconds: Lock timeout in seconds (defaults to config)
        
        Yields:
            LockInfo with lock details
        
        Usage:
            async with safeguard_service.with_lock("artifact:123"):
                # Critical section - update artifact
                pass
        """
        config = LOCKING_CONFIG.get("default_timeout_seconds", 30)
        timeout = timeout_seconds or config
        
        lock_key = f"lock:{resource_key}"
        lock_id = f"{resource_key}:{time.time()}"
        
        acquired = False
        retries = 0
        max_retries = LOCKING_CONFIG.get("default_max_retries", 10)
        retry_delay = LOCKING_CONFIG.get("default_retry_delay", 0.1)
        
        # Lazy import to avoid circular dependency
        from app.rate_limiter.redis_client import execute_with_retry
        
        # Try to acquire lock with retries
        while not acquired and retries < max_retries:
            # Use Redis SETNX for distributed locking
            acquired = await execute_with_retry(
                lambda redis_client: redis_client.set(
                    lock_key,
                    lock_id,
                    nx=True,  # Only set if not exists
                    ex=timeout  # Expire after timeout
                )
            )
            
            if not acquired:
                retries += 1
                await asyncio.sleep(retry_delay)
        
        if not acquired:
            raise RuntimeError(f"Failed to acquire lock for {resource_key} after {max_retries} retries")
        
        lock_info = LockInfo(
            lock_id=lock_id,
            resource_key=resource_key,
            acquired_at=time.time(),
            expires_at=time.time() + timeout,
            timeout_seconds=timeout
        )
        
        try:
            yield lock_info
        finally:
            # Always release lock, even if exception occurs
            await execute_with_retry(
                lambda redis_client: redis_client.delete(lock_key)
            )
            logger.debug(f"[USS_LOCK] Released lock for {resource_key}")
    
    # ============================================================================
    # DEDUPLICATION
    # ============================================================================
    
    async def check_deduplication(
        self,
        dedup_key: str,
        window_seconds: Optional[int] = None,
        max_duplicates: Optional[int] = None
    ) -> DeduplicationResult:
        """
        Check if operation is a duplicate within time window.
        
        Args:
            dedup_key: Unique identifier for deduplication (e.g., "operation:identifier:stable_key")
            window_seconds: Time window in seconds (defaults to config)
            max_duplicates: Max duplicates allowed within window (defaults to config)
        
        Returns:
            DeduplicationResult with is_duplicate, duplicate_count
        """
        config = DEDUPLICATION_CONFIG.get("default_window_seconds", 60)
        window = window_seconds or config
        max_dup = max_duplicates or DEDUPLICATION_CONFIG.get("default_max_duplicates", 3)
        
        current_time = time.time()
        window_start = current_time - window
        
        # Try Redis first for distributed deduplication
        # Lazy import to avoid circular dependency
        from app.rate_limiter.redis_client import get_redis_client
        redis_client = await get_redis_client()
        if redis_client:
            try:
                # Use Redis sorted set for distributed deduplication
                redis_key = f"dedup:{dedup_key}"
                async with redis_client.pipeline(transaction=True) as tr:
                    # Remove expired timestamps
                    await tr.zremrangebyscore(redis_key, 0, window_start)
                    # Count duplicates in window
                    await tr.zcard(redis_key)
                    # Add current timestamp
                    await tr.zadd(redis_key, {str(current_time): current_time})
                    # Set expiry
                    await tr.expire(redis_key, window)
                    results = await tr.execute()
                
                duplicate_count = results[1]  # zcard result
                is_duplicate = duplicate_count >= max_dup
                
                return DeduplicationResult(
                    is_duplicate=is_duplicate,
                    duplicate_count=duplicate_count,
                    window_seconds=window
                )
            except Exception as e:
                logger.warning(f"[USS_DEDUP] Redis deduplication failed, using in-memory fallback: {e}")
                # Fall through to in-memory fallback
        
        # In-memory fallback when Redis unavailable
        async with self._dedup_cache_lock:
            if dedup_key not in self._dedup_cache:
                self._dedup_cache[dedup_key] = []
            
            # Remove expired timestamps
            self._dedup_cache[dedup_key] = [
                t for t in self._dedup_cache[dedup_key] if t > window_start
            ]
            
            # Check if duplicate
            duplicate_count = len(self._dedup_cache[dedup_key])
            is_duplicate = duplicate_count >= max_dup
            
            # Add current timestamp
            self._dedup_cache[dedup_key].append(current_time)
            
            return DeduplicationResult(
                is_duplicate=is_duplicate,
                duplicate_count=duplicate_count,
                window_seconds=window
            )
    
    # ============================================================================
    # MUTATION LOCKING (NEW)
    # ============================================================================
    
    @asynccontextmanager
    async def with_mutation_lock(
        self,
        mutation_key: str,
        timeout_seconds: Optional[int] = None
    ) -> AsyncIterator[LockInfo]:
        """
        Context manager for mutation locking (prevents concurrent mutations).
        
        Args:
            mutation_key: Unique identifier for mutation (e.g., "syncPlans:userId:projectId")
            timeout_seconds: Lock timeout in seconds (defaults to config)
        
        Yields:
            LockInfo with lock details
        
        Usage:
            async with safeguard_service.with_mutation_lock("syncPlans:user123:proj456"):
                # Critical section - execute mutation
                await sync_plans(user_id, project_id)
        """
        config = MUTATION_LOCKING_CONFIG.get("default_timeout_seconds", 30)
        timeout = timeout_seconds or config
        
        # Use distributed locking with mutation-specific prefix
        async with self.with_lock(f"mutation:{mutation_key}", timeout_seconds=timeout) as lock_info:
            yield lock_info


# ============================================================================
# SINGLETON INSTANCE
# ============================================================================

_safeguard_service: Optional[UnifiedSafeguardService] = None
_safeguard_service_lock = asyncio.Lock()


async def get_safeguard_service() -> UnifiedSafeguardService:
    """Get or create singleton instance of Unified Safeguard Service."""
    global _safeguard_service
    
    if _safeguard_service is None:
        async with _safeguard_service_lock:
            if _safeguard_service is None:
                _safeguard_service = UnifiedSafeguardService()
    return _safeguard_service

