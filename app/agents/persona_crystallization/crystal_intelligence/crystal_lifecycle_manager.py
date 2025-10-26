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
from app.agents.persona_crystallization.entities.storage import get_storage_for_entity_type
from app.agents.persona_crystallization.crystal_intelligence.crystal_calculator import crystal_calculator
from app.agents.persona_crystallization.crystal_formation.crystal_formation_tracker import formation_tracker

logger = logging.getLogger(__name__)

class CrystalLifecycleManager:
    """Manages crystal lifecycle including caps, archival, relationships, and seed promotion."""
    
    def __init__(self, max_crystals_per_user: int = 20):
        self.max_crystals_per_user = max_crystals_per_user
        self.seed_promotion_enabled = True  # Feature flag for gradual rollout

    async def archive_crystal(self, user_id: str, crystal: Crystal, formation_run_id: str):
        """Archive a crystal and track the event."""
        try:
            # Archive crystal using EntityStorage
            storage = get_storage_for_entity_type("crystal")
            await storage.update(
                entity_id=crystal.convex_id,
                updates={"archived": True, "archived_at": int(datetime.now().timestamp() * 1000)}
            )
            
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

# Global instance
lifecycle_manager = CrystalLifecycleManager()
