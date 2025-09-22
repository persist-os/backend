"""
Automated Crystal Formation Orchestrator

This module bridges the gap between organic shard generation and crystal formation
by providing automated formation triggers and full integration with Convex formation tracking.

Key Features:
- Automatic eligibility checking
- Formation run lifecycle management
- Integration with Convex formation tracking
- Background task scheduling
- Error recovery and cleanup
"""

import asyncio
import logging
import time
from enum import Enum
from typing import Dict, List, Optional, Tuple, Callable, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field

from app.convex_toolkit.api.formation_convex import (
    start_formation,
    complete_formation,
    fail_formation,
    cancel_formation
)
from app.convex_toolkit.api.crystal_convex import get_shards
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline
)
from app.models.crystal_models import CrystalShard
from .shard_lifecycle_manager import ShardLifecycleManager

logger = logging.getLogger(__name__)


class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing fast, not calling the function
    HALF_OPEN = "half_open"  # Testing if the function is healthy again


@dataclass
class CircuitBreakerMetrics:
    """Metrics for circuit breaker monitoring."""
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    consecutive_failures: int = 0
    last_failure_time: Optional[float] = None
    last_success_time: Optional[float] = None
    state_changes: int = 0
    time_in_open_state: float = 0.0
    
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
            # Check if we should transition states
            await self._check_state_transition()
            
            if self.state == CircuitBreakerState.OPEN:
                if fallback:
                    logger.warning(f"⚡ [CIRCUIT BREAKER] {self.name} is OPEN, using fallback")
                    return await self._execute_fallback(fallback, *args, **kwargs)
                else:
                    logger.error(f"⚡ [CIRCUIT BREAKER] {self.name} is OPEN, no fallback available")
                    raise CircuitBreakerException(f"Circuit breaker {self.name} is OPEN")
            
            # Execute the function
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
        """Record a failed call."""
        self.metrics.failed_calls += 1
        self.metrics.consecutive_failures += 1
        self.metrics.last_failure_time = time.time()
        
        # Check if we should open the circuit
        if (self.state == CircuitBreakerState.CLOSED and 
            self.metrics.consecutive_failures >= self.failure_threshold):
            await self._transition_to_open()
        elif self.state == CircuitBreakerState.HALF_OPEN:
            # Failed health check, go back to OPEN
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


