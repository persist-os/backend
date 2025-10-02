"""
Crystal Formation Tracker Module

Handles formation run management and event tracking:
- Creating and ensuring formation run IDs
- Tracking formation events and stats
- Managing formation lifecycle

Separated from main management system for cleaner architecture.
"""

import logging
from typing import Dict, Optional
from datetime import datetime

from app.convex_toolkit.api.formation_convex import mutate_formation_data, start_formation
# Simple ID check - just ensure it's a non-empty string
def is_valid_convex_id(id_value):
    """Check if ID is a non-empty string - Convex will validate the actual format"""
    return isinstance(id_value, str) and len(id_value) > 0

logger = logging.getLogger(__name__)

class CrystalFormationTracker:
    """Handles formation run management and event tracking."""
    
    async def ensure_formation_run(self, user_id: str, formation_run_id: Optional[str], initial_data: Dict) -> str:
        """
        Ensure we have a valid Convex formation run ID.
        Creates a new formation run if none provided or if the provided ID is not a valid Convex ID.
        """
        try:
            # If we have a valid Convex ID, use it as-is
            if formation_run_id and is_valid_convex_id(formation_run_id):
                logger.info(f"🔮 [FORMATION] Using existing formation run: {formation_run_id}")
                return formation_run_id
            
            # Create a new formation run with proper Convex ID
            formation_data = {
                "userId": user_id,
                "status": "running",
                "input_shard_count": initial_data.get("shard_count", 0),
                "trigger_type": "manual_trigger",
                "formation_version": "v2.0",
                "started_at": int(datetime.now().timestamp() * 1000),
                # Include additional tracking fields
                "crystal_count": initial_data.get("crystal_count", 0),
            }
            
            response = await start_formation(user_id, formation_data)
            
            if response.success:
                # The response.data contains the new formation run ID (Convex-generated)
                new_run_id = response.data
                logger.info(f"🔮 [FORMATION] Created new formation run: {new_run_id}")
                return new_run_id
            else:
                error_msg = response.error or 'Unknown error'
                logger.error(f"Failed to create formation run: {error_msg}")
                raise Exception(f"Failed to create formation run: {error_msg}")
                
        except Exception as e:
            logger.error(f"Error ensuring formation run: {str(e)}")
            raise Exception(f"Cannot proceed without valid formation run: {str(e)}")

    async def track_formation_event(self, user_id: str, formation_run_id: str, event_type: str, data: Dict):
        """Track events in the formation system."""
        try:
            # Handle case where formation_run_id might be a response dict instead of a string
            if isinstance(formation_run_id, dict):
                if formation_run_id.get("success") and formation_run_id.get("data"):
                    formation_run_id = formation_run_id["data"]
                    logger.debug(f"Extracted formation_run_id from response dict: {formation_run_id}")
                else:
                    logger.warning(f"Invalid formation_run_id dict for tracking event {event_type}: {formation_run_id}")
                    return
            
            # Validate formation_run_id before proceeding
            if not formation_run_id or formation_run_id == "None" or not is_valid_convex_id(formation_run_id):
                logger.warning(f"Invalid formation_run_id for tracking event {event_type}: {formation_run_id}")
                return
            
            # Map data fields to only include fields allowed by the Convex validator
            allowed_fields = {
                "clusters_formed", "completed_at", "crystals_created", "crystals_failed", 
                "duration_ms", "error_message", "formation_version", "input_shard_count", 
                "started_at", "status", "trigger_type", "userId",
                # Additional tracking fields now supported by schema
                "crystal_count", "crystals_updated", "crystals_merged", "crystals_archived",
                "evolution_events", "vector_matches_found", "agent_recommendations_used"
            }
            
            # Build the formation data with only allowed fields
            formation_data = {
                "formation_version": "v2.0",
                "input_shard_count": data.get("shard_count", data.get("input_shard_count", 0)),
                "started_at": int(datetime.now().timestamp() * 1000),
                "status": "running",
                "trigger_type": "manual_trigger",
                "userId": user_id,
            }
            
            # Add only allowed fields from the data
            for key, value in data.items():
                if key in allowed_fields and key not in formation_data:
                    formation_data[key] = value
            
            logger.debug(f"Tracking formation event {event_type} for run {formation_run_id}")
            await mutate_formation_data(
                operation="track_event",
                user_id=user_id,
                runId=formation_run_id,
                data=formation_data
            )
        except Exception as e:
            logger.warning(f"Failed to track formation event {event_type}: {str(e)}")
            # Don't fail the whole operation if tracking fails


# Global instance
formation_tracker = CrystalFormationTracker()
