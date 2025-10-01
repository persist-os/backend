"""
Circuit Breaker Implementation for Formation Pipeline Protection

This module provides a robust circuit breaker pattern implementation to protect
against cascading failures during resource-intensive crystal formation operations.

Key Features:
- Three-state pattern (CLOSED, OPEN, HALF_OPEN)
- Configurable failure thresholds and timeouts
- Comprehensive metrics tracking
- Graceful degradation with fallback support
- Health check mechanisms for recovery
"""

import asyncio
import logging
import time
from enum import Enum
from typing import Dict, List, Optional, Tuple, Callable, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class CircuitBreakerState(Enum):
    """
    Circuit breaker states implementing the classic three-state pattern.
    
    CLOSED: Normal operation - all calls pass through
    OPEN: Failing fast - all calls are rejected immediately to prevent cascading failures
    HALF_OPEN: Health check mode - allows one test call to determine if service recovered
    """
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing fast, not calling the function
    HALF_OPEN = "half_open"  # Testing if the function is healthy again


@dataclass
class CircuitBreakerMetrics:
    """
    Metrics for circuit breaker monitoring and health assessment.
    
    Tracks call patterns to determine when to open/close the circuit and
    provides operational insights for debugging formation pipeline issues.
    """
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    consecutive_failures: int = 0  # Critical for OPEN state trigger
    last_failure_time: Optional[float] = None
    last_success_time: Optional[float] = None
    state_changes: int = 0  # Tracks circuit stability
    time_in_open_state: float = 0.0  # Measures service degradation duration
    
    @property
    def failure_rate(self) -> float:
        """Calculate current failure rate."""
        if self.total_calls == 0:
            return 0.0
        return self.failed_calls / self.total_calls
    
    @property
    def success_rate(self) -> float:
        """Calculate current success rate."""
        return 1.0 - self.failure_rate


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
        timeout_seconds: int = 30,
        name: str = "circuit_breaker"
    ):
        self.failure_threshold = failure_threshold
        self.timeout_seconds = timeout_seconds
        self.name = name
        
        self.state = CircuitBreakerState.CLOSED
        self.metrics = CircuitBreakerMetrics()
        self._state_change_time = time.time()
        self._lock = asyncio.Lock()
        
        logger.info(f"🔌 [CIRCUIT BREAKER] {self.name} initialized with threshold={failure_threshold}, timeout={timeout_seconds}s")
    
    async def call(self, func: Callable, *args, fallback: Optional[Callable] = None, **kwargs) -> Any:
        """
        Execute function with circuit breaker protection.
        
        Implements the core circuit breaker logic: checks state transitions,
        handles OPEN state by either using fallback or failing fast, and
        executes the protected function while tracking success/failure patterns.
        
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
                    logger.warning(f"⚡ [CIRCUIT BREAKER] {self.name} is OPEN, using fallback")
                    return await self._execute_fallback(fallback, *args, **kwargs)
                else:
                    logger.error(f"⚡ [CIRCUIT BREAKER] {self.name} is OPEN, no fallback available")
                    raise CircuitBreakerException(f"Circuit breaker {self.name} is OPEN")
            
            # Execute the function and track results for state management
            return await self._execute_function(func, *args, **kwargs)
    
    async def _execute_function(self, func: Callable, *args, **kwargs) -> Any:
        """Execute the protected function and handle results."""
        start_time = time.time()
        self.metrics.total_calls += 1
        
        try:
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)
            
            # Success
            await self._record_success()
            execution_time = time.time() - start_time
            logger.debug(f"✅ [CIRCUIT BREAKER] {self.name} call succeeded in {execution_time:.3f}s")
            return result
            
        except Exception as e:
            # Failure
            await self._record_failure(e)
            execution_time = time.time() - start_time
            logger.error(f"❌ [CIRCUIT BREAKER] {self.name} call failed in {execution_time:.3f}s: {str(e)}")
            raise
    
    async def _execute_fallback(self, fallback: Callable, *args, **kwargs) -> Any:
        """Execute fallback function."""
        try:
            if asyncio.iscoroutinefunction(fallback):
                return await fallback(*args, **kwargs)
            else:
                return fallback(*args, **kwargs)
        except Exception as e:
            logger.error(f"❌ [CIRCUIT BREAKER] {self.name} fallback failed: {str(e)}")
            raise
    
    async def _record_success(self):
        """Record a successful call."""
        self.metrics.successful_calls += 1
        self.metrics.consecutive_failures = 0
        self.metrics.last_success_time = time.time()
        
        # If we're in HALF_OPEN state, transition back to CLOSED
        if self.state == CircuitBreakerState.HALF_OPEN:
            await self._transition_to_closed()
    
    async def _record_failure(self, exception: Exception):
        """
        Record a failed call and determine if circuit should open.
        
        Critical logic: consecutive failures trigger OPEN state to prevent
        cascading failures. HALF_OPEN failures immediately return to OPEN
        since the health check failed.
        """
        self.metrics.failed_calls += 1
        self.metrics.consecutive_failures += 1
        self.metrics.last_failure_time = time.time()
        
        # Check if we should open the circuit based on failure threshold
        if (self.state == CircuitBreakerState.CLOSED and 
            self.metrics.consecutive_failures >= self.failure_threshold):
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
            self.metrics.state_changes += 1
            logger.warning(f"🔴 [CIRCUIT BREAKER] {self.name} transitioned {old_state.value} -> OPEN (failures: {self.metrics.consecutive_failures})")
    
    async def _transition_to_half_open(self):
        """Transition circuit breaker to HALF_OPEN state."""
        if self.state == CircuitBreakerState.OPEN:
            # Track time spent in OPEN state
            self.metrics.time_in_open_state += time.time() - self._state_change_time
            
            self.state = CircuitBreakerState.HALF_OPEN
            self._state_change_time = time.time()
            self.metrics.state_changes += 1
            logger.info(f"🟡 [CIRCUIT BREAKER] {self.name} transitioned OPEN -> HALF_OPEN (health check)")
    
    async def _transition_to_closed(self):
        """Transition circuit breaker to CLOSED state."""
        if self.state != CircuitBreakerState.CLOSED:
            old_state = self.state
            self.state = CircuitBreakerState.CLOSED
            self._state_change_time = time.time()
            self.metrics.state_changes += 1
            logger.info(f"🟢 [CIRCUIT BREAKER] {self.name} transitioned {old_state.value} -> CLOSED (healthy)")
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get current circuit breaker metrics."""
        current_time = time.time()
        total_time_in_open = self.metrics.time_in_open_state
        
        # Add current time in OPEN state if currently open
        if self.state == CircuitBreakerState.OPEN:
            total_time_in_open += current_time - self._state_change_time
        
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_threshold": self.failure_threshold,
            "timeout_seconds": self.timeout_seconds,
            "metrics": {
                "total_calls": self.metrics.total_calls,
                "successful_calls": self.metrics.successful_calls,
                "failed_calls": self.metrics.failed_calls,
                "consecutive_failures": self.metrics.consecutive_failures,
                "failure_rate": self.metrics.failure_rate,
                "success_rate": self.metrics.success_rate,
                "state_changes": self.metrics.state_changes,
                "total_time_in_open_state": total_time_in_open,
                "last_failure_time": self.metrics.last_failure_time,
                "last_success_time": self.metrics.last_success_time,
                "time_since_last_state_change": current_time - self._state_change_time
            }
        }
    
    async def reset(self):
        """Reset circuit breaker to initial state."""
        async with self._lock:
            old_state = self.state
            self.state = CircuitBreakerState.CLOSED
            self.metrics = CircuitBreakerMetrics()
            self._state_change_time = time.time()
            logger.info(f"🔄 [CIRCUIT BREAKER] {self.name} reset from {old_state.value} to CLOSED")
