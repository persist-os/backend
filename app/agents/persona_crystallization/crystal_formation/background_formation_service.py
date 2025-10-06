"""
Background Formation Service

Provides periodic background checking and triggering of crystal formations.
Integrates with the formation orchestrator to automate the crystal formation process.

This service should be called periodically (e.g., every hour) to check for users
who are eligible for crystal formation and trigger the process automatically.
"""

import asyncio
import logging
from typing import List, Dict
from datetime import datetime

from app.convex_toolkit.api.formation_convex import query_formation_data
from app.agents.persona_crystallization.crystal_formation.formation_orchestrator import formation_orchestrator

logger = logging.getLogger(__name__)

class BackgroundFormationService:
    """Service for automatically triggering crystal formations in the background."""
    
    def __init__(self):
        self.max_users_per_batch = 50
        self.processing_delay_seconds = 0.5  # Delay between user processing to avoid overwhelming
        self.check_interval_hours = 5  # Run every 5 hours to complement 6-hour manual cooldown
        self.enabled = True  # ENABLED for automatic crystal formations
        
    async def run_formation_check_cycle(self) -> Dict[str, any]:
        """
        Run a complete formation check cycle for all eligible users.
        
        This is the main entry point for background formation processing.
        """
        if not self.enabled:
            logger.info("🔄 [BACKGROUND FORMATION] Service disabled - skipping formation check cycle")
            return {
                "success": True,
                "users_processed": 0,
                "formations_triggered": 0,
                "duration_seconds": 0,
                "message": "Background formation service is disabled"
            }
        
        start_time = datetime.now()
        logger.info(f"🔄 [BACKGROUND FORMATION] Starting formation check cycle at {start_time}")
        
        try:
            # Step 1: Get users who might be eligible for formation
            candidate_users = await self.get_formation_candidate_users()
            
            if not candidate_users:
                logger.info("🔄 [BACKGROUND FORMATION] No candidate users found")
                return {
                    "success": True,
                    "users_processed": 0,
                    "formations_triggered": 0,
                    "duration_seconds": (datetime.now() - start_time).total_seconds()
                }
            
            logger.info(f"🔄 [BACKGROUND FORMATION] Found {len(candidate_users)} candidate users")
            
            # Step 2: Process users in batches
            results = await self.process_users_in_batches(candidate_users)
            
            # Step 3: Aggregate results
            total_processed = len(results)
            formations_triggered = sum(1 for r in results.values() if r.get("triggered", False))
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            logger.info(
                f"✅ [BACKGROUND FORMATION] Cycle completed: "
                f"{formations_triggered}/{total_processed} formations triggered "
                f"in {duration:.2f}s"
            )
            
            return {
                "success": True,
                "users_processed": total_processed,
                "formations_triggered": formations_triggered,
                "duration_seconds": duration,
                "results": results
            }
            
        except Exception as e:
            logger.error(f"❌ [BACKGROUND FORMATION] Cycle failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "duration_seconds": (datetime.now() - start_time).total_seconds()
            }

    async def get_formation_candidate_users(self) -> List[str]:
        """
        Get list of users who might be eligible for formation.
        
        This queries for users who have sufficient shards and haven't had
        a recent formation run.
        """
        try:
            logger.info("🔍 [BACKGROUND FORMATION] Querying candidate users from database")
            
            # Query Convex for formation candidates using the new query
            response = await query_formation_data(
                user_id="",  # Empty user_id for system query
                operation="get_formation_candidates",
                minShards=20,  # Minimum shards for formation
                minDaysSinceLastRun=3,  # Days since last formation run
                limit=self.max_users_per_batch
            )
            
            # Validate response is a dict (defensive check against type errors)
            if not isinstance(response, dict):
                logger.error(f"❌ [BACKGROUND FORMATION] Invalid response type: expected dict, got {type(response).__name__}")
                logger.debug(f"Response value: {response}")
                return []
            
            if not response.get("success"):
                error_msg = response.get('error', 'Unknown error')
                logger.error(f"❌ [BACKGROUND FORMATION] Failed to get candidates: {error_msg}")
                return []
            
            data = response.get("data")
            
            # Validate data is a list (defensive check against incorrect unwrapping)
            if not isinstance(data, list):
                logger.error(f"❌ [BACKGROUND FORMATION] Invalid data type: expected list, got {type(data).__name__}")
                logger.debug(f"Data value: {data}")
                return []
            
            candidates = data
            
            # Extract user IDs from eligible candidates only with validation
            eligible_user_ids = []
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    logger.warning(f"⚠️ [BACKGROUND FORMATION] Skipping invalid candidate: {type(candidate).__name__}")
                    continue
                
                if candidate.get("eligible", False):
                    user_id = candidate.get("userId")
                    if user_id:
                        eligible_user_ids.append(user_id)
                    else:
                        logger.warning(f"⚠️ [BACKGROUND FORMATION] Eligible candidate missing userId: {candidate}")
            
            logger.info(f"📊 [BACKGROUND FORMATION] Found {len(eligible_user_ids)} eligible candidates out of {len(candidates)} total")
            
            # Log some stats for debugging
            if candidates:
                eligible_count = len(eligible_user_ids)
                avg_shards = sum(c.get("shardCount", 0) for c in candidates if isinstance(c, dict)) / len(candidates)
                logger.info(f"📈 [BACKGROUND FORMATION] Candidates stats: {eligible_count} eligible, avg {avg_shards:.1f} shards")
            
            return eligible_user_ids
            
        except Exception as e:
            logger.error(f"❌ [BACKGROUND FORMATION] Error getting candidate users: {str(e)}", exc_info=True)
            return []

    async def process_users_in_batches(self, user_ids: List[str]) -> Dict[str, any]:
        """
        Process users in manageable batches to avoid overwhelming the system.
        """
        results = {}
        
        for i in range(0, len(user_ids), self.max_users_per_batch):
            batch = user_ids[i:i + self.max_users_per_batch]
            logger.info(f"🔄 [BACKGROUND FORMATION] Processing batch {i//self.max_users_per_batch + 1}: {len(batch)} users")
            
            batch_results = await formation_orchestrator.check_multiple_users(batch)
            results.update(batch_results)
            
            # Add delay between batches to spread load
            if i + self.max_users_per_batch < len(user_ids):
                await asyncio.sleep(1.0)
        
        return results

    async def run_maintenance_cycle(self) -> Dict[str, any]:
        """
        Run maintenance tasks like cleaning up stuck formations.
        """
        logger.info("🧹 [BACKGROUND FORMATION] Running maintenance cycle")
        
        try:
            cleanup_result = await formation_orchestrator.cleanup_stuck_formations(max_runtime_hours=2)
            
            return {
                "success": True,
                "cleanup_result": cleanup_result
            }
            
        except Exception as e:
            logger.error(f"❌ [BACKGROUND FORMATION] Maintenance cycle failed: {str(e)}")
            return {"success": False, "error": str(e)}

    async def trigger_formation_for_active_users(self, hours_lookback: int = 24) -> Dict[str, any]:
        """
        Trigger formation check for users who have been active recently.
        
        This is useful for more targeted formation triggering based on recent activity.
        """
        if not self.enabled:
            logger.info("🔄 [BACKGROUND FORMATION] Service disabled - skipping active user formation check")
            return {
                "success": True,
                "users_processed": 0,
                "formations_triggered": 0,
                "message": "Background formation service is disabled"
            }
        
        try:
            logger.info(f"🎯 [BACKGROUND FORMATION] Checking formations for users active in last {hours_lookback} hours")
            
            # Query Convex for active formation candidates
            response = await query_formation_data(
                user_id="",  # Empty user_id for system query
                operation="get_active_formation_candidates",
                minShards=15,  # Slightly lower threshold for active users
                minDaysSinceLastRun=2,  # Shorter cooldown for active users
                hoursLookback=hours_lookback,
                limit=min(self.max_users_per_batch, 25)  # Smaller batch for active users
            )
            
            # Validate response is a dict (defensive check against type errors)
            if not isinstance(response, dict):
                logger.error(f"❌ [BACKGROUND FORMATION] Invalid response type: expected dict, got {type(response).__name__}")
                return {"success": False, "error": "Invalid response type from query"}
            
            if not response.get("success"):
                error_msg = response.get('error', 'Unknown error')
                logger.error(f"❌ [BACKGROUND FORMATION] Failed to get active candidates: {error_msg}")
                return {"success": False, "error": error_msg}
            
            data = response.get("data")
            
            # Validate data is a list (defensive check against incorrect unwrapping)
            if not isinstance(data, list):
                logger.error(f"❌ [BACKGROUND FORMATION] Invalid data type: expected list, got {type(data).__name__}")
                return {"success": False, "error": "Invalid data format from query"}
            
            active_candidates = data
            
            # Extract user IDs from eligible active candidates with validation
            active_user_ids = []
            for candidate in active_candidates:
                if not isinstance(candidate, dict):
                    logger.warning(f"⚠️ [BACKGROUND FORMATION] Skipping invalid active candidate: {type(candidate).__name__}")
                    continue
                
                if candidate.get("eligible", False):
                    user_id = candidate.get("userId")
                    if user_id:
                        active_user_ids.append(user_id)
                    else:
                        logger.warning(f"⚠️ [BACKGROUND FORMATION] Eligible active candidate missing userId: {candidate}")
            
            logger.info(f"📊 [BACKGROUND FORMATION] Found {len(active_user_ids)} eligible active users out of {len(active_candidates)} total")
            
            if not active_user_ids:
                return {"success": True, "users_processed": 0, "formations_triggered": 0}
            
            # Log activity stats for debugging
            if active_candidates:
                activity_types = {}
                for candidate in active_candidates:
                    for activity_type in candidate.get("activityTypes", []):
                        activity_types[activity_type] = activity_types.get(activity_type, 0) + 1
                logger.info(f"📈 [BACKGROUND FORMATION] Activity breakdown: {activity_types}")
            
            # Process the active users through the formation orchestrator
            results = await formation_orchestrator.check_multiple_users(active_user_ids)
            
            formations_triggered = sum(1 for r in results.values() if r.get("triggered", False))
            
            logger.info(f"✅ [BACKGROUND FORMATION] Active user check completed: {formations_triggered}/{len(active_user_ids)} formations triggered")
            
            return {
                "success": True,
                "users_processed": len(results),
                "formations_triggered": formations_triggered,
                "results": results
            }
            
        except Exception as e:
            logger.error(f"❌ [BACKGROUND FORMATION] Error in active user formation check: {str(e)}")
            return {"success": False, "error": str(e)}


# Global service instance
background_formation_service = BackgroundFormationService()


# Convenience functions for external use
async def run_background_formation_cycle() -> Dict[str, any]:
    """
    Run a complete background formation cycle.
    """
    return await background_formation_service.run_formation_check_cycle()


async def run_formation_maintenance() -> Dict[str, any]:
    """
    Run formation maintenance tasks.
    """
    return await background_formation_service.run_maintenance_cycle()


async def check_active_user_formations(hours_lookback: int = 24) -> Dict[str, any]:
    """
    Check formations for recently active users.
    """
    return await background_formation_service.trigger_formation_for_active_users(hours_lookback)
