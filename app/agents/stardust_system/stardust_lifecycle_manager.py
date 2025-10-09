"""
Stardust Lifecycle Manager - Star Organism Evolution

Manages stardust lifecycle from embryo → transcendent (promoted to project).
Separate from crystal lifecycle to maintain parallel species independence.

🌟 LIFECYCLE STAGES:
- Embryo: Just detected from shards
- Juvenile: Gaining evidence and confidence
- Mature: Ready for promotion
- Elder: Long-standing potential
- Transcendent: Achieved project status (promoted)

🌟 PROMOTION LOGIC:
- Thompson Sampling MAB learns optimal threshold per user
- Check for stardust ready for promotion
- Promote to project (star organism birth)
- Track outcomes for MAB learning

Part of the dual-species cosmic civilization architecture.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

logger = logging.getLogger(__name__)


class StardustLifecycleManager:
    """
    Manages stardust lifecycle evolution and promotion to star organisms.
    
    Separate from CrystalLifecycleManager to maintain clean species separation.
    """
    
    def __init__(self):
        self.promotion_stats = {
            "total_promotions": 0,
            "successful_promotions": 0,
            "failed_promotions": 0,
            "last_promotion_time": None,
        }
    
    async def check_stardust_promotion(self, user_id: str) -> Dict[str, Any]:
        """
        Check if any stardust is ready for promotion to star organism (project).
        
        Uses MAB-learned threshold to decide which stardust to promote.
        
        Args:
            user_id: User ID
            
        Returns:
            Dict with promotion results
        """
        try:
            logger.info(f"🌟 [STARDUST LIFECYCLE] Checking stardust promotions for user {user_id}")
            
            # Get user-specific promotion threshold via MAB
            threshold = await self._get_user_stardust_threshold(user_id)
            logger.info(f"🎯 [STARDUST LIFECYCLE] Using MAB-learned threshold: {threshold:.2f}")
            
            # Get stardust ready for promotion
            from app.convex_toolkit.api.stardust_convex import get_stardust_ready_for_promotion
            
            result = await get_stardust_ready_for_promotion(
                user_id=user_id,
                confidence_threshold=threshold
            )
            
            if not result.get("success"):
                logger.error(f"❌ [STARDUST LIFECYCLE] Failed to get stardust: {result.get('error')}")
                return {
                    "success": False,
                    "error": result.get("error"),
                    "promotions_attempted": 0
                }
            
            stardust_ready = result.get("data", [])
            
            if not stardust_ready:
                logger.info(f"✅ [STARDUST LIFECYCLE] No stardust ready for promotion (threshold={threshold:.2f})")
                return {
                    "success": True,
                    "promotions_attempted": 0,
                    "promotions_successful": 0,
                    "threshold_used": threshold
                }
            
            # Import here to avoid circular dependency
            from app.agents.stardust_system.stardust_promoter import create_project_from_stardust
            
            # Promote each stardust
            promotions_successful = 0
            promotions_failed = 0
            promoted_projects = []
            
            for stardust_data in stardust_ready:
                try:
                    stardust_name = stardust_data.get("name", "Unknown")
                    
                    logger.info(f"🌟→⭐ [STARDUST LIFECYCLE] Promoting stardust: {stardust_name}")
                    promotion_result = await create_project_from_stardust(user_id, stardust_data)
                    
                    if promotion_result.get('success'):
                        promotions_successful += 1
                        promoted_projects.append({
                            "stardust_name": stardust_name,
                            "project_id": promotion_result.get('project_id'),
                            "project_name": promotion_result.get('project_name'),
                            "confidence": promotion_result.get('stardust_confidence'),
                        })
                        
                        # Track for MAB reward calculation (done async)
                        await self._track_stardust_promotion_for_mab(
                            user_id=user_id,
                            stardust_data=stardust_data,
                            project_id=promotion_result.get('project_id'),
                            threshold=threshold
                        )
                        
                        logger.info(f"✅ [STARDUST LIFECYCLE] Success: '{stardust_name}' → '{promotion_result.get('project_name')}'")
                    else:
                        promotions_failed += 1
                        logger.error(f"❌ [STARDUST LIFECYCLE] Failed: {promotion_result.get('error')}")
                        
                except Exception as e:
                    promotions_failed += 1
                    logger.error(f"❌ [STARDUST LIFECYCLE] Exception promoting stardust: {str(e)}", exc_info=True)
            
            # Update stats
            self.promotion_stats["total_promotions"] += len(stardust_ready)
            self.promotion_stats["successful_promotions"] += promotions_successful
            self.promotion_stats["failed_promotions"] += promotions_failed
            self.promotion_stats["last_promotion_time"] = datetime.now().timestamp()
            
            logger.info(f"🎉 [STARDUST LIFECYCLE] Promotion complete: {promotions_successful} successful, {promotions_failed} failed")
            
            return {
                "success": True,
                "promotions_attempted": len(stardust_ready),
                "promotions_successful": promotions_successful,
                "promotions_failed": promotions_failed,
                "promoted_projects": promoted_projects,
                "threshold_used": threshold
            }
            
        except Exception as e:
            logger.error(f"❌ [STARDUST LIFECYCLE] Error checking promotions: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "promotions_attempted": 0
            }
    
    async def _get_user_stardust_threshold(self, user_id: str) -> float:
        """
        Get user-specific promotion threshold via MAB.
        
        Args:
            user_id: User ID
            
        Returns:
            Threshold value (0-1)
        """
        try:
            from app.background_jobs.stardust_mab import get_stardust_threshold_for_user
            
            threshold = await get_stardust_threshold_for_user(user_id)
            return threshold
            
        except Exception as e:
            logger.warning(f"⚠️ [STARDUST LIFECYCLE] Failed to get MAB threshold: {str(e)}, using default 0.7")
            return 0.7  # Default: "high" confidence stardust only
    
    async def _track_stardust_promotion_for_mab(
        self, 
        user_id: str, 
        stardust_data: Dict, 
        project_id: str,
        threshold: float
    ):
        """
        Track stardust promotion event for MAB learning.
        
        The MAB will later compute reward based on project quality/activity
        and update the arm's Beta distribution.
        
        Args:
            user_id: User ID
            stardust_data: Promoted stardust dict
            project_id: Created project ID
            threshold: Threshold that was used for this promotion
        """
        try:
            # Import here to avoid circular dependency
            from app.background_jobs.stardust_mab import track_stardust_promotion_event
            
            await track_stardust_promotion_event(
                user_id=user_id,
                stardust_id=stardust_data.get("_id") or stardust_data.get("stardustId"),
                project_id=project_id,
                threshold_used=threshold,
                stardust_confidence=stardust_data.get("confidence", 0.5)
            )
            
            logger.debug(f"📊 [STARDUST LIFECYCLE] Tracked promotion event for MAB learning")
            
        except Exception as e:
            logger.warning(f"⚠️ [STARDUST LIFECYCLE] Failed to track for MAB: {str(e)}")
    
    async def evolve_stardust_lifecycle_stages(self, user_id: str) -> Dict[str, Any]:
        """
        Evolve stardust through lifecycle stages based on evidence and time.
        
        FUTURE: Implement stage progression:
        - Embryo → Juvenile (3+ shards, 7+ days)
        - Juvenile → Mature (5+ shards, 14+ days, 0.6+ confidence)
        - Mature → Elder (30+ days without promotion)
        
        Args:
            user_id: User ID
            
        Returns:
            Dict with evolution results
        """
        logger.info(f"🌟 [STARDUST LIFECYCLE] Stage evolution coming in Phase 2")
        return {
            "success": True,
            "stages_evolved": 0,
            "message": "Stage evolution to be implemented in Phase 2"
        }
    
    def get_promotion_stats(self) -> Dict[str, Any]:
        """Get promotion statistics for monitoring."""
        return {
            **self.promotion_stats,
            "success_rate": (
                self.promotion_stats["successful_promotions"] / self.promotion_stats["total_promotions"]
                if self.promotion_stats["total_promotions"] > 0
                else 0.0
            )
        }


# Global instance
stardust_lifecycle_manager = StardustLifecycleManager()

