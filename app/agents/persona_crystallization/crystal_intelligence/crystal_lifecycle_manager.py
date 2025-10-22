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

logger = logging.getLogger(__name__)

class CrystalLifecycleManager:
    """Manages crystal lifecycle including caps, archival, relationships, and seed promotion."""
    
    def __init__(self, max_crystals_per_user: int = 20):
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

    # =========================================================================
    # 🌟 STARDUST LIFECYCLE MANAGEMENT MOVED TO SEPARATE SYSTEM
    # =========================================================================
    # Stardust promotion logic has been moved to maintain clean species separation:
    #   - Crystal Lifecycle Manager: Manages consciousness crystals ("Who You Are")
    #   - Stardust Lifecycle Manager: Manages star organisms ("What You Do")
    #
    # For stardust promotion, use:
    #   from app.agents.stardust_system.stardust_lifecycle_manager import stardust_lifecycle_manager
    #   await stardust_lifecycle_manager.check_stardust_promotion(user_id)
    # =========================================================================


# Global instance
lifecycle_manager = CrystalLifecycleManager()
