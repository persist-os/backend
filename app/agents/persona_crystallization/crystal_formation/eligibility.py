"""
Crystal Formation Eligibility Checker

Determines if a user is eligible for crystal formation based on:
- Shard count thresholds
"""

import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

from app.convex_toolkit.models.base import ConvexResponse
from app.convex_toolkit.api.crystal_shards_convex import get_shards

logger = logging.getLogger(__name__)


@dataclass
class EligibilityResponse:
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


async def check_formation_eligibility(
    user_id: str,
    min_shards: int = 10,  # Increased requirement for crystal formation
    min_days_since_last_run: float = 0.25  # Added parameter for consistency with orchestrator
) -> EligibilityResponse:
    """
    Check if user is eligible for crystal formation.
    
    Args:
        user_id: User ID to check
        min_shards: Minimum shards required (default: 10)
        min_days_since_last_run: Minimum days since last formation run (default: 0.25 = 6 hours)
        
    Returns:
        EligibilityResponse with eligibility data
    """
    try:
        logger.info(f"🔍 [ELIGIBILITY] ===== FORMATION ELIGIBILITY CHECK STARTED =====")
        logger.info(f"🔍 [ELIGIBILITY] User ID: {user_id}")
        logger.info(f"🔍 [ELIGIBILITY] Threshold: {min_shards} shards required")
        logger.info(f"🔍 [ELIGIBILITY] Cooldown: {min_days_since_last_run} days since last run")
        
        # Get user's current shard count with detailed logging
        try:
            logger.info(f"📡 [ELIGIBILITY] Calling get_shards API for user {user_id}...")
            shards_response = await get_shards(user_id, limit=1000)  # Use same limit as formation orchestrator
            
            # Log the raw response for debugging
            logger.info(f"📡 [ELIGIBILITY] Raw API response type: {type(shards_response)}")
            logger.info(f"📡 [ELIGIBILITY] Raw API response keys: {list(shards_response.keys()) if isinstance(shards_response, dict) else 'Not a dict'}")
            
            # get_shards returns a dict, not a ConvexResponse object
            if shards_response.get("success", False):
                shards = shards_response.get("data", [])
                shard_count = len(shards)
                
                # Enhanced logging for shard analysis
                logger.info(f"📊 [ELIGIBILITY] ===== SHARD RETRIEVAL SUCCESS =====")
                logger.info(f"📊 [ELIGIBILITY] Total shards retrieved: {shard_count}")
                
                if shard_count > 0:
                    # Analyze shard details for debugging
                    shard_dimensions = {}
                    shard_sources = {}
                    shard_confidence_levels = {}
                    recent_shards = 0
                    import time
                    
                    for i, shard in enumerate(shards[:10]):  # Log details for first 10 shards
                        shard_id = shard.get('_id', f'unknown_{i}')
                        dimension = shard.get('dimension', 'unknown')
                        source = shard.get('source', 'unknown')
                        confidence = shard.get('confidence_level', 'unknown')
                        creation_time = shard.get('_creationTime', 0)
                        
                        # Count by categories
                        shard_dimensions[dimension] = shard_dimensions.get(dimension, 0) + 1
                        shard_sources[source] = shard_sources.get(source, 0) + 1
                        shard_confidence_levels[confidence] = shard_confidence_levels.get(confidence, 0) + 1
                        
                        # Check if shard is recent (within last 24 hours)
                        if creation_time and (time.time() * 1000 - creation_time) < (24 * 60 * 60 * 1000):
                            recent_shards += 1
                        
                        logger.info(f"📊 [ELIGIBILITY] Shard {i+1}: ID={shard_id}, dimension={dimension}, source={source}, confidence={confidence}")
                    
                    logger.info(f"📊 [ELIGIBILITY] ===== SHARD ANALYSIS =====")
                    logger.info(f"📊 [ELIGIBILITY] Dimensions distribution: {shard_dimensions}")
                    logger.info(f"📊 [ELIGIBILITY] Sources distribution: {shard_sources}")
                    logger.info(f"📊 [ELIGIBILITY] Confidence levels: {shard_confidence_levels}")
                    logger.info(f"📊 [ELIGIBILITY] Recent shards (24h): {recent_shards}")
                    
                else:
                    logger.warning(f"📊 [ELIGIBILITY] No shards found for user {user_id}")
                    
            else:
                error_msg = shards_response.get("error", "Unknown error")
                logger.error(f"❌ [ELIGIBILITY] API call failed: {error_msg}")
                logger.error(f"❌ [ELIGIBILITY] Full response: {shards_response}")
                return EligibilityResponse(
                    success=False,
                    error=f"Failed to retrieve user shards: {error_msg}"
                )
            
        except Exception as e:
            logger.error(f"❌ [ELIGIBILITY] Exception during shard retrieval: {str(e)}")
            logger.error(f"❌ [ELIGIBILITY] Exception type: {type(e)}")
            import traceback
            logger.error(f"❌ [ELIGIBILITY] Full traceback: {traceback.format_exc()}")
            return EligibilityResponse(
                success=False,
                error=f"Error retrieving shards: {str(e)}"
            )
        
        
        # Check eligibility conditions
        has_enough_shards = shard_count >= min_shards
        is_eligible = has_enough_shards
        
        logger.info(f"✅ [ELIGIBILITY] ===== ELIGIBILITY EVALUATION =====")
        logger.info(f"✅ [ELIGIBILITY] Shard requirement: {shard_count} >= {min_shards} = {has_enough_shards}")
        logger.info(f"✅ [ELIGIBILITY] Overall eligible: {is_eligible}")
        
        # Build response with detailed information
        eligibility_data = {
            "eligible": is_eligible,
            "shardCount": shard_count,
            "minimumShards": min_shards,
            "daysSinceLastRun": min_days_since_last_run,  # Include for consistency
            "reasons": {}
        }
        
        # Add specific reasons if not eligible
        if not is_eligible:
            reasons = []
            if not has_enough_shards:
                reasons.append(f"Not enough shards ({shard_count}/{min_shards} required)")
                eligibility_data["reasons"]["insufficient_shards"] = True
            
            eligibility_data["reasons"]["message"] = "; ".join(reasons)
            logger.warning(f"❌ [ELIGIBILITY] User NOT eligible: {'; '.join(reasons)}")
        else:
            logger.info(f"✅ [ELIGIBILITY] User IS eligible for crystal formation!")
        
        logger.info(f"✅ [ELIGIBILITY] ===== FORMATION ELIGIBILITY CHECK COMPLETED =====")
        
        return EligibilityResponse(
            success=True,
            data=eligibility_data
        )
        
    except Exception as e:
        logger.error(f"❌ [ELIGIBILITY] Unexpected error: {str(e)}")
        return EligibilityResponse(
            success=False,
            error=f"Unexpected error during eligibility check: {str(e)}"
        )