class CrystalFormationOrchestrator:
    """Orchestrates automatic crystal formation with full Convex integration."""
    
    def __init__(self):
        self.formation_version = "v2.0"
        self.default_min_shards = 10 
        self.default_cooldown_days = 0.25  # 6 hours instead of 3 days for frequent testing
        
        # Initialize circuit breaker for formation operations  
        self.formation_circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            timeout_seconds=300,  # 5 minutes for large datasets
            name="formation_execution"
        )
    
        
    async def check_and_trigger_formation(self, user_id: str) -> Dict[str, any]:
        """
        Check formation eligibility with shard count threshold before triggering.
        """
        formation_start_time = time.time()
        
        try:
            logger.info(f"🔍 [FORMATION ORCHESTRATOR] Checking formation eligibility for user {user_id}")
            
            # Get unprocessed shards count
            lifecycle_manager = ShardLifecycleManager()
            unprocessed_shards = await lifecycle_manager.get_unprocessed_shards(user_id, limit=20)
            
            # Apply loose threshold (15 as guide, but not too strict)
            min_shards_required = 12  # Loose threshold
            if len(unprocessed_shards) < min_shards_required:
                logger.info(f"⏳ [FORMATION ORCHESTRATOR] Not enough unprocessed shards: {len(unprocessed_shards)}/{min_shards_required}")
                return {
                    "success": True,
                    "triggered": False,
                    "reason": "insufficient_shards",
                    "shard_count": len(unprocessed_shards),
                    "required": min_shards_required
                }
            
            # If we have enough shards, proceed with formation
            logger.info(f"✅ [FORMATION ORCHESTRATOR] Formation eligible: {len(unprocessed_shards)} unprocessed shards")
            return await self.trigger_formation_directly(user_id)
            
        except Exception as e:
            logger.error(f"❌ [FORMATION ORCHESTRATOR] Eligibility check failed: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def trigger_formation_directly(self, user_id: str) -> Dict[str, any]:
        """
        Trigger crystal formation directly without eligibility checks.
        
        This is the main entry point for direct formation triggering.
        """
        formation_start_time = time.time()  # Initialize at method start to avoid scope issues
        
        try:
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] DIRECT FORMATION: Starting direct formation for user {user_id}")
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] Formation parameters:")
            logger.info(f"  • User ID: {user_id}")
            logger.info(f"  • Formation version: {self.formation_version}")
            
            # First check if user has any shards
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Quick shard count check...")
            shards_response = await get_shards(user_id, limit=1)
            
            if not shards_response.get("success"):
                error_msg = shards_response.get("error", "Unknown error")
                logger.error(f"❌ [FORMATION ORCHESTRATOR] Failed to check shards: {error_msg}")
                return {"success": False, "error": f"Failed to check user shards: {error_msg}"}
            
            if not shards_response.get("data"):
                logger.warning(f"⚠️ [FORMATION ORCHESTRATOR] No shards found for user {user_id}")
                return {
                    "success": True,
                    "triggered": False,
                    "reason": "no_shards",
                    "message": "User has no shards to form crystals from"
                }
            
            # Start formation
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] FORMATION TRIGGER: Starting formation run")
            
            formation_result = await self.start_formation_run(user_id, len(shards_response.get("data", [])))
            
            formation_trigger_duration = time.time() - formation_start_time
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] Formation trigger completed in {formation_trigger_duration:.2f}s")
            
            return {
                "success": True,
                "triggered": True,
                "formation_result": formation_result,
                "formation_trigger_duration": formation_trigger_duration
            }
            
        except Exception as e:
            total_duration = time.time() - formation_start_time
            logger.error(f"❌ [FORMATION ORCHESTRATOR] ORCHESTRATOR FAILED: Error triggering formation for user {user_id}")
            logger.error(f"  • Error: {str(e)}")
            logger.error(f"  • Duration before error: {total_duration:.2f}s")
            return {"success": False, "error": str(e), "duration_before_error": total_duration}

    async def start_formation_run(self, user_id: str, shard_count: int) -> Dict[str, any]:
        """
        Start a new formation run with full Convex tracking.
        GUARANTEES that formations are properly tracked even on failures.
        """
        run_id = None
        formation_run_start_time = time.time()
        
        try:
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] FORMATION RUN START: Starting formation run for user {user_id}")
            logger.info(f"  • User ID: {user_id}")
            logger.info(f"  • Shard count: {shard_count}")
            logger.info(f"  • Formation version: {self.formation_version}")
            
            # Step 1: Create formation run in Convex
            logger.info(f"📝 [FORMATION ORCHESTRATOR] Step 1: Creating formation run in Convex")
            convex_start_time = time.time()
            
            run_data = {
                "userId": user_id,
                "status": "running",
                "input_shard_count": shard_count,
                "trigger_type": "threshold_reached",  # Could be "periodic_refresh" for background jobs
                "started_at": int(datetime.now().timestamp() * 1000),  # Convex expects milliseconds
                "formation_version": self.formation_version
            }
            
            start_response = await start_formation(user_id, run_data)
            
            convex_duration = time.time() - convex_start_time
            
            if not start_response.success:
                error_msg = start_response.error or "Unknown error"
                logger.error(f"📝 [FORMATION ORCHESTRATOR] CONVEX FAILED: Failed to start formation run: {error_msg}")
                raise Exception(f"Failed to start formation run: {error_msg}")
            
            run_id = start_response.data
            logger.info(f"📝 [FORMATION ORCHESTRATOR] CONVEX SUCCESS: Formation run {run_id} started in {convex_duration:.2f}s")
            
            # Step 2: Run crystal formation pipeline
            logger.info(f"🔮 [FORMATION ORCHESTRATOR] Step 2: Executing formation pipeline for run {run_id}")
            pipeline_start_time = time.time()
            
            formation_result = await self.execute_formation_pipeline(user_id, run_id)
            
            pipeline_duration = time.time() - pipeline_start_time
            total_duration = time.time() - formation_run_start_time
            
            logger.info(f"🔮 [FORMATION ORCHESTRATOR] PIPELINE SUCCESS: Formation pipeline completed in {pipeline_duration:.2f}s")
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] FORMATION RUN COMPLETE: Total duration {total_duration:.2f}s")
            
            formation_result["convex_setup_duration"] = convex_duration
            formation_result["pipeline_duration"] = pipeline_duration
            formation_result["total_duration"] = total_duration
            
            return formation_result
            
        except Exception as e:
            failure_duration = time.time() - formation_run_start_time
            logger.error(f"❌ [FORMATION ORCHESTRATOR] FORMATION RUN FAILED: Formation run failed for user {user_id}")
            logger.error(f"  • Error: {str(e)}")
            logger.error(f"  • Run ID: {run_id}")
            logger.error(f"  • Duration before failure: {failure_duration:.2f}s")
            logger.error(f"  • Shard count: {shard_count}")
            
            # CRITICAL: Always mark run as failed if we have a run_id
            # NOTE: execute_formation_pipeline handles its own status updates in finally block,
            # so we only need to handle failures that happen before pipeline execution
            if run_id and "execute_formation_pipeline" not in str(e):
                logger.info(f"📝 [FORMATION ORCHESTRATOR] Marking run {run_id} as failed due to early failure")
                try:
                    await self.fail_formation_run(user_id, run_id, str(e))
                except Exception as fail_error:
                    logger.error(f"💥 [FORMATION ORCHESTRATOR] Failed to mark formation as failed: {str(fail_error)}")
                    # Emergency cleanup
                    try:
                        from app.convex_toolkit.api.formation_convex import mutate_formation_data
                        await mutate_formation_data(
                            operation="force_reset",
                            user_id=user_id,
                            reason=f"Emergency cleanup after fail_formation error: {str(fail_error)}",
                            maxToDelete=1
                        )
                        logger.warning(f"🚨 [FORMATION ORCHESTRATOR] Emergency cleanup completed for user {user_id}")
                    except Exception as emergency_error:
                        logger.error(f"💀 [FORMATION ORCHESTRATOR] Emergency cleanup failed: {str(emergency_error)}")
            
            return {
                "success": False, 
                "error": str(e), 
                "run_id": run_id,
                "failure_duration": failure_duration,
                "shard_count": shard_count
            }

    async def execute_formation_pipeline(self, user_id: str, run_id: str) -> Dict[str, any]:
        """
        Execute the crystal formation pipeline and update Convex with results.
        GUARANTEES that formation status is always updated, even on unexpected failures.
        """
        pipeline_start_time = time.time()
        crystals = []
        formation_stats = {}
        pipeline_error = None
        
        try:
            logger.info(f"🔮 [FORMATION ORCHESTRATOR] Executing formation pipeline for run {run_id}")
            
            # Step 1: Get user shards with detailed logging
            logger.info(f"📡 [FORMATION ORCHESTRATOR] ===== SHARD RETRIEVAL FOR FORMATION =====")
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Calling get_shards API for user {user_id}...")
            
            shards_response = await get_shards(user_id, limit=1000)
            
            # Log the raw response for debugging
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Raw API response type: {type(shards_response)}")
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Raw API response keys: {list(shards_response.keys()) if isinstance(shards_response, dict) else 'Not a dict'}")
            
            if not shards_response.get("success"):
                error_msg = shards_response.get("error", "Unknown error")
                logger.error(f"❌ [FORMATION ORCHESTRATOR] Failed to fetch shards: {error_msg}")
                logger.error(f"❌ [FORMATION ORCHESTRATOR] Full response: {shards_response}")
                raise Exception(f"Failed to fetch shards: {error_msg}")
            
            user_shards_data = shards_response.get("data", [])
            shard_count = len(user_shards_data)
            
            logger.info(f"📊 [FORMATION ORCHESTRATOR] ===== SHARD RETRIEVAL SUCCESS =====")
            logger.info(f"📊 [FORMATION ORCHESTRATOR] Total shards retrieved: {shard_count}")
            
            if not user_shards_data:
                logger.error(f"❌ [FORMATION ORCHESTRATOR] No shards found for formation")
                raise Exception("No shards found for formation")
            
            # Enhanced shard analysis for debugging
            if shard_count > 0:
                shard_dimensions = {}
                shard_sources = {}
                shard_confidence_levels = {}
                recent_shards = 0
                
                for i, shard in enumerate(user_shards_data[:10]):  # Log details for first 10 shards
                    shard_id = shard.get('_id', f'unknown_{i}')
                    dimension = shard.get('dimension', 'unknown')
                    source = shard.get('source', 'unknown')
                    confidence = shard.get('confidence_level', 'unknown')
                    creation_time = shard.get('_creationTime', 0)
                    
                    # Count by categories
                    shard_dimensions[dimension] = shard_dimensions.get(dimension, 0) + 1
                    shard_sources[source] = shard_sources.get(source, 0) + 1
                    shard_confidence_levels[confidence] = shard_confidence_levels.get(confidence, 0) + 1
                    
                    # Check if shard is recent (within last 24 hours)
                    if creation_time and (time.time() * 1000 - creation_time) < (24 * 60 * 60 * 1000):
                        recent_shards += 1
                    
                    logger.info(f"📊 [FORMATION ORCHESTRATOR] Shard {i+1}: ID={shard_id}, dimension={dimension}, source={source}, confidence={confidence}")
                
                logger.info(f"📊 [FORMATION ORCHESTRATOR] ===== SHARD ANALYSIS FOR FORMATION =====")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Dimensions distribution: {shard_dimensions}")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Sources distribution: {shard_sources}")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Confidence levels: {shard_confidence_levels}")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Recent shards (24h): {recent_shards}")
            
            # Convert to CrystalShard objects
            logger.info(f"🔄 [FORMATION ORCHESTRATOR] Converting {shard_count} shards to CrystalShard objects...")
            user_shards = [CrystalShard(**shard_data) for shard_data in user_shards_data]
            logger.info(f"✅ [FORMATION ORCHESTRATOR] Successfully converted shards to objects")
            
            # Step 2: Run formation pipeline with circuit breaker protection
            async def formation_pipeline_operation():
                return await complete_crystal_formation_pipeline(user_id, user_shards)
            
            def formation_pipeline_fallback():
                logger.warning(f"🔄 [FORMATION ORCHESTRATOR] Formation pipeline circuit breaker triggered, using fallback")
                # Return empty results as fallback
                return [], {
                    "clusters_formed": 0,
                    "crystals_created": 0,
                    "crystals_updated": 0,
                    "crystals_merged": 0,
                    "fallback_triggered": True,
                    "error": "Formation pipeline timed out or failed repeatedly",
                    "duration_seconds": time.time() - pipeline_start_time
                }
            
            crystals, formation_stats = await self.formation_circuit_breaker.call(
                func=formation_pipeline_operation,
                fallback=formation_pipeline_fallback
            )
            
            # Ensure formation_stats has duration
            if "duration_seconds" not in formation_stats:
                formation_stats["duration_seconds"] = time.time() - pipeline_start_time
            
            # Step 3: Complete formation run in Convex (this happens in finally block)
            logger.info(f"✅ [FORMATION ORCHESTRATOR] Formation pipeline execution completed successfully for run {run_id}")
            
            return {
                "success": True,
                "run_id": run_id,
                "crystals_created": len(crystals),
                "formation_stats": formation_stats
            }
            
        except Exception as e:
            pipeline_error = e
            logger.error(f"❌ [FORMATION ORCHESTRATOR] Pipeline execution failed for run {run_id}: {str(e)}")
            
            # Ensure we have formation stats even on failure
            if not formation_stats:
                formation_stats = {
                    "clusters_formed": 0,
                    "crystals_created": 0,
                    "crystals_updated": 0,
                    "crystals_merged": 0,
                    "crystals_failed": 0,
                    "error": str(e),
                    "duration_seconds": time.time() - pipeline_start_time
                }
            else:
                formation_stats["error"] = str(e)
                formation_stats["duration_seconds"] = time.time() - pipeline_start_time
            
            # Will be marked as failed in finally block
            raise
            
        finally:
            # CRITICAL: ALWAYS update formation status, regardless of success or failure
            try:
                total_duration = time.time() - pipeline_start_time
                formation_stats["duration_seconds"] = total_duration
                
                if pipeline_error:
                    # Mark as failed
                    logger.info(f"🔄 [FORMATION ORCHESTRATOR] FINALLY: Marking run {run_id} as FAILED due to: {str(pipeline_error)}")
                    await self.fail_formation_run(user_id, run_id, str(pipeline_error))
                else:
                    # Mark as completed
                    logger.info(f"🔄 [FORMATION ORCHESTRATOR] FINALLY: Marking run {run_id} as COMPLETED")
                    await self.complete_formation_run(user_id, run_id, crystals, formation_stats)
                    
            except Exception as status_update_error:
                # Last resort: log error but don't fail the entire operation
                logger.error(f"💥 [FORMATION ORCHESTRATOR] CRITICAL: Failed to update formation status for run {run_id}: {str(status_update_error)}")
                logger.error(f"💥 [FORMATION ORCHESTRATOR] This formation may remain in 'running' state and require manual cleanup")
                
                # Try one more time with force_reset as emergency cleanup
                try:
                    from app.convex_toolkit.api.formation_convex import mutate_formation_data
                    await mutate_formation_data(
                        operation="force_reset",
                        user_id=user_id,
                        reason=f"Emergency cleanup after status update failure: {str(status_update_error)}",
                        maxToDelete=1
                    )
                    logger.warning(f"🚨 [FORMATION ORCHESTRATOR] Emergency force_reset completed for user {user_id}")
                except Exception as emergency_error:
                    logger.error(f"💀 [FORMATION ORCHESTRATOR] EMERGENCY CLEANUP FAILED: {str(emergency_error)}")
                    logger.error(f"💀 [FORMATION ORCHESTRATOR] Formation {run_id} may require manual intervention")

    async def complete_formation_run(self, user_id: str, run_id: str, crystals: List, formation_stats: Dict):
        """
        Mark formation run as completed in Convex with results.
        """
        try:
            completion_data = {
                "status": "completed",
                "clusters_formed": formation_stats.get("clusters_formed", 0),
                "crystals_created": formation_stats.get("crystals_created", 0),
                "crystals_updated": formation_stats.get("crystals_updated", 0),
                "crystals_merged": formation_stats.get("crystals_merged", 0),
                "evolution_events": formation_stats.get("evolution_events", 0),
                "crystals_failed": formation_stats.get("crystals_failed", 0),
                "raw_crystals_generated": formation_stats.get("raw_crystals_generated", 0),
                "duration_ms": formation_stats.get("duration_seconds", 0) * 1000,  # Convert seconds to milliseconds
                "completed_at": time.time() * 1000  # Timestamp in milliseconds
            }
            
            complete_response = await complete_formation(user_id, run_id, completion_data)
            if not complete_response.success:
                logger.error(f"Failed to mark formation run {run_id} as completed: {complete_response.error}")
            else:
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Formation run {run_id} marked as completed")
                
        except Exception as e:
            logger.error(f"Error completing formation run {run_id}: {str(e)}")

    async def fail_formation_run(self, user_id: str, run_id: str, error_message: str):
        """
        Mark formation run as failed in Convex.
        ROBUST: Includes fallback mechanisms to ensure formation is marked as failed.
        """
        try:
            failure_data = {
                "status": "failed",
                "error_message": error_message[:500],  # Limit error message length
                "formation_version": self.formation_version,
                "completed_at": int(datetime.now().timestamp() * 1000),
                "duration_ms": int(datetime.now().timestamp() * 1000)  # Will be recalculated in Convex
            }
            
            fail_response = await fail_formation(user_id, run_id, failure_data)
            if not fail_response.success:
                error_msg = fail_response.error or "Unknown error occurred"
                logger.error(f"Failed to mark formation run {run_id} as failed: {error_msg}")
                
                # Fallback: Try to mark as failed using force_reset
                logger.warning(f"🔄 [FORMATION ORCHESTRATOR] Attempting fallback force_reset for failed formation {run_id}")
                try:
                    from app.convex_toolkit.api.formation_convex import mutate_formation_data
                    reset_response = await mutate_formation_data(
                        operation="force_reset",
                        user_id=user_id,
                        reason=f"Fallback after fail_formation failed: {error_msg}. Original error: {error_message[:200]}",
                        maxToDelete=1
                    )
                    if reset_response.get("success"):
                        logger.warning(f"🔄 [FORMATION ORCHESTRATOR] Fallback force_reset successful for user {user_id}")
                    else:
                        logger.error(f"💥 [FORMATION ORCHESTRATOR] Fallback force_reset also failed: {reset_response.get('error')}")
                except Exception as fallback_error:
                    logger.error(f"💥 [FORMATION ORCHESTRATOR] Fallback force_reset failed with exception: {str(fallback_error)}")
            else:
                logger.info(f"💥 [FORMATION ORCHESTRATOR] Formation run {run_id} marked as failed")
                
        except Exception as e:
            logger.error(f"Error failing formation run {run_id}: {str(e)}")
            
            # Last resort: Try direct force_reset
            logger.warning(f"🚨 [FORMATION ORCHESTRATOR] Last resort: Emergency force_reset for formation {run_id}")
            try:
                from app.convex_toolkit.api.formation_convex import mutate_formation_data
                await mutate_formation_data(
                    operation="force_reset",
                    user_id=user_id,
                    reason=f"Emergency force_reset after fail_formation exception: {str(e)}. Original error: {error_message[:200]}",
                    maxToDelete=1
                )
                logger.warning(f"🚨 [FORMATION ORCHESTRATOR] Emergency force_reset completed for user {user_id}")
            except Exception as emergency_error:
                logger.error(f"💀 [FORMATION ORCHESTRATOR] Emergency force_reset failed: {str(emergency_error)}")
                logger.error(f"💀 [FORMATION ORCHESTRATOR] Formation {run_id} may remain in 'running' state and require manual intervention")


    async def cleanup_stuck_formations(self, max_runtime_hours: int = 2) -> Dict[str, any]:
        """
        Cancel formations that have been running too long (recovery mechanism).
        """
        try:
            # This would need a query to find long-running formations
            # Implementation depends on having a query for formations by duration
            logger.info(f"🧹 [FORMATION ORCHESTRATOR] Cleaning up formations running longer than {max_runtime_hours} hours")
            
            # For now, return placeholder
            return {"success": True, "cleaned_up": 0}
            
        except Exception as e:
            logger.error(f"Error during cleanup: {str(e)}")
            return {"success": False, "error": str(e)}
    
    def get_circuit_breaker_metrics(self) -> Dict[str, Any]:
        """
        Get current circuit breaker metrics for monitoring.
        """
        return self.formation_circuit_breaker.get_metrics()
    
    async def reset_circuit_breaker(self) -> Dict[str, Any]:
        """
        Reset the circuit breaker to initial state (for admin/recovery purposes).
        """
        try:
            await self.formation_circuit_breaker.reset()
            logger.info("🔄 [FORMATION ORCHESTRATOR] Circuit breaker reset successfully")
            return {"success": True, "message": "Circuit breaker reset"}
        except Exception as e:
            logger.error(f"❌ [FORMATION ORCHESTRATOR] Failed to reset circuit breaker: {str(e)}")
            return {"success": False, "error": str(e)}
    
    def get_health_status(self) -> Dict[str, Any]:
        """
        Get overall health status including circuit breaker state.
        """
        cb_metrics = self.get_circuit_breaker_metrics()
        
        return {
            "formation_orchestrator": {
                "version": self.formation_version,
                "default_min_shards": self.default_min_shards,
                "default_cooldown_days": self.default_cooldown_days,
                "circuit_breaker": cb_metrics,
                "health": "healthy" if cb_metrics["state"] == "closed" else "degraded"
            }
        }


