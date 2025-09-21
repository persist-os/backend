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
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta

from app.convex_toolkit.api.formation_convex import (
    check_formation_eligibility,
    start_formation,
    complete_formation,
    fail_formation,
    cancel_formation
)
from app.convex_toolkit.api.crystal_convex import get_shards
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline,
    process_user_shards_to_crystals
)
from app.models.crystal_models import CrystalShard

logger = logging.getLogger(__name__)

class CrystalFormationOrchestrator:
    """Orchestrates automatic crystal formation with full Convex integration."""
    
    def __init__(self):
        self.formation_version = "v2.0"
        self.default_min_shards = 15
        self.default_cooldown_days = 3
        
    async def check_and_trigger_formation(self, user_id: str) -> Dict[str, any]:
        """
        Check if user is eligible for crystal formation and trigger if ready.
        
        This is the main entry point for automatic formation triggering.
        """
        try:
            logger.info(f"🔍 [FORMATION ORCHESTRATOR] Checking formation eligibility for user {user_id}")
            
            # Step 1: Check eligibility
            eligibility_response = await check_formation_eligibility(
                user_id=user_id,
                min_shards=self.default_min_shards,
                min_days_since_last_run=self.default_cooldown_days
            )
            
            if not eligibility_response.success:
                return {"success": False, "error": f"Failed to check eligibility: {eligibility_response.error}"}
            
            eligibility_data = eligibility_response.data
            
            if not eligibility_data.get("eligible", False):
                reasons = eligibility_data.get("reasons", {})
                logger.info(f"🚫 [FORMATION ORCHESTRATOR] User {user_id} not eligible: {reasons}")
                return {
                    "success": True,
                    "triggered": False,
                    "reason": "not_eligible",
                    "eligibility": eligibility_data
                }
            
            # Step 2: User is eligible - start formation
            logger.info(f"✅ [FORMATION ORCHESTRATOR] User {user_id} eligible with {eligibility_data.get('shardCount')} shards")
            
            formation_result = await self.start_formation_run(user_id, eligibility_data.get('shardCount', 0))
            
            return {
                "success": True,
                "triggered": True,
                "formation_result": formation_result
            }
            
        except Exception as e:
            logger.error(f"❌ [FORMATION ORCHESTRATOR] Error checking/triggering formation for user {user_id}: {str(e)}")
            return {"success": False, "error": str(e)}

    async def start_formation_run(self, user_id: str, shard_count: int) -> Dict[str, any]:
        """
        Start a new formation run with full Convex tracking.
        """
        run_id = None
        try:
            logger.info(f"🚀 [FORMATION ORCHESTRATOR] Starting formation run for user {user_id}")
            
            # Step 1: Create formation run in Convex
            run_data = {
                "userId": user_id,
                "status": "running",
                "input_shard_count": shard_count,
                "trigger_type": "threshold_reached",  # Could be "periodic_refresh" for background jobs
                "started_at": int(datetime.now().timestamp() * 1000),  # Convex expects milliseconds
                "formation_version": self.formation_version
            }
            
            start_response = await start_formation(user_id, run_data)
            if not start_response.success:
                raise Exception(f"Failed to start formation run: {start_response.error}")
            
            run_id = start_response.data
            logger.info(f"📝 [FORMATION ORCHESTRATOR] Formation run {run_id} started for user {user_id}")
            
            # Step 2: Run crystal formation pipeline
            formation_result = await self.execute_formation_pipeline(user_id, run_id)
            
            return formation_result
            
        except Exception as e:
            logger.error(f"❌ [FORMATION ORCHESTRATOR] Formation run failed for user {user_id}: {str(e)}")
            
            # Mark run as failed if we have a run_id
            if run_id:
                await self.fail_formation_run(user_id, run_id, str(e))
            
            return {"success": False, "error": str(e), "run_id": run_id}

    async def execute_formation_pipeline(self, user_id: str, run_id: str) -> Dict[str, any]:
        """
        Execute the crystal formation pipeline and update Convex with results.
        """
        try:
            logger.info(f"🔮 [FORMATION ORCHESTRATOR] Executing formation pipeline for run {run_id}")
            
            # Step 1: Get user shards
            shards_response = await get_shards(user_id, limit=1000)
            if not shards_response.get("success"):
                raise Exception(f"Failed to fetch shards: {shards_response.get('error')}")
            
            user_shards_data = shards_response.get("data", [])
            if not user_shards_data:
                raise Exception("No shards found for formation")
            
            # Convert to CrystalShard objects
            user_shards = [CrystalShard(**shard_data) for shard_data in user_shards_data]
            
            # Step 2: Run formation pipeline
            crystals, formation_stats = await complete_crystal_formation_pipeline(user_id, user_shards)
            
            # Step 3: Complete formation run in Convex
            await self.complete_formation_run(user_id, run_id, crystals, formation_stats)
            
            logger.info(f"✅ [FORMATION ORCHESTRATOR] Formation run {run_id} completed successfully")
            
            return {
                "success": True,
                "run_id": run_id,
                "crystals_created": len(crystals),
                "formation_stats": formation_stats
            }
            
        except Exception as e:
            logger.error(f"❌ [FORMATION ORCHESTRATOR] Pipeline execution failed for run {run_id}: {str(e)}")
            await self.fail_formation_run(user_id, run_id, str(e))
            raise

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
                "duration_seconds": formation_stats.get("duration_seconds", 0)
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
        """
        try:
            failure_data = {
                "status": "failed",
                "error_message": error_message[:500]  # Limit error message length
            }
            
            fail_response = await fail_formation(user_id, run_id, failure_data)
            if not fail_response.success:
                logger.error(f"Failed to mark formation run {run_id} as failed: {fail_response.error}")
            else:
                logger.info(f"💥 [FORMATION ORCHESTRATOR] Formation run {run_id} marked as failed")
                
        except Exception as e:
            logger.error(f"Error failing formation run {run_id}: {str(e)}")

    async def check_multiple_users(self, user_ids: List[str]) -> Dict[str, any]:
        """
        Check formation eligibility for multiple users (for background processing).
        """
        results = {}
        
        for user_id in user_ids:
            try:
                result = await self.check_and_trigger_formation(user_id)
                results[user_id] = result
                
                # Add small delay to avoid overwhelming the system
                await asyncio.sleep(0.1)
                
            except Exception as e:
                logger.error(f"Error processing user {user_id}: {str(e)}")
                results[user_id] = {"success": False, "error": str(e)}
        
        return results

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


# Global orchestrator instance
formation_orchestrator = CrystalFormationOrchestrator()


# Convenience functions for external use
async def trigger_formation_for_user(user_id: str) -> Dict[str, any]:
    """
    Convenience function to trigger formation for a single user.
    """
    return await formation_orchestrator.check_and_trigger_formation(user_id)


async def trigger_formation_for_users(user_ids: List[str]) -> Dict[str, any]:
    """
    Convenience function to trigger formation for multiple users.
    """
    return await formation_orchestrator.check_multiple_users(user_ids)
