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
        Move mature stardust to ghost state for user review.
        
        Uses MAB-learned threshold to decide which stardust to move to ghost state.
        User can then approve/dismiss via API endpoints.
        
        Args:
            user_id: User ID
            
        Returns:
            Dict with ghost state transition results
        """
        try:
            logger.info(f"👻 [STARDUST LIFECYCLE] Checking stardust for ghost state promotion")
            
            # Get user-specific promotion threshold via MAB
            threshold = await self._get_user_stardust_threshold(user_id)
            logger.info(f"🎯 [STARDUST LIFECYCLE] Using MAB-learned threshold: {threshold:.2f}")
            
            # Get stardust ready for ghost state
            from app.convex_toolkit.api.stardust_convex import get_stardust_ready_for_promotion, update_stardust
            from app.models.entity_models import LifecycleStage
            
            result = await get_stardust_ready_for_promotion(
                user_id=user_id,
                confidence_threshold=threshold
            )
            
            if not result.get("success"):
                logger.error(f"❌ [STARDUST LIFECYCLE] Failed to get stardust: {result.get('error')}")
                return {
                    "success": False,
                    "error": result.get("error"),
                    "ghost_transitions": 0
                }
            
            stardust_ready = result.get("data", [])
            
            if not stardust_ready:
                logger.info(f"✅ [STARDUST LIFECYCLE] No stardust ready for ghost state (threshold={threshold:.2f})")
                return {
                    "success": True,
                    "ghost_transitions": 0,
                    "threshold_used": threshold
                }
            
            # Move stardust to ghost state (awaiting user approval)
            ghost_transitions = 0
            ghost_stardust = []
            
            for stardust_data in stardust_ready:
                try:
                    stardust_id = stardust_data.get("_id") or stardust_data.get("stardustId")
                    stardust_name = stardust_data.get("name", "Unknown")
                    
                    # Update to ghost state
                    update_result = await update_stardust(stardust_id, {
                        "lifecycleStage": LifecycleStage.ghost.value,
                        "updatedAt": datetime.now().timestamp()
                    })
                    
                    if update_result.get('success'):
                        ghost_transitions += 1
                        ghost_stardust.append({
                            "stardust_id": stardust_id,
                            "stardust_name": stardust_name,
                            "confidence": stardust_data.get("confidence", 0.5),
                        })
                        logger.info(f"👻 [STARDUST LIFECYCLE] Ghost state: '{stardust_name}' (awaiting approval)")
                    else:
                        logger.error(f"❌ [STARDUST LIFECYCLE] Failed to ghost: {update_result.get('error')}")
                        
                except Exception as e:
                    logger.error(f"❌ [STARDUST LIFECYCLE] Exception ghosting stardust: {str(e)}", exc_info=True)
            
            logger.info(f"👻 [STARDUST LIFECYCLE] Ghost state transitions: {ghost_transitions} stardust awaiting approval")
            
            return {
                "success": True,
                "ghost_transitions": ghost_transitions,
                "ghost_stardust": ghost_stardust,
                "threshold_used": threshold
            }
            
        except Exception as e:
            logger.error(f"❌ [STARDUST LIFECYCLE] Error checking ghost transitions: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "ghost_transitions": 0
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
    
    async def approve_ghost_stardust(self, user_id: str, stardust_id: str) -> Dict[str, Any]:
        """
        User approves ghost stardust - promote it to project.
        
        Args:
            user_id: User ID
            stardust_id: Stardust ID to approve
            
        Returns:
            Dict with promotion result
        """
        try:
            from app.convex_toolkit.api.stardust_convex import get_stardust_by_id
            from app.agents.stardust_system.stardust_promoter import create_project_from_stardust
            
            # Get stardust data
            stardust_result = await get_stardust_by_id(stardust_id)
            if not stardust_result.get("success"):
                return {"success": False, "error": "Stardust not found"}
            
            stardust_data = stardust_result.get("data")
            
            # Promote to project
            logger.info(f"✅ [GHOST APPROVAL] User approved: '{stardust_data.get('name')}'")
            promotion_result = await create_project_from_stardust(user_id, stardust_data)
            
            if promotion_result.get('success'):
                # Track for MAB
                threshold = await self._get_user_stardust_threshold(user_id)
                await self._track_stardust_promotion_for_mab(
                    user_id=user_id,
                    stardust_data=stardust_data,
                    project_id=promotion_result.get('project_id'),
                    threshold=threshold
                )
                
                # Update stats
                self.promotion_stats["total_promotions"] += 1
                self.promotion_stats["successful_promotions"] += 1
                self.promotion_stats["last_promotion_time"] = datetime.now().timestamp()
                
                logger.info(f"🌟→⭐ [GHOST APPROVAL] Success: '{stardust_data.get('name')}' → '{promotion_result.get('project_name')}'")
                
            return promotion_result
            
        except Exception as e:
            logger.error(f"❌ [GHOST APPROVAL] Error approving stardust: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    async def dismiss_ghost_stardust(self, user_id: str, stardust_id: str) -> Dict[str, Any]:
        """
        User dismisses ghost stardust - archive it.
        
        Args:
            user_id: User ID
            stardust_id: Stardust ID to dismiss
            
        Returns:
            Dict with dismissal result
        """
        try:
            from app.convex_toolkit.api.stardust_convex import update_stardust
            from app.models.entity_models import LifecycleStage
            
            # Archive the stardust
            result = await update_stardust(stardust_id, {
                "lifecycleStage": LifecycleStage.archived.value,
                "updatedAt": datetime.now().timestamp()
            })
            
            if result.get("success"):
                logger.info(f"🗑️ [GHOST DISMISSAL] User dismissed stardust: {stardust_id}")
                return {"success": True, "message": "Stardust archived"}
            else:
                return {"success": False, "error": result.get("error")}
                
        except Exception as e:
            logger.error(f"❌ [GHOST DISMISSAL] Error dismissing stardust: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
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

