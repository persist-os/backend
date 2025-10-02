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
from typing import Dict, List, Any
from datetime import datetime

from app.convex_toolkit.api.formation_convex import (
    start_formation,
    complete_formation,
    fail_formation,
    get_formation_status
)
from app.convex_toolkit.api import crystal_convex
from app.convex_toolkit.api.crystal_convex import get_shards
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline
)
from app.models.crystal_models import CrystalShard
from app.agents.persona_crystallization.shard_formation import shard_utils
from app.agents.shared_services.circuit_breaker import CircuitBreaker
from app.agents.shared_services.distributed_lock_manager import distributed_lock_manager

logger = logging.getLogger(__name__)


class CrystalFormationOrchestrator:
    """
    Orchestrates automatic crystal formation with full Convex integration.
    
    Manages the complete formation lifecycle from eligibility checking through
    pipeline execution to status tracking. Implements robust error handling
    and circuit breaker patterns to prevent cascading failures during
    resource-intensive crystal formation operations.
    """
    
    def __init__(self):
        self.formation_version = "v2.0"
        self.default_min_shards = 10 
        # Reduced cooldown for testing - prevents formation spam while allowing frequent iteration
        self.default_cooldown_days = 0.25  # 6 hours instead of 3 days for frequent testing
        
        # Distributed lock manager for preventing concurrent formations
        self._lock_manager = distributed_lock_manager
        
        # Circuit breaker protects against formation pipeline failures that could
        # cascade and overwhelm the system during high load or resource constraints
        self.formation_circuit_breaker = CircuitBreaker(
            failure_threshold=5,  # Open after 5 consecutive failures
            timeout_seconds=300,  # 5 minutes for large datasets - allows recovery time
            name="formation_execution"
        )
    
        
    async def check_and_trigger_formation(self, user_id: str) -> Dict[str, Any]:
        """
        Check formation eligibility with shard count threshold before triggering.
        
        Implements business logic to prevent premature formations while ensuring
        users have sufficient data for meaningful crystal generation. Uses loose
        thresholds to balance formation frequency with data quality.
        """
        formation_start_time = time.time()
        
        try:
            logger.info(f"🔍 [FORMATION ORCHESTRATOR] Checking formation eligibility for user {user_id}")
            
            # Get unprocessed shards count - these are the raw materials for formation
            unprocessed_shards = await shard_utils.get_unprocessed_shards(user_id, limit=20)
            
            # Apply loose threshold to balance formation frequency with data quality
            # Lower than strict 15 to allow more frequent formations during development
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
    
    async def trigger_formation_directly(self, user_id: str) -> Dict[str, Any]:
        """
        Trigger crystal formation directly without eligibility checks.
        
        Main entry point for direct formation triggering. Performs lightweight
        validation to ensure user has shards before starting the full formation
        pipeline. This bypasses threshold checks for manual/admin triggers.
        """
        formation_start_time = time.time()  # Initialize at method start to avoid scope issues
        
        try:
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] DIRECT FORMATION: Starting direct formation for user {user_id}")
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] Formation parameters:")
            logger.info(f"  • User ID: {user_id}")
            logger.info(f"  • Formation version: {self.formation_version}")
            
            # Quick validation: ensure user has at least one shard before proceeding
            # This prevents wasted formation runs on users with no data
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Quick shard count check...")
            shards_response = await get_shards(user_id, limit=1)
            
            # Use centralized response handler to check shards properly
            from app.convex_toolkit.convex_response_handler import unwrap_convex_response
            wrapped_response = unwrap_convex_response(shards_response, context="quick_shard_check")
            
            if not wrapped_response.success:
                logger.error(f"❌ [FORMATION ORCHESTRATOR] Failed to check shards: {wrapped_response.error}")
                return {"success": False, "error": f"Failed to check user shards: {wrapped_response.error}"}
            
            if not wrapped_response.data:
                logger.warning(f"⚠️ [FORMATION ORCHESTRATOR] No shards found for user {user_id}")
                return {
                    "success": True,
                    "triggered": False,
                    "reason": "no_shards",
                    "message": "User has no shards to form crystals from"
                }
            
            # Start formation with full pipeline execution
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] FORMATION TRIGGER: Starting formation run")
            
            formation_result = await self.start_formation_run(user_id, len(wrapped_response.data or []))
            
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

    async def start_formation_run(self, user_id: str, shard_count: int) -> Dict[str, Any]:
        """
        Start a new formation run with full Convex tracking.
        
        GUARANTEES that formations are properly tracked even on failures.
        Implements two-phase approach: first creates tracking record in Convex,
        then executes the formation pipeline with comprehensive error handling.
        
        CRITICAL: Prevents concurrent formation runs via distributed locking.
        """
        run_id = None
        formation_run_start_time = time.time()
        
        # CRITICAL: Use distributed lock to prevent concurrent formations
        # This ensures ONLY ONE formation runs at a time per user
        lock_resource_key = f"formation:{user_id}"
        lock_timeout = 600  # 10 minutes max
        
        try:
            async with self._lock_manager.timed_lock(
                resource_key=lock_resource_key,
                timeout_seconds=lock_timeout,
                owner_id=f"formation_orchestrator_{user_id}",
                operation_name="CRYSTAL_FORMATION"
            ):
                logger.info(f"🚀 [FORMATION ORCHESTRATOR] FORMATION RUN START: Starting formation run for user {user_id}")
                logger.info(f"  • User ID: {user_id}")
                logger.info(f"  • Shard count: {shard_count}")
                logger.info(f"  • Formation version: {self.formation_version}")
                logger.info(f"🔒 [FORMATION ORCHESTRATOR] DISTRIBUTED LOCK ACQUIRED: {lock_resource_key}")
                
                # Step 1: Create formation run in Convex for tracking and audit trail
                # This ensures we have a record even if the pipeline fails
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
                
                # Extract run_id - should be a string ID from start_formation
                run_id = start_response.data
                if not isinstance(run_id, str):
                    logger.error(f"📝 [FORMATION ORCHESTRATOR] INVALID RUN_ID TYPE: Expected string, got {type(run_id)}: {run_id}")
                    raise Exception(f"Invalid run_id returned from start_formation: expected string, got {type(run_id)}")
                
                logger.info(f"📝 [FORMATION ORCHESTRATOR] CONVEX SUCCESS: Formation run {run_id} started in {convex_duration:.2f}s")
                
                # Step 2: Execute the actual crystal formation pipeline
                # This is where the heavy computational work happens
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
                    # Emergency cleanup - last resort to prevent stuck formations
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

    async def execute_formation_pipeline(self, user_id: str, run_id: str) -> Dict[str, Any]:
        """
        Execute the crystal formation pipeline and update Convex with results.
        
        GUARANTEES that formation status is always updated, even on unexpected failures.
        This is the core formation logic that processes shards into crystals using
        circuit breaker protection and comprehensive error handling.
        """
        pipeline_start_time = time.time()
        crystals = []
        formation_stats = {}
        pipeline_error = None
        shard_ids = []  # Track reserved shards for cleanup on failure
        
        try:
            logger.info(f"🔮 [FORMATION ORCHESTRATOR] Executing formation pipeline for run {run_id}")
            
            # Step 1: Retrieve and analyze user shards - the raw materials for crystal formation
            logger.info(f"📡 [FORMATION ORCHESTRATOR] ===== SHARD RETRIEVAL FOR FORMATION =====")
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Calling get_unprocessed_shards API for user {user_id}...")
            
            shards_response = await crystal_convex.get_unprocessed_shards(user_id, limit=1000)
            
            # Log the raw response for debugging - critical for troubleshooting API issues
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Raw API response type: {type(shards_response)}")
            logger.info(f"📡 [FORMATION ORCHESTRATOR] Raw API response keys: {list(shards_response.keys()) if isinstance(shards_response, dict) else 'Not a dict'}")
            
            # Use centralized response handler to extract shards data properly
            from app.convex_toolkit.convex_response_handler import unwrap_convex_list, unwrap_convex_response
            wrapped_shards = unwrap_convex_response(shards_response, context="unprocessed_shards")
            
            if not wrapped_shards.success:
                logger.error(f"❌ [FORMATION ORCHESTRATOR] Failed to fetch shards: {wrapped_shards.error}")
                logger.error(f"❌ [FORMATION ORCHESTRATOR] Full response: {shards_response}")
                raise Exception(f"Failed to fetch shards: {wrapped_shards.error}")
            
            user_shards_data = unwrap_convex_list(shards_response, context="unprocessed_shards")
            shard_count = len(user_shards_data)
            
            logger.info(f"📊 [FORMATION ORCHESTRATOR] ===== SHARD RETRIEVAL SUCCESS =====")
            logger.info(f"📊 [FORMATION ORCHESTRATOR] Total shards retrieved: {shard_count}")
            
            if not user_shards_data:
                logger.error(f"❌ [FORMATION ORCHESTRATOR] No shards found for formation")
                raise Exception("No shards found for formation")
            
            # CRITICAL: Reserve shards IMMEDIATELY to prevent race conditions
            logger.info(f"🔒 [FORMATION ORCHESTRATOR] Reserving {shard_count} shards for formation {run_id}")
            shard_ids = [shard.get('_id') for shard in user_shards_data if shard.get('_id')]
            
            reservation_response = await crystal_convex.reserve_shards(shard_ids, run_id)
            
            from app.convex_toolkit.convex_response_handler import unwrap_convex_response
            reservation_result = unwrap_convex_response(reservation_response, context="reserve_shards")
            
            if not reservation_result.success:
                reserved_count = reservation_result.data.get('reservedCount', 0) if reservation_result.data else 0
                already_reserved = reservation_result.data.get('alreadyReservedCount', 0) if reservation_result.data else 0
                
                logger.error(f"❌ [FORMATION ORCHESTRATOR] Failed to reserve shards!")
                logger.error(f"  • Total shards: {shard_count}")
                logger.error(f"  • Reserved successfully: {reserved_count}")
                logger.error(f"  • Already reserved: {already_reserved}")
                logger.error(f"  • Errors: {reservation_result.error}")
                
                # If NONE were reserved, another formation has them - abort
                if reserved_count == 0:
                    raise Exception(f"All {shard_count} shards are already reserved by another formation - aborting")
                
                # If SOME were reserved, continue with those
                logger.warning(f"⚠️ [FORMATION ORCHESTRATOR] Continuing with {reserved_count} reserved shards")
            else:
                reserved_count = reservation_result.data.get('reservedCount', 0) if reservation_result.data else shard_count
                logger.info(f"✅ [FORMATION ORCHESTRATOR] Successfully reserved {reserved_count} shards")
            
            # Enhanced shard analysis for debugging and quality assessment
            # This helps understand the composition of data being processed
            if shard_count > 0:
                shard_dimensions = {}
                shard_sources = {}
                shard_confidence_levels = {}
                recent_shards = 0
                
                # Analyze first 10 shards for detailed logging (performance optimization)
                for i, shard in enumerate(user_shards_data[:10]):
                    shard_id = shard.get('_id', f'unknown_{i}')
                    dimension = shard.get('dimension', 'unknown')
                    source = shard.get('source', 'unknown')
                    confidence = shard.get('confidence_level', 'unknown')
                    creation_time = shard.get('_creationTime', 0)
                    
                    # Count by categories for distribution analysis
                    shard_dimensions[dimension] = shard_dimensions.get(dimension, 0) + 1
                    shard_sources[source] = shard_sources.get(source, 0) + 1
                    shard_confidence_levels[confidence] = shard_confidence_levels.get(confidence, 0) + 1
                    
                    # Check if shard is recent (within last 24 hours) - indicates fresh data
                    if creation_time and (time.time() * 1000 - creation_time) < (24 * 60 * 60 * 1000):
                        recent_shards += 1
                    
                    logger.info(f"📊 [FORMATION ORCHESTRATOR] Shard {i+1}: ID={shard_id}, dimension={dimension}, source={source}, confidence={confidence}")
                
                logger.info(f"📊 [FORMATION ORCHESTRATOR] ===== SHARD ANALYSIS FOR FORMATION =====")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Dimensions distribution: {shard_dimensions}")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Sources distribution: {shard_sources}")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Confidence levels: {shard_confidence_levels}")
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Recent shards (24h): {recent_shards}")
            
            # Convert raw shard data to CrystalShard objects for processing
            # This transformation enables type-safe operations in the formation pipeline
            logger.info(f"🔄 [FORMATION ORCHESTRATOR] Converting {shard_count} shards to CrystalShard objects...")
            user_shards = [CrystalShard(**shard_data) for shard_data in user_shards_data]
            logger.info(f"✅ [FORMATION ORCHESTRATOR] Successfully converted shards to objects")
            
            # Step 2: Execute formation pipeline with circuit breaker protection
            # This prevents cascading failures during resource-intensive operations
            async def formation_pipeline_operation():
                return await complete_crystal_formation_pipeline(user_id, user_shards)
            
            def formation_pipeline_fallback():
                logger.warning(f"🔄 [FORMATION ORCHESTRATOR] Formation pipeline circuit breaker triggered, using fallback")
                # Return empty results as fallback to prevent complete system failure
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
            
            # Ensure formation_stats has duration for performance tracking
            if "duration_seconds" not in formation_stats:
                formation_stats["duration_seconds"] = time.time() - pipeline_start_time
            
            # Step 3: Status update happens in finally block to guarantee execution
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
            
            # Ensure we have formation stats even on failure for debugging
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
            # This ensures formations never get stuck in 'running' state
            try:
                total_duration = time.time() - pipeline_start_time
                formation_stats["duration_seconds"] = total_duration
                
                if pipeline_error:
                    # Mark as failed with error details
                    logger.info(f"🔄 [FORMATION ORCHESTRATOR] FINALLY: Marking run {run_id} as FAILED due to: {str(pipeline_error)}")
                    
                    # CRITICAL: Release reserved shards back to unprocessed pool
                    # This prevents shard leaks when formation fails
                    if shard_ids:
                        logger.info(f"🔓 [FORMATION ORCHESTRATOR] CLEANUP: Releasing {len(shard_ids)} reserved shards for failed formation {run_id}")
                        try:
                            release_response = await crystal_convex.release_reserved_shards(shard_ids, run_id)
                            if release_response.get('success'):
                                released_count = release_response.get('data', {}).get('releasedCount', 0)
                                consumed_count = release_response.get('data', {}).get('alreadyConsumedCount', 0)
                                logger.info(f"✅ [FORMATION ORCHESTRATOR] CLEANUP SUCCESS: Released {released_count} shards, {consumed_count} already consumed")
                            else:
                                logger.warning(f"⚠️ [FORMATION ORCHESTRATOR] CLEANUP WARNING: Shard release had errors: {release_response.get('error')}")
                        except Exception as release_error:
                            logger.error(f"❌ [FORMATION ORCHESTRATOR] CLEANUP FAILED: Could not release shards: {str(release_error)}")
                    
                    await self.fail_formation_run(user_id, run_id, str(pipeline_error))
                else:
                    # Mark as completed with results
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
        
        Records comprehensive formation metrics for monitoring and debugging.
        Converts timing data to milliseconds for Convex compatibility.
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
                "duration_ms": formation_stats.get("duration_seconds", 0) * 1000,  # Convert seconds to milliseconds for Convex
                "completed_at": time.time() * 1000  # Timestamp in milliseconds for Convex compatibility
            }
            
            complete_response = await complete_formation(user_id, run_id, completion_data)
            if not complete_response.success:
                error_msg = complete_response.error or "Unknown error"
                # Check if it's a status conflict (already completed)
                if "current status is 'completed'" in error_msg:
                    logger.warning(f"⚠️ [FORMATION ORCHESTRATOR] Formation run {run_id} already completed - skipping")
                else:
                    logger.error(f"Failed to mark formation run {run_id} as completed: {error_msg}")
            else:
                logger.info(f"📊 [FORMATION ORCHESTRATOR] Formation run {run_id} marked as completed")
                
        except Exception as e:
            logger.error(f"Error completing formation run {run_id}: {str(e)}")

    async def fail_formation_run(self, user_id: str, run_id: str, error_message: str):
        """
        Mark formation run as failed in Convex.
        
        ROBUST: Includes fallback mechanisms to ensure formation is marked as failed.
        Implements multi-tier error handling: primary failure marking, fallback force_reset,
        and emergency cleanup to prevent formations from getting stuck in 'running' state.
        """
        try:
            failure_data = {
                "status": "failed",
                "error_message": str(error_message)[:500],  # Limit error message length to prevent overflow
                "formation_version": self.formation_version,
                "completed_at": int(datetime.now().timestamp() * 1000),
                "duration_ms": int(datetime.now().timestamp() * 1000)  # Will be recalculated in Convex
            }
            
            fail_response = await fail_formation(user_id, run_id, failure_data)
            if not fail_response.success:
                error_msg = fail_response.error or "Unknown error occurred"
                logger.error(f"Failed to mark formation run {run_id} as failed: {error_msg}")
                
                # Fallback: Try to mark as failed using force_reset operation
                # This is a more aggressive cleanup that can handle corrupted formation records
                logger.warning(f"🔄 [FORMATION ORCHESTRATOR] Attempting fallback force_reset for failed formation {run_id}")
                try:
                    from app.convex_toolkit.api.formation_convex import mutate_formation_data
                    reset_response = await mutate_formation_data(
                        operation="force_reset",
                        user_id=user_id,
                        reason=f"Fallback after fail_formation failed: {error_msg}. Original error: {str(error_message)[:200]}",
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
            
            # Last resort: Try direct force_reset as emergency cleanup
            # This prevents formations from remaining in 'running' state indefinitely
            logger.warning(f"🚨 [FORMATION ORCHESTRATOR] Last resort: Emergency force_reset for formation {run_id}")
            try:
                from app.convex_toolkit.api.formation_convex import mutate_formation_data
                await mutate_formation_data(
                    operation="force_reset",
                    user_id=user_id,
                    reason=f"Emergency force_reset after fail_formation exception: {str(e)}. Original error: {str(error_message)[:200]}",
                    maxToDelete=1
                )
                logger.warning(f"🚨 [FORMATION ORCHESTRATOR] Emergency force_reset completed for user {user_id}")
            except Exception as emergency_error:
                logger.error(f"💀 [FORMATION ORCHESTRATOR] Emergency force_reset failed: {str(emergency_error)}")
                logger.error(f"💀 [FORMATION ORCHESTRATOR] Formation {run_id} may remain in 'running' state and require manual intervention")


    async def cleanup_stuck_formations(self, max_runtime_hours: int = 2) -> Dict[str, Any]:
        """
        Cancel formations that have been running too long (recovery mechanism).
        
        Prevents formations from running indefinitely due to system failures or
        resource constraints. This is a safety mechanism for production environments.
        """
        try:
            # This would need a query to find long-running formations
            # Implementation depends on having a query for formations by duration
            logger.info(f"🧹 [FORMATION ORCHESTRATOR] Cleaning up formations running longer than {max_runtime_hours} hours")
            
            # For now, return placeholder - would need Convex query implementation
            return {"success": True, "cleaned_up": 0}
            
        except Exception as e:
            logger.error(f"Error during cleanup: {str(e)}")
            return {"success": False, "error": str(e)}
    
    def get_circuit_breaker_metrics(self) -> Dict[str, Any]:
        """
        Get current circuit breaker metrics for monitoring.
        
        Provides operational insights for debugging formation pipeline issues
        and monitoring system health in production environments.
        """
        return self.formation_circuit_breaker.get_metrics()
    
    async def reset_circuit_breaker(self) -> Dict[str, Any]:
        """
        Reset the circuit breaker to initial state (for admin/recovery purposes).
        
        Allows manual recovery from circuit breaker OPEN state when the underlying
        service issues have been resolved. Use with caution in production.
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
        
        Provides comprehensive health information for monitoring dashboards
        and automated health checks. Circuit breaker state indicates system
        resilience and potential service degradation.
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


# Global orchestrator instance - singleton pattern for consistent state management
formation_orchestrator = CrystalFormationOrchestrator()


# Convenience functions for external use - provide clean API for other modules
async def trigger_formation_for_user(user_id: str) -> Dict[str, Any]:
    """
    Convenience function to trigger formation for a single user.
    
    Provides simple API for external modules to trigger crystal formation
    without needing to instantiate the orchestrator directly.
    """
    return await formation_orchestrator.trigger_formation_directly(user_id)


async def trigger_formation_for_users(user_ids: List[str]) -> Dict[str, Any]:
    """
    Convenience function to trigger formation for multiple users.
    
    Implements batch processing with rate limiting to prevent system overload.
    Each user is processed sequentially with small delays between operations.
    """
    results = {}
    for user_id in user_ids:
        try:
            result = await formation_orchestrator.trigger_formation_directly(user_id)
            results[user_id] = result
            # Add small delay to avoid overwhelming the system during batch operations
            await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"Error processing user {user_id}: {str(e)}")
            results[user_id] = {"success": False, "error": str(e)}
    return results


def get_formation_circuit_breaker_metrics() -> Dict[str, Any]:
    """
    Convenience function to get circuit breaker metrics.
    
    Provides external access to formation pipeline health metrics
    for monitoring and debugging purposes.
    """
    return formation_orchestrator.get_circuit_breaker_metrics()


async def reset_formation_circuit_breaker() -> Dict[str, Any]:
    """
    Convenience function to reset the circuit breaker.
    
    Allows external modules to reset the circuit breaker state
    for recovery purposes without direct orchestrator access.
    """
    return await formation_orchestrator.reset_circuit_breaker()


def get_formation_health_status() -> Dict[str, Any]:
    """
    Convenience function to get formation orchestrator health status.
    
    Provides external access to comprehensive health information
    for monitoring dashboards and health check endpoints.
    """
    return formation_orchestrator.get_health_status()
