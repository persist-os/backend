"""
Crystal Formation Orchestrator

Manages automated crystal formation with Convex tracking, distributed locking,
and circuit breaker protection.
"""

import asyncio
import logging
import time
from typing import Dict, List, Any, Optional, Required, Tuple
from datetime import datetime

from app.convex_toolkit.api.formation_convex import (
    start_formation,
    complete_formation,
    fail_formation,
    get_formation_status
)
from app.convex_toolkit.api import crystal_convex, shard_convex
# Note: No longer need unwrap_convex_response/unwrap_convex_list since formation_convex functions return ConvexResponse objects
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline
)
from app.agents.persona_crystallization.crystal_formation.formation_helpers import validate_shard_requirements
from app.models.shard_models import CrystalShard
from app.agents.persona_crystallization.shard_formation import shard_utils
from app.agents.shared_services.circuit_breaker import CircuitBreaker
from app.agents.shared_services.distributed_lock_manager import distributed_lock_manager
from app.background_jobs.crystal_thresholds_mab import get_formation_threshold

logger = logging.getLogger(__name__)


class CrystalFormationOrchestrator:
    """Orchestrates crystal formation with distributed locking and circuit breaker protection."""
    
    def __init__(self):
        self.formation_version = "v2.0"
        self.default_min_shards = 10
        self.default_cooldown_days = 0.25  # 6 hours
        self._lock_manager = distributed_lock_manager
        self.formation_circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            timeout_seconds=300,
            name="formation_execution"
        )
    
        
    async def check_and_trigger_formation(self, user_id: str) -> Dict[str, Any]:
        """
        Check shard threshold and trigger formation if eligible.
        
        Activity-based triggering: Uses MAB to learn optimal shard count threshold per user.
        """
        try:
            # Get ALL unprocessed shards (large limit to get accurate count)
            unprocessed_shards = await shard_utils.get_unprocessed_shards(user_id, limit=1000)
            
            # Use MAB to get optimal threshold for this user
            min_shards_required, formation_decision_id = await get_formation_threshold(user_id)
            
            # Validate shard requirements and get embeddings ONCE
            valid, error_message, embeddings_response = await validate_shard_requirements(user_id=user_id, working_shards=unprocessed_shards, min_shards=min_shards_required)

            if valid and embeddings_response:
                # Convert embeddings response to dict for easy lookup
                embeddings_dict = {}
                if embeddings_response.success and embeddings_response.data:
                    embeddings_dict = {
                        item["contentId"]: item["embedding"]
                        for item in embeddings_response.data
                        if "contentId" in item and "embedding" in item
                    }
                
                return await self.trigger_formation_directly(user_id, formation_decision_id, embeddings_dict, unprocessed_shards)
            
            return {
                "success": False,
                "triggered": False,
                "reason": "invalid_shards",
                "shard_count": len(unprocessed_shards),
                "required": min_shards_required,
                "mab_decision_id": formation_decision_id,
                "error": error_message
            }
            
        except Exception as e:
            logger.error(f"[FORMATION] Eligibility check failed for {user_id}: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    async def _cleanup_stale_formations(self, user_id: str) -> None:
        """
        STRUCTURAL FIX: Clean up stale formations before starting new ones.
        
        This prevents the "current status is 'failed', expected 'running'" error
        by ensuring no stale formations exist before creating new ones.
        """
        try:
            from app.convex_toolkit.api.formation_convex import mutate_formation_data
            
            # Clean up any stale formations (older than 5 minutes)
            cleanup_response = await mutate_formation_data(
                operation="cleanup_stale",
                user_id=user_id,
                timeoutMinutes=5,
                maxToDelete=10
            )
            
            if cleanup_response.success:
                cleaned_count = cleanup_response.data.get("cleanedCount", 0)
                if cleaned_count > 0:
                    logger.info(f"[FORMATION] Cleaned up {cleaned_count} stale formations for user {user_id}")
            else:
                logger.warning(f"[FORMATION] Failed to cleanup stale formations: {cleanup_response.error}")
                
        except Exception as e:
            logger.warning(f"[FORMATION] Error during stale formation cleanup: {str(e)}")
            # Don't fail the entire operation - cleanup is best effort
    
    async def trigger_formation_directly(
        self, 
        user_id: str, 
        mab_decision_id: Required[str],
        embeddings_response: Required[Dict[str, Any]],
        unprocessed_shards: Required[List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
        """
        Trigger crystal formation with full Convex tracking and distributed locking.
        
        STRUCTURAL FIX: Prevents concurrent formations via distributed lock AND automatic cleanup.
        Creates Convex tracking record before executing pipeline.
        """
        run_id = None
        start_time = time.time()
        lock_resource_key = f"formation:{user_id}"
        
        try:
            async with self._lock_manager.timed_lock(
                resource_key=lock_resource_key,
                timeout_seconds=600,
                owner_id=f"formation_orchestrator_{user_id}",
                operation_name="CRYSTAL_FORMATION"
            ):
                logger.info(f"[FORMATION] Starting formation for {user_id}")
                
                # STRUCTURAL FIX: Clean up stale formations FIRST
                await self._cleanup_stale_formations(user_id)

                shard_count = len(unprocessed_shards)

                # Create Convex tracking record
                run_data = {
                    "userId": user_id,
                    "status": "running",
                    "input_shard_count": shard_count,
                    "trigger_type": "threshold_reached",
                    "started_at": int(datetime.now().timestamp() * 1000),
                    "formation_version": self.formation_version
                }
                
                start_response = await start_formation(user_id, run_data)
                
                if not start_response.success:
                    raise Exception(f"Failed to start formation run: {start_response.error}")
                
                run_id = start_response.data
                if not isinstance(run_id, str):
                    raise Exception(f"Invalid run_id type: expected string, got {type(run_id)}")
                
                # Execute pipeline with pre-fetched data
                formation_result = await self.execute_formation_pipeline(user_id, run_id, unprocessed_shards, embeddings_response)
                
                duration = time.time() - start_time
                logger.info(
                    f"[FORMATION] Completed for {user_id} | run={run_id} | "
                    f"crystals={formation_result.get('crystals_created', 0)} | {duration:.1f}s"
                )
                
                formation_result["total_duration"] = duration
                formation_result["mab_decision_id"] = mab_decision_id
                
                # Schedule MAB reward job if applicable
                if mab_decision_id and formation_result.get("success", False):
                    try:
                        from app.background_jobs.redis_job_queue import enqueue_job
                        await enqueue_job(
                            job_type="formation_mab_reward",
                            user_id=user_id,
                            job_data={
                                "decision_id": mab_decision_id,
                                "formation_run_id": run_id
                            },
                            delay_seconds=300
                        )
                    except Exception as job_error:
                        logger.warning(f"[FORMATION_MAB] Failed to schedule reward job: {str(job_error)}")
                
                return {
                    "success": True,
                    "triggered": True,
                    "formation_result": formation_result
                }
            
        except Exception as e:
            duration = time.time() - start_time
            logger.error(f"[FORMATION] Failed for {user_id} | run={run_id} | {duration:.1f}s: {str(e)}", exc_info=True)
            
            # Mark as failed if we have a run_id and pipeline hasn't handled it
            if run_id and "execute_formation_pipeline" not in str(e):
                try:
                    await self.fail_formation_run(user_id, run_id, str(e))
                except Exception as fail_error:
                    logger.error(f"[FORMATION] Failed to mark as failed, attempting force reset: {str(fail_error)}", exc_info=True)
                    try:
                        from app.convex_toolkit.api.formation_convex import mutate_formation_data
                        await mutate_formation_data(
                            operation="force_reset",
                            user_id=user_id,
                            reason=f"Emergency cleanup: {str(fail_error)}",
                            maxToDelete=1
                        )
                    except Exception as emergency_error:
                        logger.error(f"[FORMATION] Emergency cleanup failed: {str(emergency_error)}", exc_info=True)
            
            return {
                "success": False, 
                "error": str(e), 
                "run_id": run_id,
                "duration": duration
            }

    async def execute_formation_pipeline(self, user_id: str, run_id: str, unprocessed_shards: List[Dict[str, Any]], embeddings_dict: Dict[str, List[float]]) -> Dict[str, Any]:
        """Execute crystal formation pipeline with pre-fetched data and circuit breaker protection."""
        start_time = time.time()
        crystals = []
        formation_stats = {}
        pipeline_error = None
        
        try:
            # Convert shard data to CrystalShard objects (no additional fetching needed!)
            user_shards = [CrystalShard(**shard_data) for shard_data in unprocessed_shards]
            
            # Execute formation pipeline with circuit breaker protection - pass embeddings!
            crystals, formation_stats = await self.formation_circuit_breaker.call(
                func=lambda: complete_crystal_formation_pipeline(user_id, user_shards, embeddings_dict),
                fallback=lambda: self._get_fallback_stats(start_time, user_id)
            )
            
            if "duration_seconds" not in formation_stats:
                formation_stats["duration_seconds"] = time.time() - start_time
            
            return {
                "success": True,
                "run_id": run_id,
                "crystals_created": len(crystals),
                "formation_stats": formation_stats
            }
            
        except Exception as e:
            pipeline_error = e
            logger.error(f"[FORMATION] Pipeline failed for {run_id}: {str(e)}", exc_info=True)
            
            if not formation_stats:
                formation_stats = {
                    "clusters_formed": 0,
                    "crystals_created": 0,
                    "error": str(e),
                    "duration_seconds": time.time() - start_time
                }
            else:
                formation_stats["error"] = str(e)
                formation_stats["duration_seconds"] = time.time() - start_time
            
            raise
            
        finally:
            # CRITICAL: Always update formation status
            try:
                formation_stats["duration_seconds"] = time.time() - start_time
                
                if pipeline_error:
                    await self.fail_formation_run(user_id, run_id, str(pipeline_error))
                else:
                    await self.complete_formation_run(user_id, run_id, crystals, formation_stats)
                    
            except Exception as status_update_error:
                logger.error(f"[FORMATION] Failed to update status for {run_id}: {str(status_update_error)}", exc_info=True)
                
                # Emergency cleanup
                try:
                    from app.convex_toolkit.api.formation_convex import mutate_formation_data
                    await mutate_formation_data(
                        operation="force_reset",
                        user_id=user_id,
                        reason=f"Emergency cleanup: {str(status_update_error)}",
                        maxToDelete=1
                    )
                    logger.warning(f"[FORMATION] Emergency force_reset completed for {user_id}")
                except Exception as emergency_error:
                    logger.error(f"[FORMATION] Emergency cleanup failed for {run_id}: {str(emergency_error)}", exc_info=True)

    def _get_fallback_stats(self, start_time: float, user_id: str) -> Tuple[List, Dict[str, Any]]:
        """Get fallback stats when circuit breaker triggers."""
        logger.warning(f"[FORMATION] Circuit breaker triggered for {user_id}")
        return [], {
            "clusters_formed": 0,
            "crystals_created": 0,
            "crystals_updated": 0,
            "crystals_merged": 0,
            "fallback_triggered": True,
            "error": "Formation pipeline timed out or failed repeatedly",
            "duration_seconds": time.time() - start_time
        }

    async def complete_formation_run(self, user_id: str, run_id: str, crystals: List, formation_stats: Dict):
        """Mark formation run as completed in Convex."""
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
                "duration_ms": formation_stats.get("duration_seconds", 0) * 1000,
                "completed_at": time.time() * 1000
            }
            
            complete_response = await complete_formation(user_id, run_id, completion_data)
            if not complete_response.success:
                error_msg = complete_response.error or "Unknown error"
                if "current status is 'completed'" not in error_msg:
                    logger.error(f"[FORMATION] Failed to mark {run_id} as completed: {error_msg}")
                
        except Exception as e:
            logger.error(f"[FORMATION] Error completing {run_id}: {str(e)}", exc_info=True)

    async def fail_formation_run(self, user_id: str, run_id: str, error_message: str):
        """Mark formation run as failed with fallback mechanisms."""
        try:
            failure_data = {
                "status": "failed",
                "error_message": str(error_message)[:500],
                "formation_version": self.formation_version,
                "completed_at": int(datetime.now().timestamp() * 1000),
                "duration_ms": int(datetime.now().timestamp() * 1000)
            }
            
            fail_response = await fail_formation(user_id, run_id, failure_data)
            if not fail_response.success:
                error_msg = fail_response.error or "Unknown error"
                logger.error(f"[FORMATION] Failed to mark {run_id} as failed: {error_msg}")
                
                # Fallback: force_reset
                try:
                    from app.convex_toolkit.api.formation_convex import mutate_formation_data
                    reset_response = await mutate_formation_data(
                        operation="force_reset",
                        user_id=user_id,
                        reason=f"Fallback: {error_msg}. Original: {str(error_message)[:200]}",
                        maxToDelete=1
                    )
                    if not reset_response.success:
                        logger.error(f"[FORMATION] Fallback force_reset failed: {reset_response.error}", exc_info=True)
                except Exception as fallback_error:
                    logger.error(f"[FORMATION] Fallback exception: {str(fallback_error)}", exc_info=True)
                
        except Exception as e:
            logger.error(f"[FORMATION] Error failing {run_id}: {str(e)}", exc_info=True)
            
            # Emergency cleanup
            try:
                from app.convex_toolkit.api.formation_convex import mutate_formation_data
                await mutate_formation_data(
                    operation="force_reset",
                    user_id=user_id,
                    reason=f"Emergency: {str(e)}. Original: {str(error_message)[:200]}",
                    maxToDelete=1
                )
            except Exception as emergency_error:
                logger.error(f"[FORMATION] Emergency cleanup failed for {run_id}: {str(emergency_error)}", exc_info=True)


    async def cleanup_stuck_formations(self, max_runtime_hours: int = 2) -> Dict[str, Any]:
        """Cancel formations running longer than max_runtime_hours (requires Convex query)."""
        try:
            return {"success": True, "cleaned_up": 0}
        except Exception as e:
            logger.error(f"[FORMATION] Cleanup error: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    def get_circuit_breaker_metrics(self) -> Dict[str, Any]:
        """Get circuit breaker metrics for monitoring."""
        return self.formation_circuit_breaker.get_metrics()
    
    async def reset_circuit_breaker(self) -> Dict[str, Any]:
        """Reset circuit breaker to initial state."""
        try:
            await self.formation_circuit_breaker.reset()
            return {"success": True, "message": "Circuit breaker reset"}
        except Exception as e:
            logger.error(f"[FORMATION] Circuit breaker reset failed: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    def get_health_status(self) -> Dict[str, Any]:
        """Get health status including circuit breaker state."""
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


# Convenience functions
async def trigger_formation_for_user(user_id: str) -> Dict[str, Any]:
    """Trigger formation for a single user."""
    return await formation_orchestrator.check_and_trigger_formation(user_id)


async def trigger_formation_for_users(user_ids: List[str]) -> Dict[str, Any]:
    """Trigger formation for multiple users with rate limiting."""
    results = {}
    for user_id in user_ids:
        try:
            result = await formation_orchestrator.check_and_trigger_formation(user_id)
            results[user_id] = result
            await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"[FORMATION] Error processing {user_id}: {str(e)}", exc_info=True)
            results[user_id] = {"success": False, "error": str(e)}
    return results


def get_formation_circuit_breaker_metrics() -> Dict[str, Any]:
    """Get circuit breaker metrics."""
    return formation_orchestrator.get_circuit_breaker_metrics()


async def reset_formation_circuit_breaker() -> Dict[str, Any]:
    """Reset circuit breaker state."""
    return await formation_orchestrator.reset_circuit_breaker()


def get_formation_health_status() -> Dict[str, Any]:
    """Get formation orchestrator health status."""
    return formation_orchestrator.get_health_status()
