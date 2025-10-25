"""
Crystal Fallback Handler Module

Handles all fallback and emergency save logic:
- Fallback matching strategies when vector search fails
- Emergency crystal saves when all else fails
- Simple text-based matching as backup
- Crystal merging fallbacks

Separated from main management system for cleaner architecture.
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.agents.persona_crystallization.entities.storage import get_storage_for_entity_type
from app.agents.persona_crystallization.entities.processor import EntityProcessor
from app.agents.persona_crystallization.crystal_intelligence.crystal_calculator import crystal_calculator

logger = logging.getLogger(__name__)

class CrystalFallbackHandler:
    """Handles fallback operations and emergency saves for crystal processing."""
    
    def __init__(self, similarity_threshold: float = 0.60):
        self.similarity_threshold = similarity_threshold
    
    async def find_matches_with_fallback(self, user_id: str, new_crystal: Crystal, context_query: str, at_crystal_limit: bool):
        """Find crystal matches with aggressive threshold adjustment and fallbacks."""
        try:
            # Adjust thresholds if at limit
            original_threshold = self.similarity_threshold
            if at_crystal_limit:
                self.similarity_threshold = max(0.45, self.similarity_threshold - 0.15)
                logger.info(f"🔍 [FALLBACK] Lowering similarity threshold to {self.similarity_threshold:.2f} for aggressive matching")
            
            # Import here to avoid circular imports
            from app.agents.persona_crystallization.crystal_formation.crystal_matching import find_crystal_matches
            matches = await find_crystal_matches(user_id, new_crystal, context_query)
            
            # Restore threshold
            self.similarity_threshold = original_threshold
                
            return matches
        except Exception as e:
            logger.warning(f"⚠️ [FALLBACK] Vector matching failed, trying simple text matching: {str(e)}")
            # Always try text matching fallback - crystal formation should never fail due to embedding issues
            try:
                return await self.simple_text_matching_fallback(user_id, new_crystal)
            except Exception as text_fallback_error:
                logger.warning(f"⚠️ [FALLBACK] Text matching also failed: {str(text_fallback_error)} - returning empty matches")
                # Return empty matches rather than failing - crystal formation can continue without matches
                return []

    async def simple_text_matching_fallback(self, user_id: str, new_crystal: Crystal) -> List:
        """Simple text-based matching as fallback when vector search fails."""
        try:
            # Get crystals using EntityStorage and filter persona crystals
            storage = get_storage_for_entity_type("crystal")
            all_crystals_data = await storage.list(user_id)
            
            # Convert to Crystal objects and filter persona crystals
            all_crystals = []
            for crystal_data in all_crystals_data:
                try:
                    crystal = Crystal(**crystal_data)
                    all_crystals.append(crystal)
                except Exception as e:
                    logger.warning(f"⚠️ [FALLBACK] Failed to parse crystal data: {e}")
                    continue
            
            # Filter persona crystals (exclude project seeds)
            existing_crystals = [c for c in all_crystals if c.crystal_type != "project_seed"]
            if not existing_crystals:
                return []
            
            # Simple keyword matching
            new_keywords = set((new_crystal.name or "").lower().split() + 
                             (new_crystal.core_insight or "").lower().split() +
                             [new_crystal.dimension or ""])
            new_keywords = {w for w in new_keywords if len(w) > 2}  # Filter short words
            
            matches = []
            for crystal in existing_crystals:
                existing_keywords = set((crystal.name or "").lower().split() + 
                                      (crystal.core_insight or "").lower().split() +
                                      [crystal.dimension or ""])
                existing_keywords = {w for w in existing_keywords if len(w) > 2}
                
                # Simple intersection-based similarity
                if new_keywords and existing_keywords:
                    overlap = len(new_keywords.intersection(existing_keywords))
                    total = len(new_keywords.union(existing_keywords))
                    similarity = overlap / total if total > 0 else 0
                    
                    if similarity > 0.3:  # Lower threshold for text matching
                        matches.append((crystal, similarity, "text_keyword_match"))
            
            # Sort by similarity
            matches.sort(key=lambda x: x[1], reverse=True)
            logger.info(f"🔤 [FALLBACK] Simple text matching found {len(matches)} potential matches")
            return matches[:3]  # Return top 3 matches
            
        except Exception as e:
            logger.warning(f"⚠️ [FALLBACK] Simple text matching also failed: {str(e)}")
            return []

    async def find_crystal_by_dimension_for_update(self, user_id: str, new_crystal: Crystal) -> Optional[Crystal]:
        """
        Find an existing crystal in the same dimension that can be updated.
        Used as fallback when at crystal limit and no vector matches found.
        Only matches against persona crystals (excludes project seeds).
        """
        try:
            # Get crystals using EntityStorage and filter persona crystals
            storage = get_storage_for_entity_type("crystal")
            all_crystals_data = await storage.list(user_id)
            
            # Convert to Crystal objects and filter persona crystals
            all_crystals = []
            for crystal_data in all_crystals_data:
                try:
                    crystal = Crystal(**crystal_data)
                    all_crystals.append(crystal)
                except Exception as e:
                    logger.warning(f"⚠️ [FALLBACK] Failed to parse crystal data: {e}")
                    continue
            
            # Filter persona crystals (exclude project seeds)
            existing_crystals = [c for c in all_crystals if c.crystal_type != "project_seed"]
            
            # Look for crystals in the same dimension
            dimension_matches = [
                c for c in existing_crystals 
                if c.dimension == new_crystal.dimension
            ]
            
            if not dimension_matches:
                # Try secondary dimensions as fallback
                for crystal in existing_crystals:
                    if (crystal.secondary_dimensions and 
                        new_crystal.dimension in crystal.secondary_dimensions):
                        dimension_matches.append(crystal)
            
            if dimension_matches:
                # Sort by relevance and pick the best candidate for update
                dimension_matches.sort(key=crystal_calculator.crystal_relevance_score, reverse=False)  # Lower score = better candidate for update
                best_candidate = dimension_matches[0]
                
                logger.info(f"📂 [FALLBACK] Found dimension match for update: '{best_candidate.name}' "
                          f"(dimension: {best_candidate.dimension}, relevance: {crystal_calculator.crystal_relevance_score(best_candidate):.3f})")
                return best_candidate
            
            return None
            
        except Exception as e:
            logger.error(f"Error finding crystal by dimension: {str(e)}")
            return None

    async def safe_update_crystal(self, user_id: str, target_crystal: Crystal, new_crystal: Crystal, 
                                 source_shards: List[CrystalShard], formation_run_id: str, match_type: str, 
                                 match_score: float = 0.8, match_reason: str = "safe_update") -> Dict:
        """Safely update a crystal with comprehensive error handling."""
        try:
            # Import here to avoid circular imports
            from app.agents.persona_crystallization.crystal_intelligence.crystal_evolution import evolve_existing_crystal
            
            evolved_crystal = await evolve_existing_crystal(
                user_id, target_crystal, new_crystal, source_shards, formation_run_id, "strengthened"
            )
            # Update crystal using EntityStorage
            storage = get_storage_for_entity_type("crystal")
            await storage.update(
                entity_id=evolved_crystal.convex_id,
                updates=evolved_crystal.to_convex_payload()
            )
            
            # NOTE: Embedding regeneration happens in batch AFTER all crystals are processed
            logger.info(f"✅ [FALLBACK] Successfully updated crystal via {match_type}: '{evolved_crystal.name}' (embedding will be regenerated in batch)")
            
            return {
                "crystal": evolved_crystal,
                "action": "updated",
                "evolution_event": True,
                "vector_match_used": match_type.startswith("vector"),
                "agent_recommendation_used": match_type == "agent_recommendation",
                "match_score": match_score,
                "match_reason": match_reason,
                "fallback_level": "none" if match_type in ["vector_match", "agent_recommendation"] else "fallback"
            }
        except Exception as e:
            logger.error(f"❌ [FALLBACK] Safe update failed for {match_type}: {str(e)}")
            # Fallback to simple merge
            return await self.simple_crystal_merge(user_id, target_crystal, new_crystal, source_shards, formation_run_id, match_type)

    async def simple_crystal_merge(self, user_id: str, target_crystal: Crystal, new_crystal: Crystal,
                                   source_shards: List[CrystalShard], formation_run_id: str, match_type: str) -> Dict:
        """Simple crystal merge when advanced evolution fails."""
        try:
            logger.info(f"🔄 [FALLBACK] Attempting simple merge for {match_type}")
            
            # Simple merge: combine insights and update basic fields
            merged_crystal = Crystal(**target_crystal.dict())
            
            # Combine insights
            if new_crystal.core_insight and new_crystal.core_insight not in (merged_crystal.core_insight or ""):
                merged_crystal.description = f"{merged_crystal.description or ''}\n\nAdditional insight: {new_crystal.core_insight}".strip()
            
            # Add shard IDs
            if merged_crystal.shardIds is None:
                merged_crystal.shardIds = []
            shard_ids = [s.convex_id for s in source_shards if s.convex_id]
            merged_crystal.shardIds.extend(shard_ids)
            
            # Update counts
            merged_crystal.observation_count = (merged_crystal.observation_count or 0) + len(source_shards)
            merged_crystal.last_evolution = int(datetime.now().timestamp() * 1000)
            merged_crystal.updatedAt = int(datetime.now().timestamp() * 1000)
            
            # Update crystal using EntityStorage
            storage = get_storage_for_entity_type("crystal")
            await storage.update(
                entity_id=merged_crystal.convex_id,
                updates=merged_crystal.to_convex_payload()
            )
            
            logger.info(f"✅ [FALLBACK] Simple merge successful for {match_type}")
            return {
                "crystal": merged_crystal,
                "action": "updated",
                "evolution_event": True,
                "vector_match_used": False,
                "agent_recommendation_used": False,
                "match_score": 0.5,
                "match_reason": f"simple_merge_{match_type}",
                "fallback_level": "simple_merge"
            }
        except Exception as e:
            logger.error(f"❌ [FALLBACK] Simple merge also failed: {str(e)}", exc_info=True)
            # Don't create emergency crystals - raise error
            raise Exception(f"Merge failed for crystal '{new_crystal.name}': {str(e)}")

    async def emergency_crystal_save(self, user_id: str, new_crystal: Crystal, source_shards: List[CrystalShard],
                                    formation_run_id: str, existing_crystals: List[Crystal], failure_reason: str) -> Dict:
        """
        Emergency crystal save - always succeeds, tracks the data somehow.
        
        CRITICAL: Preserves crystal's existing shardIds if set. Only uses source_shards as fallback.
        """
        logger.warning(f"🚨 [FALLBACK] EMERGENCY SAVE triggered due to: {failure_reason}")
        
        try:
            # PRESERVE existing shardIds from the crystal if already set
            # Only use source_shards as fallback
            preserved_shard_ids = new_crystal.shardIds if new_crystal.shardIds else []
            if not preserved_shard_ids:
                preserved_shard_ids = [s.convex_id for s in source_shards if s.convex_id]
                logger.warning(f"🔗 [FALLBACK] Using source_shards for shardIds: {len(preserved_shard_ids)} shards")
            else:
                logger.info(f"🔗 [FALLBACK] Preserved crystal's existing shardIds: {len(preserved_shard_ids)} shards")
            
            # Try to create minimal crystal with just essential data
            emergency_crystal = Crystal(
                user_id=user_id,
                crystal_id=f"emergency_{user_id}_{int(datetime.now().timestamp() * 1000)}",
                name=new_crystal.name or "Emergency Crystal Pattern",
                dimension=new_crystal.dimension or "general",
                core_insight=new_crystal.core_insight or "Pattern detected but processing failed",
                description=new_crystal.description or f"Pattern analysis (emergency save: {failure_reason})",
                confidence_score="developing",
                evidence_strength="weak",
                consistency_rating="inconsistent",
                createdAt=int(datetime.now().timestamp() * 1000),
                updatedAt=int(datetime.now().timestamp() * 1000),
                observation_count=len(preserved_shard_ids),
                usage_count=0,
                usage_frequency=0.0,
                shardIds=preserved_shard_ids
            )
            
            # If at crystal limit, try to replace the weakest crystal
            max_crystals_per_user = 15  # Should come from config
            if len(existing_crystals) >= max_crystals_per_user:
                weakest_crystal = min(existing_crystals, key=crystal_calculator.crystal_relevance_score, default=None)
                if weakest_crystal:
                    logger.info(f"🔄 [EMERGENCY] Replacing weakest crystal: '{weakest_crystal.name}'")
                    emergency_crystal.crystal_id = weakest_crystal.crystal_id
                    # Update crystal using EntityStorage
                    storage = get_storage_for_entity_type("crystal")
                    await storage.update(
                        entity_id=emergency_crystal.convex_id,
                        updates=emergency_crystal.to_convex_payload()
                    )
                    action = "emergency_replaced"
                else:
                    # Create crystal using EntityProcessor
                    processor = EntityProcessor(entity_type="crystal")
                    result = await processor.process_single(
                        user_id=user_id,
                        candidate=emergency_crystal,
                        check_consolidation=False,
                        evolve_lifecycle=False
                    )
                    action = "emergency_created"
            else:
                # Create crystal using EntityProcessor
                processor = EntityProcessor(entity_type="crystal")
                result = await processor.process_single(
                    user_id=user_id,
                    candidate=emergency_crystal,
                    check_consolidation=False,
                    evolve_lifecycle=False
                )
                action = "emergency_created"
            
            logger.warning(f"⚠️ [FALLBACK] Emergency save completed: {action}")
            return {
                "crystal": emergency_crystal,
                "action": action,
                "evolution_event": False,
                "vector_match_used": False,
                "agent_recommendation_used": False,
                "match_score": 0.0,
                "match_reason": f"emergency_save_{failure_reason}",
                "fallback_level": "emergency"
            }
            
        except Exception as e:
            logger.error(f"💥 [FALLBACK] CRITICAL: Even emergency save failed: {str(e)}")
            # Absolute last resort: return a placeholder result to prevent total failure
            return {
                "crystal": new_crystal,  # Return the original
                "action": "failed_emergency",
                "evolution_event": False,
                "vector_match_used": False,
                "agent_recommendation_used": False,
                "match_score": 0.0,
                "match_reason": f"total_failure_{failure_reason}",
                "fallback_level": "critical_failure",
                "error": str(e)
            }


# Global instance
fallback_handler = CrystalFallbackHandler()
