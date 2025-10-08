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
# Simple ID check - just ensure it's a non-empty string
def is_valid_convex_id(id_value):
    """Check if ID is a non-empty string - Convex will validate the actual format"""
    return isinstance(id_value, str) and len(id_value) > 0

logger = logging.getLogger(__name__)

def filter_crystals_by_type(
    crystals: List[Crystal], 
    include_types: Optional[List[str]] = None,
    exclude_types: Optional[List[str]] = None
) -> List[Crystal]:
    """
    Filter crystals by type for domain separation.
    
    Critical for maintaining separation between persona crystals and project seeds.
    Persona crystals are subject to the 15 crystal limit, project seeds are not.
    
    Args:
        crystals: List of crystals to filter
        include_types: Only include these types (None = all types)
        exclude_types: Exclude these types (None = exclude none)
    
    Returns:
        Filtered list of crystals
    
    Examples:
        # Get only persona crystals (exclude seeds)
        persona_crystals = filter_crystals_by_type(all_crystals, exclude_types=["project_seed"])
        
        # Get only project seeds
        seeds = filter_crystals_by_type(all_crystals, include_types=["project_seed"])
    """
    filtered = crystals
    
    if include_types is not None:
        filtered = [
            c for c in filtered 
            if c.crystal_type in include_types
        ]
    
    if exclude_types is not None:
        filtered = [
            c for c in filtered 
            if c.crystal_type not in exclude_types
        ]
    
    return filtered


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
    
    async def get_existing_persona_crystals(self, user_id: str) -> List[Crystal]:
        """
        Get only persona crystals (exclude project seeds).
        
        Persona crystals are subject to the 15 crystal limit and lifecycle management.
        Project seeds are excluded from this count and have their own lifecycle.
        
        Returns:
            List of persona crystals (crystal_type != "project_seed")
        """
        try:
            all_crystals = await self.get_existing_crystals(user_id)
            persona_crystals = filter_crystals_by_type(all_crystals, exclude_types=["project_seed"])
            
            logger.debug(f"📊 [CRYSTAL DB] User {user_id}: {len(persona_crystals)} persona crystals, "
                        f"{len(all_crystals) - len(persona_crystals)} project seeds")
            
            return persona_crystals
        except Exception as e:
            logger.error(f"Error fetching persona crystals: {str(e)}")
            return []
    
    async def get_existing_project_seeds(self, user_id: str) -> List:
        """
        Get only project seeds from dedicated projectSeeds table.
        
        Project seeds are emergent project opportunities that are NOT subject to
        the 15 crystal persona limit.
        
        Returns:
            List of project seed dicts from projectSeeds table
        """
        try:
            from app.convex_toolkit.api.project_seeds import list_project_seeds
            
            result = await list_project_seeds(user_id, include_promoted=True)
            if result.get("success"):
                project_seeds = result.get("data", [])
                logger.debug(f"🌱 [CRYSTAL DB] User {user_id}: {len(project_seeds)} project seeds")
                return project_seeds
            else:
                logger.error(f"Error fetching project seeds: {result.get('error')}")
                return []
        except Exception as e:
            logger.error(f"Error fetching project seeds: {str(e)}")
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
        """
        Save new crystal to Convex database using ATOMIC operation.
        
        This automatically marks the crystal's shards as consumed in the SAME transaction.
        This is the correct way to create crystals - it ensures consistency and prevents
        the "already consumed" errors that occur with separate marking operations.
        """
        try:
            from app.convex_toolkit.api.crystal_convex import create_crystal_with_shards_atomic
            
            # Extract shard IDs from the crystal
            shard_ids = crystal.shardIds or []
            
            if not shard_ids:
                logger.warning(f"⚠️ [CRYSTAL DB] Crystal '{crystal.name}' has no shard IDs - this may be intentional for some crystal types")
            
            # Use atomic creation that marks shards consumed in same transaction
            logger.info(f"💎 [CRYSTAL DB] Atomically creating crystal '{crystal.name}' with {len(shard_ids)} shards")
            
            response = await create_crystal_with_shards_atomic(
                user_id=user_id,
                crystal=crystal,
                shard_ids=shard_ids
            )
            
            if not response.get("success"):
                raise Exception(f"Atomic crystal save failed: {response.get('error')}")
            
            # Extract results from atomic operation
            result_data = response.get("data", {})
            
            # Handle nested response structure from HTTP API (same pattern as get_crystals)
            # The HTTP endpoint wraps the mutation result, creating: { success, data: { success, data: {...} } }
            if isinstance(result_data, dict) and "success" in result_data and "data" in result_data:
                # Unwrap the nested structure to get the actual mutation result
                result_data = result_data.get("data", {})
            
            crystal_id = result_data.get("crystalId")
            shardsMarked = result_data.get("shardsMarked", 0)
            shardsFailed = result_data.get("shardsFailed", 0)
            errors = result_data.get("errors", [])
            
            if crystal_id:
                crystal.convex_id = crystal_id
                logger.info(f"✅ [CRYSTAL DB] Crystal '{crystal.name}' saved atomically")
                logger.info(f"   • Crystal ID: {crystal_id}")
                logger.info(f"   • Shards marked: {shardsMarked}/{len(shard_ids)}")
                if shardsFailed > 0:
                    logger.warning(f"   • Shards failed: {shardsFailed}")
                if errors:
                    logger.warning(f"   • Errors: {errors}")
            else:
                raise Exception("No crystal ID returned from atomic operation")
                
        except Exception as e:
            logger.error(f"❌ [CRYSTAL DB] Error saving crystal atomically: {str(e)}")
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
