"""
Crystal Database Operations Module

Handles all database CRUD operations for crystals:
- Saving new crystals to Convex
- Updating existing crystals
- Fetching crystals with fallbacks
- Finding crystals by ID or criteria

Separated from main management system for cleaner architecture.
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime

from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.crystal_convex import get_crystals, mutate_crystal_data
from app.utility.id_validation import is_valid_convex_id

logger = logging.getLogger(__name__)

class CrystalDatabaseOperations:
    """Handles all crystal database operations."""
    
    async def get_existing_crystals(self, user_id: str) -> List[Crystal]:
        """Get all existing crystals for user."""
        try:
            response = await get_crystals(user_id, limit=1000)
            if response.get("success"):
                crystal_data = response.get("data", [])
                crystals = []
                for data in crystal_data:
                    if isinstance(data, dict):
                        # Ensure the Convex ID is properly mapped before creating the Crystal
                        if "_id" in data and "convex_id" not in data:
                            data["convex_id"] = data["_id"]
                        crystal = Crystal(**data)
                        crystals.append(crystal)
                return crystals
            return []
        except Exception as e:
            logger.error(f"Error fetching existing crystals: {str(e)}")
            return []

    async def get_existing_crystals_with_fallback(self, user_id: str) -> List[Crystal]:
        """Get existing crystals with fallback to empty list if any error occurs."""
        try:
            return await self.get_existing_crystals(user_id)
        except Exception as e:
            logger.warning(f"⚠️ [CRYSTAL DB] Failed to get existing crystals, using empty list fallback: {str(e)}")
            return []

    async def find_crystal_by_id(self, user_id: str, crystal_id: str) -> Optional[Crystal]:
        """Find a specific crystal by ID."""
        try:
            response = await get_crystals(user_id, limit=1000)
            if response.get("success"):
                crystal_data = response.get("data", [])
                for data in crystal_data:
                    if isinstance(data, dict) and data.get("crystal_id") == crystal_id:
                        return Crystal(**data)
            return None
        except Exception as e:
            logger.error(f"Error finding crystal by ID: {str(e)}")
            return None

    async def save_crystal_to_database(self, user_id: str, crystal: Crystal):
        """Save new crystal to Convex database with duplicate check."""
        try:
            # First check if a crystal with this crystal_id already exists
            existing_crystals = await self.get_existing_crystals(user_id)
            for existing in existing_crystals:
                if existing.crystal_id == crystal.crystal_id:
                    logger.warning(f"🔄 [CRYSTAL DB] Crystal with ID {crystal.crystal_id} already exists, skipping save")
                    return  # Don't save duplicate
            
            crystal_data = crystal.to_convex_payload()
            crystal_data["userId"] = user_id
            
            response = await mutate_crystal_data(
                table="crystals",
                operation="create",
                data=crystal_data
            )
            
            if not response.get("success"):
                raise Exception(f"Database save failed: {response.get('error')}")
                
            # Store the Convex ID that was returned from the database
            if response.get("data") and isinstance(response["data"], dict):
                convex_id = response["data"].get("data")
                if convex_id:
                    crystal.convex_id = convex_id
                    logger.info(f"✅ [CRYSTAL DB] Crystal '{crystal.name}' saved with Convex ID: {convex_id}")
                
        except Exception as e:
            logger.error(f"Error saving crystal to database: {str(e)}")
            raise

    async def update_crystal_in_database(self, user_id: str, crystal: Crystal):
        """Update crystal in Convex database."""
        try:
            # Use the actual Convex ID for updates, not the custom crystal_id
            if not crystal.convex_id:
                raise Exception(f"Cannot update crystal '{crystal.name}': missing Convex ID")
            
            crystal_data = crystal.to_convex_payload()
            crystal_data["userId"] = user_id
            
            # Remove archival fields from regular updates - archival should only happen through archive_crystal
            crystal_data.pop('archived', None)
            crystal_data.pop('archived_at', None)
            
            response = await mutate_crystal_data(
                table="crystals",
                operation="update",
                crystalId=crystal.convex_id,  # Use Convex ID, not custom crystal_id
                data={
                    "userId": user_id,
                    **crystal_data
                }
            )
            
            if not response.get("success"):
                raise Exception(f"Database update failed: {response.get('error')}")
                
        except Exception as e:
            logger.error(f"Error updating crystal in database: {str(e)}")
            raise

    async def update_crystal_by_id_in_database(self, user_id: str, convex_id: str, update_data: Dict):
        """Update crystal in Convex database using Convex ID."""
        try:
            if not convex_id:
                raise Exception("Cannot update crystal: missing Convex ID")
                
            response = await mutate_crystal_data(
                table="crystals",
                operation="update",
                crystalId=convex_id,  # Use actual Convex ID
                data={
                    "userId": user_id,
                    **update_data
                }
            )
            
            if not response.get("success"):
                raise Exception(f"Database update failed: {response.get('error')}")
                
        except Exception as e:
            logger.error(f"Error updating crystal in database: {str(e)}")
            raise

    async def archive_crystal(self, user_id: str, crystal: Crystal, formation_run_id: str):
        """Archive a crystal (soft delete or move to archive table)."""
        try:
            # Use the Convex ID - this is required for database operations
            if not crystal.convex_id:
                raise Exception(f"Cannot archive crystal '{crystal.name}': missing Convex ID")
            
            # Mark as archived
            await self.update_crystal_by_id_in_database(
                user_id, 
                crystal.convex_id,  # Use proper Convex ID
                {"archived": True, "archived_at": int(datetime.now().timestamp() * 1000)}
            )
            
            logger.info(f"📦 [CRYSTAL DB] Archived crystal: '{crystal.name}'")
            
        except Exception as e:
            logger.error(f"Error archiving crystal: {str(e)}")
            raise


# Global instance
crystal_db_ops = CrystalDatabaseOperations()
