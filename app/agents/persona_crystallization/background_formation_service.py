"""
Background Formation Service

Provides periodic background checking and triggering of crystal formations.
Integrates with the formation orchestrator to automate the crystal formation process.

This service should be called periodically (e.g., every hour) to check for users
who are eligible for crystal formation and trigger the process automatically.
"""

import asyncio
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta

from app.convex_toolkit.api.crystal_convex import query_crystal_data
from .formation_orchestrator import formation_orchestrator

logger = logging.getLogger(__name__)

class BackgroundFormationService:
    """Service for automatically triggering crystal formations in the background."""
    
    def __init__(self):
        self.max_users_per_batch = 50
        self.processing_delay_seconds = 0.5  # Delay between user processing to avoid overwhelming
        self.check_interval_hours = 5  # Run every 5 hours to complement 6-hour manual cooldown
        
    async def run_formation_check_cycle(self) -> Dict[str, any]:
        """
        Run a complete formation check cycle for all eligible users.
        
        This is the main entry point for background formation processing.
        """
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
            # We need to query users with enough shards
            # This is a simplified approach - in practice, you might want to:
            # 1. Query users with recent shard activity
            # 2. Check formation run history
            # 3. Apply business logic for priority users
            
            # For now, return a placeholder list
            # In production, this would query the Convex database for users with 15+ shards
            
            logger.info("🔍 [BACKGROUND FORMATION] Querying candidate users from database")
            
            # Placeholder implementation - replace with actual query
            candidate_users = []
            
            # TODO: Implement actual query to Convex for users with enough shards
            # This might look like:
            # response = await query_crystal_data("", "get_formation_candidates", min_shards=15)
            
            return candidate_users
            
        except Exception as e:
            logger.error(f"Error getting candidate users: {str(e)}")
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
        try:
            logger.info(f"🎯 [BACKGROUND FORMATION] Checking formations for users active in last {hours_lookback} hours")
            
            # Get users with recent activity (placeholder)
            # In practice, this would query for users with recent shards, notes, or other activity
            active_users = []  # TODO: Implement query for recently active users
            
            if not active_users:
                return {"success": True, "users_processed": 0, "formations_triggered": 0}
            
            results = await formation_orchestrator.check_multiple_users(active_users)
            
            formations_triggered = sum(1 for r in results.values() if r.get("triggered", False))
            
            return {
                "success": True,
                "users_processed": len(results),
                "formations_triggered": formations_triggered,
                "results": results
            }
            
        except Exception as e:
            logger.error(f"Error in active user formation check: {str(e)}")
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
