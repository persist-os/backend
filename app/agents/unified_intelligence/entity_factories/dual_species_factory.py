"""
DualSpeciesFactory - Orchestrates creation of both shards and stardust.

Handles DualSpeciesResponseAI which contains both shard and stardust data
from a single AI extraction pass.
"""

import logging
from typing import Dict

from app.models.shard_models import DualSpeciesResponseAI
from .factory_result import FactoryResult
from .shard_factory import ShardFactory
from .stardust_factory import StardustFactory

logger = logging.getLogger(__name__)


class DualSpeciesFactory:
    """
    BULLETPROOF Dual Species Factory - Handles Both Shards and Stardust
    
    Strategy:
    - ONLY accepts DualSpeciesResponseAI (typed, validated)
    - Uses dedicated factories for each species
    - ZERO parameter errors
    """
    
    @staticmethod
    async def create_from_dual_species_response(
        user_id: str, 
        dual_response: DualSpeciesResponseAI
    ) -> Dict[str, FactoryResult]:
        """
        Create both shards and stardust from dual species response.
        
        IMPOSSIBLE to have parameter errors because:
        1. dual_response is TYPED (DualSpeciesResponseAI)
        2. Uses bulletproof factories for each species
        3. No dynamic field mapping
        """
        results = {}
        
        if dual_response.shards:
            shard_result = await ShardFactory.create_batch_from_ai_shards(user_id, dual_response.shards)
            results["shards"] = shard_result
        else:
            results["shards"] = FactoryResult(success=True, created_ids=[])
        
        if dual_response.stardust_candidates:
            stardust_result = await StardustFactory.create_batch_from_ai_stardust(user_id, dual_response.stardust_candidates)
            results["stardust"] = stardust_result
        else:
            results["stardust"] = FactoryResult(success=True, created_ids=[])
        
        return results

