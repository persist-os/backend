"""
Crystal Formation Orchestrator

Manages automated crystal formation with Convex tracking, distributed locking,
and circuit breaker protection.
"""

import asyncio
import logging
import time
from typing import Dict, List, Any, Optional
from datetime import datetime

from app.convex_toolkit.api.formation_convex import (
    start_formation,
    complete_formation,
    fail_formation,
    get_formation_status
)
from app.convex_toolkit.api import crystal_convex, shard_convex
from app.convex_toolkit.convex_response_handler import unwrap_convex_response, unwrap_convex_list
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline
)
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
            
            logger.info(
                f"[FORMATION] Threshold check - user {user_id}: "
                f"{len(unprocessed_shards)} shards (need {min_shards_required})"
            )
            
            if len(unprocessed_shards) < min_shards_required:
                return {
                    "success": True,
                    "triggered": False,
                    "reason": "insufficient_shards",
                    "shard_count": len(unprocessed_shards),
                    "required": min_shards_required,
                    "mab_decision_id": formation_decision_id
                }
            
            # CRITICAL: Verify that shards have embeddings before triggering formation
            logger.info(f"[FORMATION] Verifying shards have embeddings before formation - user: {user_id}")
            shards_with_embeddings = await self._verify_shards_have_embeddings(user_id, unprocessed_shards)
            
            if shards_with_embeddings < len(unprocessed_shards):
                missing_embeddings = len(unprocessed_shards) - shards_with_embeddings
                logger.error(f"[FORMATION] ❌ CRITICAL: {missing_embeddings} shards missing embeddings - formation cannot proceed")
                return {
                    "success": False,
                    "triggered": False,
                    "reason": "missing_embeddings",
                    "shard_count": len(unprocessed_shards),
                    "shards_with_embeddings": shards_with_embeddings,
                    "missing_embeddings": missing_embeddings,
                    "mab_decision_id": formation_decision_id
                }
            
            logger.info(f"[FORMATION] ✅ All {len(unprocessed_shards)} shards have embeddings - proceeding with formation")
            return await self.trigger_formation_directly(user_id, formation_decision_id)
            
        except Exception as e:
            logger.error(f"[FORMATION] Eligibility check failed for {user_id}: {str(e)}")
            return {"success": False, "error": str(e)}
    
    async def _verify_shards_have_embeddings(self, user_id: str, shards: List) -> int:
        """
        Verify that shards have embeddings in the database.
        
        Args:
            user_id: User identifier
            shards: List of shard objects
            
        Returns:
            Number of shards that have embeddings
        """
        try:
            # Extract shard IDs
            shard_ids = []
            for shard in shards:
                convex_id = getattr(shard, 'convex_id', None)
                if convex_id:
                    shard_ids.append(convex_id)
            
            if not shard_ids:
                logger.warning(f"[FORMATION] No shard IDs found for verification - user: {user_id}")
                return 0
            
            # Check embeddings in database
            from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
            
            response = await get_embeddings_by_content_ids(
                user_id=user_id,
                content_type="shard",
                content_ids=shard_ids
            )
            
            if response.success:
                embeddings_count = len(response.data or [])
                logger.info(f"[FORMATION] Embedding verification: {embeddings_count}/{len(shard_ids)} shards have embeddings")
                return embeddings_count
            else:
                logger.error(f"[FORMATION] Failed to verify embeddings: {response.error}")
                return 0
                
        except Exception as e:
            logger.error(f"[FORMATION] Error verifying shard embeddings: {str(e)}")
            return 0
    
    async def trigger_formation_directly(
        self, 
        user_id: str, 
        mab_decision_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Trigger crystal formation with full Convex tracking and distributed locking.
        
        CRITICAL: Prevents concurrent formations via distributed lock.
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
                
                # Get shard count for Convex tracking
                shards_response = await shard_convex.get_unprocessed_shards(user_id, limit=1000)
                wrapped_shards = unwrap_convex_response(shards_response, context="unprocessed_shards")
                
                if not wrapped_shards.success:
                    raise Exception(f"Failed to fetch shards: {wrapped_shards.error}")
                
                user_shards_data = unwrap_convex_list(shards_response, context="unprocessed_shards")
                shard_count = len(user_shards_data)
                
                if shard_count == 0:
                    return {
                        "success": True,
                        "triggered": False,
                        "reason": "no_shards"
                    }
                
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
                
                # Execute pipeline
                formation_result = await self.execute_formation_pipeline(user_id, run_id)
                
                duration = time.time() - start_time
                logger.info(
                    f"[FORMATION] Completed for {user_id} | run={run_id} | "
                    f"crystals={formation_result.get('crystals_created', 0)} | {duration:.1f}s"
                )
                
                formation_result["total_duration"] = duration
                formation_result["mab_decision_id"] = mab_decision_id
                
                # Schedule MAB reward job if applicable
                if mab_decision_id and unwrap_convex_response(formation_result, context="formation_result").success:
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
            logger.error(f"[FORMATION] Failed for {user_id} | run={run_id} | {duration:.1f}s: {str(e)}")
            
            # Mark as failed if we have a run_id and pipeline hasn't handled it
            if run_id and "execute_formation_pipeline" not in str(e):
                try:
                    await self.fail_formation_run(user_id, run_id, str(e))
                except Exception as fail_error:
                    logger.error(f"[FORMATION] Failed to mark as failed, attempting force reset: {str(fail_error)}")
                    try:
                        from app.convex_toolkit.api.formation_convex import mutate_formation_data
                        await mutate_formation_data(
                            operation="force_reset",
                            user_id=user_id,
                            reason=f"Emergency cleanup: {str(fail_error)}",
                            maxToDelete=1
                        )
                    except Exception as emergency_error:
                        logger.error(f"[FORMATION] Emergency cleanup failed: {str(emergency_error)}")
            
            return {
                "success": False, 
                "error": str(e), 
                "run_id": run_id,
                "duration": duration
            }

    async def execute_formation_pipeline(self, user_id: str, run_id: str) -> Dict[str, Any]:
        """Execute crystal formation pipeline with circuit breaker protection."""
        start_time = time.time()
        crystals = []
        formation_stats = {}
        pipeline_error = None
        
        try:
            # Retrieve shards
            shards_response = await crystal_convex.get_unprocessed_shards(user_id, limit=1000)
            wrapped_shards = unwrap_convex_response(shards_response, context="unprocessed_shards")
            
            if not wrapped_shards.success:
                raise Exception(f"Failed to fetch shards: {wrapped_shards.error}")
            
            user_shards_data = unwrap_convex_list(shards_response, context="unprocessed_shards")
            
            if not user_shards_data:
                raise Exception("No shards found for formation")
            
            user_shards = [CrystalShard(**shard_data) for shard_data in user_shards_data]
            
            # Execute formation pipeline with circuit breaker protection
            async def formation_pipeline_operation():
                return await complete_crystal_formation_pipeline(user_id, user_shards)
            
            def formation_pipeline_fallback():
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
            
            crystals, formation_stats = await self.formation_circuit_breaker.call(
                func=formation_pipeline_operation,
                fallback=formation_pipeline_fallback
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
            logger.error(f"[FORMATION] Pipeline failed for {run_id}: {str(e)}")
            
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
                logger.error(f"[FORMATION] Failed to update status for {run_id}: {str(status_update_error)}")
                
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
                    logger.error(f"[FORMATION] Emergency cleanup failed for {run_id}: {str(emergency_error)}")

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
            logger.error(f"[FORMATION] Error completing {run_id}: {str(e)}")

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
                    reset_unwrapped = unwrap_convex_response(reset_response, context="reset_response")
                    if not reset_unwrapped.success:
                        logger.error(f"[FORMATION] Fallback force_reset failed: {reset_unwrapped.error}")
                except Exception as fallback_error:
                    logger.error(f"[FORMATION] Fallback exception: {str(fallback_error)}")
                
        except Exception as e:
            logger.error(f"[FORMATION] Error failing {run_id}: {str(e)}")
            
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
                logger.error(f"[FORMATION] Emergency cleanup failed for {run_id}: {str(emergency_error)}")


    async def cleanup_stuck_formations(self, max_runtime_hours: int = 2) -> Dict[str, Any]:
        """Cancel formations running longer than max_runtime_hours (requires Convex query)."""
        try:
            return {"success": True, "cleaned_up": 0}
        except Exception as e:
            logger.error(f"[FORMATION] Cleanup error: {str(e)}")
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
            logger.error(f"[FORMATION] Circuit breaker reset failed: {str(e)}")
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
    return await formation_orchestrator.trigger_formation_directly(user_id)


async def trigger_formation_for_users(user_ids: List[str]) -> Dict[str, Any]:
    """Trigger formation for multiple users with rate limiting."""
    results = {}
    for user_id in user_ids:
        try:
            result = await formation_orchestrator.trigger_formation_directly(user_id)
            results[user_id] = result
            await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"[FORMATION] Error processing {user_id}: {str(e)}")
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
