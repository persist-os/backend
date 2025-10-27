"""
Stardust Lifecycle Manager - Star Organism Evolution

Manages stardust lifecycle from embryo → transcendent (promoted to project).
Integrated with entity system for unified lifecycle management.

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
from typing import Dict, Any, List
from datetime import datetime

from app.agents.persona_crystallization.entities.processor import EntityProcessor
from app.agents.persona_crystallization.entities.stardust_entity import StardustEntity
from app.models.entity_models import LifecycleStage

logger = logging.getLogger(__name__)


class StardustLifecycleManager:
    """
    Manages stardust lifecycle evolution and promotion to star organisms.
    
    Integrated with entity system for unified lifecycle management.
    """
    
    def __init__(self):
        self.promotion_stats = {
            "total_promotions": 0,
            "successful_promotions": 0,
            "failed_promotions": 0,
            "last_promotion_time": None,
        }
        # Use entity processor for lifecycle management
        self.entity_processor = EntityProcessor(entity_type="stardust")
    
    async def check_stardust_promotion(self, user_id: str) -> Dict[str, Any]:
        """
        Move mature stardust to ghost state for user review using entity system.
        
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
            
            # Get stardust ready for ghost state using entity system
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
            
            # Convert to StardustEntity objects and update lifecycle stages
            ghost_transitions = 0
            ghost_stardust = []
            
            for stardust_data in stardust_ready:
                try:
                    # Convert dict to StardustEntity
                    stardust_entity = StardustEntity.from_dict(stardust_data)
                    
                    # Update lifecycle stage to ghost
                    stardust_entity.lifecycle_stage = LifecycleStage.ghost
                    stardust_entity.updated_at = datetime.now().timestamp()
                    
                    # Use entity processor to update
                    update_result = await self.entity_processor.storage.update(
                        getattr(stardust_entity, 'convex_id', None),
                        stardust_entity.to_dict()
                    )
                    
                    if update_result:
                        ghost_transitions += 1
                        ghost_stardust.append({
                            "stardust_id": getattr(stardust_entity, 'convex_id', None),
                            "stardust_name": stardust_entity.name,
                            "confidence": stardust_entity.confidence,
                        })
                        logger.info(f"👻 [STARDUST LIFECYCLE] Ghost state: '{stardust_entity.name}' (awaiting approval)")
                    else:
                        logger.error(f"❌ [STARDUST LIFECYCLE] Failed to update stardust to ghost state")
                        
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
            from convergence import run_optimization
            
            # Use Convergence SDK to get optimal threshold for user
            result = await run_optimization(
                config_dict={
                    "api": {
                        "name": "stardust_threshold_optimization",
                        "endpoint": "internal_threshold",
                        "mock_mode": False
                    },
                    "search_space": {
                        "parameters": {
                            "threshold": {"type": "continuous", "min": 0.1, "max": 1.0}
                        }
                    },
                    "evaluation": {
                        "test_cases": {"inline": [{"input": {"user_id": user_id}, "expected": {"quality": 0.8}}]},
                        "metrics": {"quality": {"weight": 1.0, "type": "higher_is_better"}}
                    }
                }
            )
            
            if result["success"]:
                return result["best_config"]["threshold"]
            else:
                logger.warning(f"[STARDUST LIFECYCLE] Convergence threshold optimization failed: {result.get('error', 'Unknown error')}")
                return 0.7  # Default: "high" confidence stardust only
                
        except Exception as e:
            logger.warning(f"⚠️ [STARDUST LIFECYCLE] Failed to get Convergence threshold: {str(e)}, using default 0.7")
            return 0.7  # Default: "high" confidence stardust only
    
    async def approve_ghost_stardust(self, user_id: str, stardust_id: str) -> Dict[str, Any]:
        """
        User approves ghost stardust - promote it to project using entity system.
        
        Args:
            user_id: User ID
            stardust_id: Stardust ID to approve
            
        Returns:
            Dict with promotion result
        """
        try:
            # Get stardust using entity system
            stardust_data = await self.entity_processor.storage.get(stardust_id)
            if not stardust_data:
                return {"success": False, "error": "Stardust not found"}
            
            # Convert to StardustEntity for promotion
            stardust_entity = StardustEntity.from_dict(stardust_data)
            
            # Promote to project
            logger.info(f"✅ [GHOST APPROVAL] User approved: '{stardust_entity.name}'")
            promotion_result = await self._promote_stardust_to_project(user_id, stardust_entity)
            
            if promotion_result.get('success'):
                # Track for MAB
                threshold = await self._get_user_stardust_threshold(user_id)
                await self._track_stardust_promotion_for_convergence(
                    user_id=user_id,
                    stardust_data=stardust_data,
                    project_id=promotion_result.get('project_id'),
                    threshold=threshold
                )
                
                # Update stats
                self.promotion_stats["total_promotions"] += 1
                self.promotion_stats["successful_promotions"] += 1
                self.promotion_stats["last_promotion_time"] = datetime.now().timestamp()
                
                logger.info(f"🌟→⭐ [GHOST APPROVAL] Success: '{stardust_entity.name}' → '{promotion_result.get('project_name')}'")
                
            return promotion_result
            
        except Exception as e:
            logger.error(f"❌ [GHOST APPROVAL] Error approving stardust: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    async def dismiss_ghost_stardust(self, user_id: str, stardust_id: str) -> Dict[str, Any]:
        """
        User dismisses ghost stardust - archive it using entity system.
        
        Args:
            user_id: User ID
            stardust_id: Stardust ID to dismiss
            
        Returns:
            Dict with dismissal result
        """
        try:
            # Archive the stardust using entity system
            result = await self.entity_processor.storage.update(stardust_id, {
                "lifecycleStage": LifecycleStage.archived.value,
                "updatedAt": datetime.now().timestamp()
            })
            
            if result:
                logger.info(f"🗑️ [GHOST DISMISSAL] User dismissed stardust: {stardust_id}")
                return {"success": True, "message": "Stardust archived"}
            else:
                return {"success": False, "error": "Failed to update stardust"}
                
        except Exception as e:
            logger.error(f"❌ [GHOST DISMISSAL] Error dismissing stardust: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    async def _promote_stardust_to_project(self, user_id: str, stardust_entity: StardustEntity) -> Dict[str, Any]:
        """
        Promote stardust to project using the promoter functionality.
        
        Args:
            user_id: User ID
            stardust_entity: StardustEntity to promote
            
        Returns:
            Dict with promotion result
        """
        try:
            # Convert StardustEntity to dict for promoter
            stardust_dict = stardust_entity.to_dict()
            stardust_dict["_id"] = getattr(stardust_entity, 'convex_id', None)
            
            # Use the promoter to create project
            from app.agents.persona_crystallization.stardust.stardust_promoter import create_project_from_stardust
            
            promotion_result = await create_project_from_stardust(user_id, stardust_dict)
            
            if promotion_result.get('success'):
                # Update stardust to transcendent stage
                await self.entity_processor.storage.update(getattr(stardust_entity, 'convex_id', None), {
                    "lifecycleStage": LifecycleStage.transcendent.value,
                    "promoted": True,
                    "promotedAt": datetime.now().timestamp(),
                    "promotedToProjectId": promotion_result.get('project_id'),
                    "confidenceAtPromotion": stardust_entity.confidence,
                    "updatedAt": datetime.now().timestamp()
                })
            
            return promotion_result
            
        except Exception as e:
            logger.error(f"❌ [PROMOTION] Error promoting stardust: {str(e)}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    async def _track_stardust_promotion_for_convergence(
        self, 
        user_id: str, 
        stardust_data: Dict, 
        project_id: str,
        threshold: float
    ):
        """
        Track stardust promotion event for Convergence learning.
        
        Convergence will use this feedback to continuously improve threshold
        selection and stardust promotion decisions.
        
        Args:
            user_id: User ID
            stardust_data: Promoted stardust dict
            project_id: Created project ID
            threshold: Threshold that was used for this promotion
        """
        try:
            # Import here to avoid circular dependency
            from convergence import run_optimization
            
            # Record feedback with Convergence SDK for continuous learning
            await run_optimization(
                config_dict={
                    "api": {
                        "name": "stardust_promotion_feedback",
                        "endpoint": "internal_feedback",
                        "mock_mode": False
                    },
                    "feedback": {
                        "user_id": user_id,
                        "stardust_id": stardust_data.get("_id") or stardust_data.get("stardustId"),
                        "project_id": project_id,
                        "threshold_used": threshold,
                        "stardust_confidence": stardust_data.get("confidence", 0.5),
                        "reward": 1.0  # Successful promotion is positive feedback
                    }
                }
            )
            
            logger.debug(f"📊 [STARDUST LIFECYCLE] Tracked promotion event for Convergence learning")
            
        except Exception as e:
            logger.warning(f"⚠️ [STARDUST LIFECYCLE] Failed to track for Convergence: {str(e)}")
    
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

