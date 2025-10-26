"""
Crystal Attachment System

Handles attaching new shard clusters to existing crystals instead of creating new ones.
This implements the attachment-first approach for crystal evolution.
"""

import logging
import time
from typing import List, Dict, Tuple, Optional
from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.convex_toolkit.api.crystal_convex import update_crystal
from app.convex_toolkit.convex_response_handler import unwrap_convex_response

logger = logging.getLogger(__name__)


class CrystalAttacher:
    """
    Handles attaching new shard clusters to existing crystals.
    """
    
    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
    
    async def attach_clusters_to_crystals(
        self,
        user_id: str,
        attachment_mappings: Dict[str, str],  # {cluster_name: crystal_id}
        shard_clusters: Dict[str, List[CrystalShard]]
    ) -> Tuple[List[Crystal], Dict[str, any]]:
        """
        Attach shard clusters to existing crystals.
        
        Args:
            user_id: User identifier
            attachment_mappings: Mapping of cluster names to crystal IDs
            shard_clusters: Original cluster data
            
        Returns:
            Tuple of (updated_crystals, attachment_stats)
        """
        try:
            self.logger.info(f"🔗 [CRYSTAL ATTACHER] Attaching {len(attachment_mappings)} clusters to existing crystals")
            
            updated_crystals = []
            attachment_stats = {
                "attachments_successful": 0,
                "attachments_failed": 0,
                "shards_attached": 0,
                "errors": []
            }
            
            for cluster_name, crystal_id in attachment_mappings.items():
                try:
                    cluster_shards = shard_clusters[cluster_name]
                    updated_crystal = await self._attach_cluster_to_crystal(
                        user_id, crystal_id, cluster_name, cluster_shards
                    )
                    
                    if updated_crystal:
                        updated_crystals.append(updated_crystal)
                        attachment_stats["attachments_successful"] += 1
                        attachment_stats["shards_attached"] += len(cluster_shards)
                        self.logger.info(f"✅ [CRYSTAL ATTACHER] Successfully attached cluster '{cluster_name}' to crystal '{updated_crystal.name}'")
                    else:
                        attachment_stats["attachments_failed"] += 1
                        self.logger.warning(f"⚠️ [CRYSTAL ATTACHER] Failed to attach cluster '{cluster_name}' to crystal {crystal_id}")
                        
                except Exception as e:
                    error_msg = f"Error attaching cluster '{cluster_name}' to crystal {crystal_id}: {str(e)}"
                    self.logger.error(f"❌ [CRYSTAL ATTACHER] {error_msg}")
                    attachment_stats["attachments_failed"] += 1
                    attachment_stats["errors"].append(error_msg)
            
            self.logger.info(f"🔗 [CRYSTAL ATTACHER] Attachment complete: {attachment_stats['attachments_successful']} successful, {attachment_stats['attachments_failed']} failed")
            return updated_crystals, attachment_stats
            
        except Exception as e:
            error_msg = f"Error in cluster attachment process: {str(e)}"
            self.logger.error(f"❌ [CRYSTAL ATTACHER] {error_msg}")
            return [], {"attachments_successful": 0, "attachments_failed": 0, "shards_attached": 0, "errors": [error_msg]}
    
    async def _attach_cluster_to_crystal(
        self,
        user_id: str,
        crystal_id: str,
        cluster_name: str,
        cluster_shards: List[CrystalShard]
    ) -> Optional[Crystal]:
        """
        Attach a cluster of shards to an existing crystal.
        
        Args:
            user_id: User identifier
            crystal_id: ID of the crystal to attach to
            cluster_name: Name of the cluster being attached
            cluster_shards: Shards in the cluster
            
        Returns:
            Updated crystal object or None if attachment failed
        """
        try:
            # Extract shard IDs for attachment
            shard_ids = [shard.convex_id for shard in cluster_shards if shard.convex_id]
            
            if not shard_ids:
                self.logger.warning(f"⚠️ [CRYSTAL ATTACHER] No valid shard IDs found in cluster '{cluster_name}'")
                return None
            
            # Prepare update data
            update_data = {
                "observation_count": len(shard_ids),  # Update observation count
                "updated_at": time.time(),  # Update timestamp
            }
            
            # Add cluster-specific insights
            cluster_insights = self._extract_cluster_insights(cluster_shards)
            if cluster_insights:
                update_data["additional_insights"] = cluster_insights
            
            # Update the crystal
            response = await update_crystal(crystal_id, update_data, add_shard_ids=shard_ids)
            
            # Handle ConvexResponse object properly
            if response and hasattr(response, 'success') and response.success:
                # Return the updated crystal
                crystal_data = response.data if hasattr(response, 'data') else {}
                return Crystal(**crystal_data)
            else:
                error_msg = response.error if hasattr(response, 'error') else "Unknown error" if response else "No response"
                self.logger.error(f"❌ [CRYSTAL ATTACHER] Failed to update crystal {crystal_id}: {error_msg}")
                return None
                
        except Exception as e:
            self.logger.error(f"❌ [CRYSTAL ATTACHER] Error attaching cluster to crystal: {str(e)}")
            return None
    
    def _extract_cluster_insights(self, cluster_shards: List[CrystalShard]) -> List[str]:
        """Extract key insights from cluster shards for attachment."""
        insights = []
        
        for shard in cluster_shards:
            if hasattr(shard, 'what_it_reveals') and shard.what_it_reveals:
                insights.append(shard.what_it_reveals)
        
        return insights


# Global instance
crystal_attacher = CrystalAttacher()
