"""
Crystal Lifecycle Manager Module

Handles crystal lifecycle management:
- Crystal cap enforcement and archival policies  
- Crystal relationship updates
- Crystal aging and relevance tracking
- Archival decisions and execution
- Project seed promotion (AI-native project emergence)

Separated from main management system for cleaner architecture.
"""

import logging
from typing import List, Dict
from datetime import datetime

from app.models.crystal_models import Crystal
from app.agents.persona_crystallization.crystal_intelligence.crystal_database_operations import crystal_db_ops
from app.agents.persona_crystallization.crystal_intelligence.crystal_calculator import crystal_calculator
from app.agents.persona_crystallization.crystal_formation.crystal_formation_tracker import formation_tracker
from app.convex_toolkit.api.project_seeds import get_seeds_ready_for_promotion

logger = logging.getLogger(__name__)

class CrystalLifecycleManager:
    """Manages crystal lifecycle including caps, archival, relationships, and seed promotion."""
    
    def __init__(self, max_crystals_per_user: int = 15):
        self.max_crystals_per_user = max_crystals_per_user
        self.seed_promotion_enabled = True  # Feature flag for gradual rollout
    
    async def enforce_crystal_caps(self, user_id: str, formation_run_id: str):
        """
        Enforce crystal caps ONLY on persona crystals (exclude project seeds).
        
        Project seeds are NOT counted toward the 15 crystal limit. They have their
        own lifecycle and promotion system.
        """
        try:
            # Get ONLY persona crystals (exclude project seeds)
            existing_crystals = await crystal_db_ops.get_existing_persona_crystals(user_id)
            
            # Get project seeds for logging (not counted in limit)
            project_seeds = await crystal_db_ops.get_existing_project_seeds(user_id)
            
            if len(existing_crystals) <= self.max_crystals_per_user:
                logger.debug(f"📊 [LIFECYCLE] User {user_id}: {len(existing_crystals)}/{self.max_crystals_per_user} persona crystals, "
                           f"{len(project_seeds)} project seeds (not counted in limit)")
                return
            
            logger.info(f"🧹 [LIFECYCLE] Enforcing caps on PERSONA crystals: {len(existing_crystals)} > {self.max_crystals_per_user}")
            logger.info(f"   (Excluded {len(project_seeds)} project seeds from count)")
            logger.info(f"🔄 [LIFECYCLE] PRIORITY: Update existing crystals instead of archiving")
            
            # Sort by relevance (usage, confidence, recency)
            sorted_crystals = sorted(existing_crystals, key=crystal_calculator.crystal_relevance_score, reverse=True)
            
            # CRITICAL: Only archive crystals that are truly stale and unused
            now = datetime.now().timestamp() * 1000
            STALE_THRESHOLD_DAYS = 90  # 3 months of no use
            MINIMUM_USAGE_THRESHOLD = 0.1  # Very low usage
            
            candidates_for_archival = []
            
            for crystal in sorted_crystals[self.max_crystals_per_user:]:
                # Calculate how long since last use
                last_used = crystal.last_used or crystal.createdAt or now
                days_since_use = (now - last_used) / (1000 * 60 * 60 * 24)
                
                # Only archive if BOTH conditions are met:
                # 1. Not used for 90+ days AND
                # 2. Very low usage frequency
                usage_freq = crystal.usage_frequency or 0.0
                
                if days_since_use >= STALE_THRESHOLD_DAYS and usage_freq <= MINIMUM_USAGE_THRESHOLD:
                    candidates_for_archival.append((crystal, days_since_use, usage_freq))
                    logger.info(f"📦 [LIFECYCLE] Archival candidate: '{crystal.name}' "
                              f"(unused for {days_since_use:.1f} days, usage: {usage_freq:.3f})")
                else:
                    logger.info(f"🔄 [LIFECYCLE] KEEPING for updates: '{crystal.name}' "
                              f"(last used {days_since_use:.1f} days ago, usage: {usage_freq:.3f})")
            
            # Archive only the truly stale crystals
            archived_count = 0
            for crystal, days_unused, usage_freq in candidates_for_archival:
                await self.archive_crystal(user_id, crystal, formation_run_id)
                archived_count += 1
            
            remaining_excess = len(existing_crystals) - self.max_crystals_per_user - archived_count
            
            if remaining_excess > 0:
                logger.warning(f"⚠️ [LIFECYCLE] Still {remaining_excess} crystals over limit after archiving stale ones")
                logger.info(f"🔄 [LIFECYCLE] Remaining crystals will be targeted for UPDATES in future formations")
                logger.info(f"💡 [LIFECYCLE] System will prioritize evolving existing crystals over creating new ones")
            else:
                logger.info(f"✅ [LIFECYCLE] Within limits after archiving {archived_count} truly stale crystals")
                
        except Exception as e:
            logger.error(f"Error enforcing crystal caps: {str(e)}")

    async def archive_crystal(self, user_id: str, crystal: Crystal, formation_run_id: str):
        """Archive a crystal and track the event."""
        try:
            await crystal_db_ops.archive_crystal(user_id, crystal, formation_run_id)
            
            # Track archival in formation system
            await formation_tracker.track_formation_event(user_id, formation_run_id, "crystal_archived", {
                "crystal_id": crystal.crystal_id,
                "crystal_name": crystal.name,
                "reason": "cap_enforcement"
            })
            
            logger.info(f"📦 [LIFECYCLE] Successfully archived crystal: '{crystal.name}'")
            
        except Exception as e:
            logger.error(f"Error archiving crystal: {str(e)}")
            raise

    async def update_crystal_relationships(self, user_id: str, crystals: List[Crystal]):
        """Update relationships between crystals (related, conflicting)."""
        try:
            logger.info(f"🔗 [LIFECYCLE] Updating relationships for {len(crystals)} crystals")
            
            # This would analyze crystals for relationships
            # For now, placeholder implementation
            # In the future, this could use vector similarity to find related crystals
            # and semantic analysis to detect conflicts
            
        except Exception as e:
            logger.error(f"Error updating crystal relationships: {str(e)}")

    def get_archival_candidates(self, crystals: List[Crystal], threshold_days: int = 90, usage_threshold: float = 0.1) -> List[Crystal]:
        """Get crystals that are candidates for archival based on staleness criteria."""
        try:
            now = datetime.now().timestamp() * 1000
            candidates = []
            
            for crystal in crystals:
                last_used = crystal.last_used or crystal.createdAt or now
                days_since_use = (now - last_used) / (1000 * 60 * 60 * 24)
                usage_freq = crystal.usage_frequency or 0.0
                
                if days_since_use >= threshold_days and usage_freq <= usage_threshold:
                    candidates.append(crystal)
            
            return candidates
            
        except Exception as e:
            logger.error(f"Error getting archival candidates: {str(e)}")
            return []

    def analyze_crystal_health(self, crystal: Crystal) -> Dict:
        """Analyze the health and status of a crystal for lifecycle decisions."""
        try:
            now = datetime.now().timestamp() * 1000
            
            # Calculate age
            age_days = (now - (crystal.createdAt or now)) / (1000 * 60 * 60 * 24)
            
            # Calculate staleness
            last_used = crystal.last_used or crystal.createdAt or now
            days_since_use = (now - last_used) / (1000 * 60 * 60 * 24)
            
            # Determine health status
            usage_freq = crystal.usage_frequency or 0.0
            relevance_score = crystal_calculator.crystal_relevance_score(crystal)
            
            health_status = "healthy"
            if days_since_use > 90 and usage_freq < 0.1:
                health_status = "stale"
            elif days_since_use > 30 and usage_freq < 0.3:
                health_status = "declining"
            elif relevance_score < 0.2:
                health_status = "weak"
            
            return {
                "health_status": health_status,
                "age_days": age_days,
                "days_since_use": days_since_use,
                "usage_frequency": usage_freq,
                "relevance_score": relevance_score,
                "archival_candidate": health_status == "stale"
            }
            
        except Exception as e:
            logger.error(f"Error analyzing crystal health: {str(e)}")
            return {"health_status": "unknown", "error": str(e)}

    async def check_seed_promotion(self, user_id: str):
        """
        Check project seeds for auto-promotion.
        
        Called during crystal lifecycle management to promote seeds that meet
        the confidence threshold (learned via MAB). This is how projects
        spontaneously emerge from accumulated user intelligence.
        
        Args:
            user_id: User ID to check seeds for
        
        Returns:
            Dict with promotion results and stats
        """
        if not self.seed_promotion_enabled:
            logger.debug(f"[SEED PROMOTION] Feature disabled, skipping check for user {user_id}")
            return {"enabled": False, "promotions": 0}
        
        try:
            logger.info(f"🌱 [SEED PROMOTION] Checking seeds for user {user_id}")
            
            # Get user's MAB-learned threshold (default 0.7 if not yet learned)
            threshold = await self._get_user_seed_threshold(user_id)
            logger.info(f"🎯 [SEED PROMOTION] Using threshold: {threshold:.2f}")
            
            # Get seeds ready for promotion (above threshold, unpromoted, recent activity)
            result = await get_seeds_ready_for_promotion(
                user_id=user_id,
                confidence_threshold=threshold
            )
            
            if not result.get('success'):
                logger.warning(f"⚠️ [SEED PROMOTION] Failed to fetch seeds: {result.get('error')}")
                return {"success": False, "error": result.get('error')}
            
            seeds_ready = result.get('data', [])
            logger.info(f"🌱 [SEED PROMOTION] Found {len(seeds_ready)} seeds ready for promotion")
            
            if not seeds_ready:
                return {
                    "success": True,
                    "promotions": 0,
                    "threshold": threshold,
                    "message": "No seeds ready for promotion"
                }
            
            # Import here to avoid circular dependency
            from app.agents.project_clustering.seed_promoter import create_project_from_seed
            from app.agents.project_clustering.seed_promoter import promotion_stats
            
            # Promote each seed
            promotions_successful = 0
            promotions_failed = 0
            promoted_projects = []
            
            for seed_data in seeds_ready:
                try:
                    # seed_data is dict from projectSeeds table
                    seed_name = seed_data.get("name", "Unknown")
                    
                    logger.info(f"🌱→🌳 [SEED PROMOTION] Promoting seed: {seed_name}")
                    promotion_result = await create_project_from_seed(user_id, seed_data)
                    
                    if promotion_result.get('success'):
                        promotions_successful += 1
                        promoted_projects.append({
                            "seed_name": seed_name,
                            "project_id": promotion_result.get('project_id'),
                            "project_name": promotion_result.get('project_name'),
                            "confidence": promotion_result.get('seed_confidence'),
                        })
                        
                        # Track for MAB reward calculation (done async)
                        await self._track_seed_promotion_for_mab(
                            user_id=user_id,
                            seed_data=seed_data,
                            project_id=promotion_result.get('project_id'),
                            threshold=threshold
                        )
                        
                        logger.info(f"✅ [SEED PROMOTION] Success: '{seed_name}' → '{promotion_result.get('project_name')}'")
                    else:
                        promotions_failed += 1
                        logger.error(f"❌ [SEED PROMOTION] Failed: {promotion_result.get('error')}")
                        
                except Exception as e:
                    promotions_failed += 1
                    logger.error(f"❌ [SEED PROMOTION] Exception promoting seed: {str(e)}")
            
            # Update global stats
            promotion_stats["total_promotions"] += len(seeds_ready)
            promotion_stats["successful_promotions"] += promotions_successful
            promotion_stats["failed_promotions"] += promotions_failed
            promotion_stats["last_promotion_time"] = datetime.now().timestamp()
            
            logger.info(f"🎉 [SEED PROMOTION] Complete: {promotions_successful} succeeded, {promotions_failed} failed")
            
            return {
                "success": True,
                "promotions": promotions_successful,
                "failed": promotions_failed,
                "threshold": threshold,
                "promoted_projects": promoted_projects
            }
            
        except Exception as e:
            logger.error(f"❌ [SEED PROMOTION] Exception in check_seed_promotion: {str(e)}")
            return {"success": False, "error": str(e)}

    async def _get_user_seed_threshold(self, user_id: str) -> float:
        """
        Get user's MAB-learned seed promotion threshold.
        
        Falls back to default if MAB not yet initialized for this user.
        
        Args:
            user_id: User ID
        
        Returns:
            Confidence threshold (0-1)
        """
        try:
            # Import here to avoid circular dependency
            from app.background_jobs.project_seed_mab import get_seed_threshold_for_user
            
            threshold = await get_seed_threshold_for_user(user_id)
            return threshold
            
        except Exception as e:
            logger.warning(f"⚠️ [SEED PROMOTION] Failed to get MAB threshold: {str(e)}, using default 0.7")
            return 0.7  # Default: "high" confidence seeds only

    async def _track_seed_promotion_for_mab(
        self, 
        user_id: str, 
        seed_data: Dict, 
        project_id: str,
        threshold: float
    ):
        """
        Track seed promotion event for MAB learning.
        
        The MAB will later compute reward based on project quality/activity
        and update the arm's Beta distribution.
        
        Args:
            user_id: User ID
            seed_data: Promoted seed dict
            project_id: Created project ID
            threshold: Threshold that was used for this promotion
        """
        try:
            # Import here to avoid circular dependency
            from app.background_jobs.project_seed_mab import track_seed_promotion_event
            
            await track_seed_promotion_event(
                user_id=user_id,
                seed_id=seed_data.get("_id") or seed_data.get("seedId"),
                project_id=project_id,
                threshold_used=threshold,
                seed_confidence=seed_data.get("confidence", 0.5)
            )
            
            logger.debug(f"📊 [SEED PROMOTION] Tracked promotion event for MAB learning")
            
        except Exception as e:
            logger.warning(f"⚠️ [SEED PROMOTION] Failed to track for MAB: {str(e)}")


# Global instance
lifecycle_manager = CrystalLifecycleManager()