# Global orchestrator instance
formation_orchestrator = CrystalFormationOrchestrator()


# Convenience functions for external use
async def trigger_formation_for_user(user_id: str) -> Dict[str, any]:
    """
    Convenience function to trigger formation for a single user.
    """
    return await formation_orchestrator.trigger_formation_directly(user_id)


async def trigger_formation_for_users(user_ids: List[str]) -> Dict[str, any]:
    """
    Convenience function to trigger formation for multiple users.
    """
    results = {}
    for user_id in user_ids:
        try:
            result = await formation_orchestrator.trigger_formation_directly(user_id)
            results[user_id] = result
            # Add small delay to avoid overwhelming the system
            await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"Error processing user {user_id}: {str(e)}")
            results[user_id] = {"success": False, "error": str(e)}
    return results


def get_formation_circuit_breaker_metrics() -> Dict[str, Any]:
    """
    Convenience function to get circuit breaker metrics.
    """
    return formation_orchestrator.get_circuit_breaker_metrics()


async def reset_formation_circuit_breaker() -> Dict[str, Any]:
    """
    Convenience function to reset the circuit breaker.
    """
    return await formation_orchestrator.reset_circuit_breaker()


def get_formation_health_status() -> Dict[str, Any]:
    """
    Convenience function to get formation orchestrator health status.
    """
    return formation_orchestrator.get_health_status()
