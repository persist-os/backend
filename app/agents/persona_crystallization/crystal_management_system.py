"""
Crystal Management System (Refactored)

Orchestrates crystal lifecycle management using modular components:
- Vector-based crystal matching (crystal_matching.py)
- Evolution tracking and merging (crystal_evolution.py)
- Formation system integration for proper tracking
- Crystal cap enforcement and archiving

This system ensures crystals evolve intelligently rather than proliferate endlessly.
"""

import logging
import time
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta

from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.crystal_convex import get_crystals, mutate_crystal_data
from app.convex_toolkit.api.formation_convex import mutate_formation_data, start_formation
from app.utility.id_validation import (
    is_valid_convex_id, validate_convex_id, handle_legacy_id, 
    formation_run_id_validator, ValidationPatterns
)
from .crystal_matching import find_crystal_matches, parse_agent_crystal_recommendation
from .crystal_evolution import evolve_existing_crystal

logger = logging.getLogger(__name__)

class CrystalManagementSystem:
    """Manages crystal lifecycle to prevent endless creation and ensure proper evolution."""
    
    def __init__(self):
        self.max_crystals_per_user = 15  # Cap to prevent explosion
        self.max_crystals_per_dimension = 4  # Reduced for broader crystals
        self.similarity_threshold = 0.60  # Reduced for more consolidation
        self.evolution_confidence_threshold = 0.1  # When to trigger evolution
        
    async def process_crystal_formation_with_management(
        self, 
        user_id: str, 
        new_crystals: List[Crystal],
        source_shards: List[CrystalShard],
        formation_run_id: Optional[str]
    ) -> Tuple[List[Crystal], Dict[str, any]]:
        """
        Process crystal formation with proper management using vector search and modular components:
        1. Use vector search to find matching crystals
        2. Evolve existing crystals vs create new ones
        3. Track everything in formation system
        4. Enforce caps and maintain quality
        """
        try:
            # Step 0: Deduplicate input crystals to prevent saving the same crystal twice
            unique_crystals = []
            seen_crystal_ids = set()
            for crystal in new_crystals:
                if crystal.crystal_id not in seen_crystal_ids:
                    unique_crystals.append(crystal)
                    seen_crystal_ids.add(crystal.crystal_id)
                else:
                    logger.warning(f"🔄 [CRYSTAL MGMT] Duplicate crystal detected and filtered: {crystal.crystal_id}")
            
            if len(unique_crystals) < len(new_crystals):
                logger.warning(f"🔄 [CRYSTAL MGMT] Filtered {len(new_crystals) - len(unique_crystals)} duplicate crystals from input")
                new_crystals = unique_crystals
            
            logger.info(f"🔮 [CRYSTAL MGMT] MANAGEMENT STARTING: Processing {len(new_crystals)} crystals for user {user_id} (formation: {formation_run_id})")
            logger.info(f"🔮 [CRYSTAL MGMT] Management trigger details:")
            logger.info(f"  • User ID: {user_id}")
            logger.info(f"  • New crystals to process: {len(new_crystals)}")
            logger.info(f"  • Source shards: {len(source_shards)}")
            logger.info(f"  • Formation run ID: {formation_run_id}")
            
            # Log crystal names for debugging
            crystal_names = [c.name for c in new_crystals if c.name]
            logger.info(f"  • Crystal names: {crystal_names}")
            
            # Step 1: Create or get formation run ID
            logger.info(f"🔮 [CRYSTAL MGMT] Step 1: Ensuring formation run ID")
            run_id_start_time = time.time()
            
            actual_run_id = await self._ensure_formation_run(user_id, formation_run_id, {
                "crystal_count": len(new_crystals),
                "shard_count": len(source_shards)
            })
            
            run_id_duration = time.time() - run_id_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Formation run ID ensured: {actual_run_id} (took {run_id_duration:.2f}s)")
            
            # Step 2: Create context query from source shards for better matching
            logger.info(f"🔮 [CRYSTAL MGMT] Step 2: Creating context query from {len(source_shards)} source shards")
            context_start_time = time.time()
            
            context_query = self._create_context_query_from_shards(source_shards)
            
            context_duration = time.time() - context_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Context query created in {context_duration:.2f}s ({len(context_query)} chars)")
            
            # Step 3: Process each new crystal with vector-based matching
            logger.info(f"🔮 [CRYSTAL MGMT] Step 3: Starting vector-based crystal processing")
            processing_start_time = time.time()
            
            processed_crystals = []
            stats = {
                "crystals_updated": 0,
                "crystals_created": 0,
                "crystals_merged": 0,
                "crystals_archived": 0,
                "evolution_events": 0,
                "vector_matches_found": 0,
                "agent_recommendations_used": 0,
                "formation_run_id": actual_run_id,  # Include the actual formation run ID
                "processing_start_time": processing_start_time
            }
            
            logger.info(f"🔮 [CRYSTAL MGMT] Management configuration:")
            logger.info(f"  • Max crystals per user: {self.max_crystals_per_user}")
            logger.info(f"  • Max crystals per dimension: {self.max_crystals_per_dimension}")
            logger.info(f"  • Similarity threshold: {self.similarity_threshold}")
            logger.info(f"  • Evolution confidence threshold: {self.evolution_confidence_threshold}")
            
            for i, new_crystal in enumerate(new_crystals, 1):
                crystal_start_time = time.time()
                logger.info(f"🔮 [CRYSTAL MGMT] CRYSTAL PROCESSING ({i}/{len(new_crystals)}): '{new_crystal.name}'")
                logger.info(f"  • Crystal type: {new_crystal.crystal_type}")
                logger.info(f"  • Dimension: {new_crystal.dimension}")
                logger.info(f"  • Confidence: {new_crystal.confidence_score}")
                logger.info(f"  • Evidence strength: {new_crystal.evidence_strength}")
                
                try:
                    result = await self._process_single_crystal_with_vector_search(
                        user_id, new_crystal, source_shards, context_query, actual_run_id
                    )
                    
                    crystal_duration = time.time() - crystal_start_time
                    
                    if result:
                        processed_crystals.append(result["crystal"])
                        action = result['action']
                        stats[f"crystals_{action}"] += 1
                        
                        # Track fallback usage
                        fallback_level = result.get("fallback_level", "none")
                        if fallback_level != "none":
                            stats[f"fallback_{fallback_level}"] = stats.get(f"fallback_{fallback_level}", 0) + 1
                        
                        if result.get("evolution_event"):
                            stats["evolution_events"] += 1
                        if result.get("vector_match_used"):
                            stats["vector_matches_found"] += 1
                        if result.get("agent_recommendation_used"):
                            stats["agent_recommendations_used"] += 1
                        
                        logger.info(f"✅ [CRYSTAL MGMT] CRYSTAL SUCCESS: {action.upper()} '{result['crystal'].name}' in {crystal_duration:.2f}s")
                        if result.get("match_score"):
                            logger.info(f"  • Match score: {result['match_score']:.3f}")
                        if result.get("match_reason"):
                            logger.info(f"  • Match reason: {result['match_reason']}")
                        if fallback_level != "none":
                            logger.info(f"  • Fallback level: {fallback_level}")
                    else:
                        logger.error(f"❌ [CRYSTAL MGMT] CRYSTAL FAILED: Failed to process '{new_crystal.name}' in {crystal_duration:.2f}s")
                        stats["crystals_failed"] = stats.get("crystals_failed", 0) + 1
                        
                except Exception as e:
                    crystal_duration = time.time() - crystal_start_time
                    logger.error(f"💥 [CRYSTAL MGMT] CRITICAL ERROR processing '{new_crystal.name}' in {crystal_duration:.2f}s: {str(e)}")
                    
                    # Emergency fallback - try to save the crystal in some form
                    try:
                        emergency_result = await self._emergency_crystal_save(
                            user_id, new_crystal, source_shards, actual_run_id, [], f"critical_processing_error: {str(e)}"
                        )
                        if emergency_result:
                            processed_crystals.append(emergency_result["crystal"])
                            stats["crystals_emergency"] = stats.get("crystals_emergency", 0) + 1
                            logger.warning(f"🚨 [CRYSTAL MGMT] Emergency save successful for '{new_crystal.name}'")
                        else:
                            stats["crystals_lost"] = stats.get("crystals_lost", 0) + 1
                            logger.error(f"💀 [CRYSTAL MGMT] TOTAL LOSS: Could not save '{new_crystal.name}'")
                    except Exception as emergency_error:
                        stats["crystals_lost"] = stats.get("crystals_lost", 0) + 1
                        logger.error(f"💀 [CRYSTAL MGMT] EMERGENCY SAVE FAILED for '{new_crystal.name}': {str(emergency_error)}")
            
            # Step 4: Enforce caps and archive old crystals if needed
            logger.info(f"🔮 [CRYSTAL MGMT] Step 4: Enforcing crystal caps for user {user_id}")
            caps_start_time = time.time()
            
            await self._enforce_crystal_caps(user_id, actual_run_id)
            
            caps_duration = time.time() - caps_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Crystal caps enforced in {caps_duration:.2f}s")
            
            # Step 5: Track formation completion
            logger.info(f"🔮 [CRYSTAL MGMT] Step 5: Tracking formation completion")
            tracking_start_time = time.time()
            
            # Calculate final stats
            processing_duration = time.time() - processing_start_time
            stats["processing_duration"] = processing_duration
            stats["average_time_per_crystal"] = processing_duration / max(1, len(new_crystals))
            
            await self._track_formation_event(user_id, actual_run_id, "crystal_processing_completed", stats)
            
            tracking_duration = time.time() - tracking_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Formation tracking completed in {tracking_duration:.2f}s")
            
            # Final management summary
            total_duration = time.time() - processing_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] MANAGEMENT COMPLETE:")
            logger.info(f"  • Total crystals processed: {len(new_crystals)}")
            logger.info(f"  • Crystals created: {stats['crystals_created']}")
            logger.info(f"  • Crystals updated: {stats['crystals_updated']}")
            logger.info(f"  • Crystals merged: {stats['crystals_merged']}")
            logger.info(f"  • Evolution events: {stats['evolution_events']}")
            logger.info(f"  • Vector matches found: {stats['vector_matches_found']}")
            logger.info(f"  • Agent recommendations used: {stats['agent_recommendations_used']}")
            logger.info(f"  • Total processing time: {total_duration:.2f}s")
            logger.info(f"  • Average time per crystal: {total_duration/max(1, len(new_crystals)):.2f}s")
            
            return processed_crystals, stats
            
        except Exception as e:
            error_duration = time.time() - locals().get('processing_start_time', time.time())
            logger.error(f"❌ [CRYSTAL MGMT] MANAGEMENT FAILED: Error processing crystals: {str(e)}")
            logger.error(f"🔮 [CRYSTAL MGMT] Failure context:")
            logger.error(f"  • User ID: {user_id}")
            logger.error(f"  • New crystals: {len(new_crystals)}")
            logger.error(f"  • Source shards: {len(source_shards)}")
            logger.error(f"  • Formation run ID: {formation_run_id}")
            logger.error(f"  • Processing duration before failure: {error_duration:.2f}s")
            
            # Use the original formation_run_id if actual_run_id creation failed
            run_id_to_use = locals().get('actual_run_id', formation_run_id)
            await self._track_formation_event(user_id, run_id_to_use, "crystal_processing_failed", {
                "error": str(e),
                "processing_duration": error_duration,
                "crystals_attempted": len(new_crystals),
                "source_shards": len(source_shards)
            })
            return [], {"error": str(e), "processing_duration": error_duration}

    async def _get_existing_crystals(self, user_id: str) -> List[Crystal]:
        """Get all existing crystals for user."""
        try:
            response = await get_crystals(user_id, limit=1000)
            if response.get("success"):
                crystal_data = response.get("data", [])
                crystals = []
                for data in crystal_data:
                    if isinstance(data, dict):
                        crystal = Crystal(**data)
                        # Store the Convex document ID for archiving operations
                        if "_id" in data:
                            crystal._convex_document_id = data["_id"]
                        crystals.append(crystal)
                return crystals
            return []
        except Exception as e:
            logger.error(f"Error fetching existing crystals: {str(e)}")
            return []

    async def _process_single_crystal_with_vector_search(
        self, 
        user_id: str, 
        new_crystal: Crystal, 
        source_shards: List[CrystalShard],
        context_query: str,
        formation_run_id: str
    ) -> Optional[Dict]:
        """
        Process a single crystal using vector search for intelligent matching.
        PRIORITIZES UPDATES over creation when user is at crystal limit.
        COMPREHENSIVE FALLBACKS: Never fails completely, always saves the crystal somehow.
        """
        logger.info(f"🔮 [CRYSTAL MGMT] Processing crystal: '{new_crystal.name}' with robust fallbacks")
        
        # FALLBACK CHAIN: Try advanced → simple → basic → emergency
        fallback_level = "advanced"
        
        try:
            # STEP 1: Get existing crystals with fallback
            existing_crystals = await self._get_existing_crystals_with_fallback(user_id)
            at_crystal_limit = len(existing_crystals) >= self.max_crystals_per_user
            
            if at_crystal_limit:
                logger.info(f"🚨 [CRYSTAL MGMT] User at crystal limit ({len(existing_crystals)}/{self.max_crystals_per_user}) - PRIORITIZING UPDATES")
            
            # STEP 2: Try agent recommendation (ADVANCED)
            try:
                agent_rec = parse_agent_crystal_recommendation(new_crystal)
                if agent_rec and agent_rec.get("action") in ["UPDATE", "MERGE"]:
                    logger.info(f"🤖 [CRYSTAL MGMT] Agent recommendation: {agent_rec}")
                    target_crystal = await self._find_crystal_by_id(user_id, agent_rec.get("crystal_id"))
                    if target_crystal:
                        return await self._safe_update_crystal(user_id, target_crystal, new_crystal, source_shards, formation_run_id, "agent_recommendation")
            except Exception as e:
                logger.warning(f"⚠️ [CRYSTAL MGMT] Agent recommendation failed, continuing: {str(e)}")
                fallback_level = "simple"
            
            # STEP 3: Try vector search matching (ADVANCED/SIMPLE)
            try:
                matches = await self._find_matches_with_fallback(user_id, new_crystal, context_query, at_crystal_limit)
                
                if matches:
                    best_match, match_score, match_reason = matches[0]
                    logger.info(f"🎯 [CRYSTAL MGMT] Vector match found: '{best_match.name}' (score: {match_score:.3f})")
                    return await self._safe_update_crystal(user_id, best_match, new_crystal, source_shards, formation_run_id, "vector_match", match_score, match_reason)
                    
            except Exception as e:
                logger.warning(f"⚠️ [CRYSTAL MGMT] Vector search failed, trying simpler matching: {str(e)}")
                fallback_level = "basic"
            
            # STEP 4: Try dimension-based matching (BASIC)
            if at_crystal_limit:
                try:
                    dimension_match = await self._find_crystal_by_dimension_for_update(user_id, new_crystal)
                    if dimension_match:
                        logger.info(f"📂 [CRYSTAL MGMT] Dimension match found: '{dimension_match.name}' - fallback update")
                        return await self._safe_update_crystal(user_id, dimension_match, new_crystal, source_shards, formation_run_id, "dimension_fallback")
                except Exception as e:
                    logger.warning(f"⚠️ [CRYSTAL MGMT] Dimension matching failed: {str(e)}")
                    fallback_level = "emergency"
            
            # STEP 5: Create new crystal (if allowed) or emergency update
            if not at_crystal_limit:
                try:
                    created_crystal = await self._create_new_crystal_with_management(user_id, new_crystal, source_shards, formation_run_id)
                    await self._save_crystal_to_database(user_id, created_crystal)
                    logger.info(f"✅ [CRYSTAL MGMT] Created new crystal: '{created_crystal.name}'")
                    return {
                        "crystal": created_crystal,
                        "action": "created",
                        "evolution_event": False,
                        "vector_match_used": False,
                        "agent_recommendation_used": False,
                        "fallback_level": fallback_level
                    }
                except Exception as e:
                    logger.error(f"❌ [CRYSTAL MGMT] New crystal creation failed: {str(e)}")
                    fallback_level = "emergency"
            
            # EMERGENCY FALLBACK: Always save the crystal somehow
            return await self._emergency_crystal_save(user_id, new_crystal, source_shards, formation_run_id, existing_crystals, fallback_level)
                
        except Exception as e:
            logger.error(f"❌ [CRYSTAL MGMT] Critical error in crystal processing: {str(e)}")
            # ULTIMATE FALLBACK: Emergency save
            return await self._emergency_crystal_save(user_id, new_crystal, source_shards, formation_run_id, [], "critical_error")

    async def _find_crystal_by_dimension_for_update(self, user_id: str, new_crystal: Crystal) -> Optional[Crystal]:
        """
        Find an existing crystal in the same dimension that can be updated.
        Used as fallback when at crystal limit and no vector matches found.
        """
        try:
            existing_crystals = await self._get_existing_crystals(user_id)
            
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
                dimension_matches.sort(key=self._crystal_relevance_score, reverse=False)  # Lower score = better candidate for update
                best_candidate = dimension_matches[0]
                
                logger.info(f"📂 [CRYSTAL MGMT] Found dimension match for update: '{best_candidate.name}' "
                          f"(dimension: {best_candidate.dimension}, relevance: {self._crystal_relevance_score(best_candidate):.3f})")
                return best_candidate
            
            return None
            
        except Exception as e:
            logger.error(f"Error finding crystal by dimension: {str(e)}")
            return None

    def _create_context_query_from_shards(self, shards: List[CrystalShard]) -> str:
        """Create a context query from source shards for better vector matching."""
        try:
            # Combine shard quotes and sources for context
            context_parts = []
            
            for shard in shards[:5]:  # Use top 5 shards for context
                if hasattr(shard, 'exact_quote') and shard.exact_quote:
                    context_parts.append(shard.exact_quote[:200])  # First 200 chars
                elif hasattr(shard, 'quote') and shard.quote:
                    context_parts.append(shard.quote[:200])  # Fallback for legacy
                if hasattr(shard, 'source') and shard.source:
                    context_parts.append(f"from {shard.source}")
            
            return " ".join(context_parts)
        except Exception as e:
            logger.error(f"Error creating context query: {str(e)}")
            return ""

    # ============ FALLBACK METHODS FOR ROBUST ERROR HANDLING ============

    async def _get_existing_crystals_with_fallback(self, user_id: str) -> List[Crystal]:
        """Get existing crystals with fallback to empty list if any error occurs."""
        try:
            return await self._get_existing_crystals(user_id)
        except Exception as e:
            logger.warning(f"⚠️ [CRYSTAL MGMT] Failed to get existing crystals, using empty list fallback: {str(e)}")
            return []

    async def _find_matches_with_fallback(self, user_id: str, new_crystal: Crystal, context_query: str, at_crystal_limit: bool):
        """Find crystal matches with aggressive threshold adjustment and fallbacks."""
        try:
            # Adjust thresholds if at limit
            if at_crystal_limit:
                original_threshold = self.similarity_threshold
                self.similarity_threshold = max(0.45, self.similarity_threshold - 0.15)
                logger.info(f"🔍 [CRYSTAL MGMT] Lowering similarity threshold to {self.similarity_threshold:.2f} for aggressive matching")
            
            # Import here to avoid circular imports
            from app.agents.persona_crystallization.crystal_matching import find_crystal_matches
            matches = await find_crystal_matches(user_id, new_crystal, context_query)
            
            # Restore threshold
            if at_crystal_limit:
                self.similarity_threshold = original_threshold
                
            return matches
        except Exception as e:
            logger.warning(f"⚠️ [CRYSTAL MGMT] Vector matching failed, trying simple text matching: {str(e)}")
            return await self._simple_text_matching_fallback(user_id, new_crystal)

    async def _simple_text_matching_fallback(self, user_id: str, new_crystal: Crystal) -> List:
        """Simple text-based matching as fallback when vector search fails."""
        try:
            existing_crystals = await self._get_existing_crystals_with_fallback(user_id)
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
            logger.info(f"🔤 [CRYSTAL MGMT] Simple text matching found {len(matches)} potential matches")
            return matches[:3]  # Return top 3 matches
            
        except Exception as e:
            logger.warning(f"⚠️ [CRYSTAL MGMT] Simple text matching also failed: {str(e)}")
            return []

    async def _safe_update_crystal(self, user_id: str, target_crystal: Crystal, new_crystal: Crystal, 
                                 source_shards: List[CrystalShard], formation_run_id: str, match_type: str, 
                                 match_score: float = 0.8, match_reason: str = "safe_update") -> Dict:
        """Safely update a crystal with comprehensive error handling."""
        try:
            # Import here to avoid circular imports
            from app.agents.persona_crystallization.crystal_evolution import evolve_existing_crystal
            
            evolved_crystal = await evolve_existing_crystal(
                user_id, target_crystal, new_crystal, source_shards, formation_run_id, "strengthened"
            )
            await self._update_crystal_in_database(user_id, evolved_crystal)
            
            logger.info(f"✅ [CRYSTAL MGMT] Successfully updated crystal via {match_type}: '{evolved_crystal.name}'")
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
            logger.error(f"❌ [CRYSTAL MGMT] Safe update failed for {match_type}: {str(e)}")
            # Fallback to simple merge
            return await self._simple_crystal_merge(user_id, target_crystal, new_crystal, source_shards, formation_run_id, match_type)

    async def _simple_crystal_merge(self, user_id: str, target_crystal: Crystal, new_crystal: Crystal,
                                   source_shards: List[CrystalShard], formation_run_id: str, match_type: str) -> Dict:
        """Simple crystal merge when advanced evolution fails."""
        try:
            logger.info(f"🔄 [CRYSTAL MGMT] Attempting simple merge for {match_type}")
            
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
            
            await self._update_crystal_in_database(user_id, merged_crystal)
            
            logger.info(f"✅ [CRYSTAL MGMT] Simple merge successful for {match_type}")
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
            logger.error(f"❌ [CRYSTAL MGMT] Simple merge also failed: {str(e)}")
            # Last resort: just save the new crystal
            return await self._emergency_crystal_save(user_id, new_crystal, source_shards, formation_run_id, [], "merge_failed")

    async def _emergency_crystal_save(self, user_id: str, new_crystal: Crystal, source_shards: List[CrystalShard],
                                    formation_run_id: str, existing_crystals: List[Crystal], failure_reason: str) -> Dict:
        """Emergency crystal save - always succeeds, tracks the data somehow."""
        logger.warning(f"🚨 [CRYSTAL MGMT] EMERGENCY SAVE triggered due to: {failure_reason}")
        
        try:
            # Try to create minimal crystal with just essential data
            emergency_crystal = Crystal(
                user_id=user_id,
                crystal_id=f"emergency_{user_id}_{int(datetime.now().timestamp() * 1000)}",
                name=new_crystal.name or "Emergency Crystal Pattern",
                dimension=new_crystal.dimension or "general",
                core_insight=new_crystal.core_insight or "Pattern detected but processing failed",
                description=f"Emergency save due to: {failure_reason}. Original data preserved.",
                confidence_score="developing",
                evidence_strength="weak",
                consistency_rating="inconsistent",
                createdAt=int(datetime.now().timestamp() * 1000),
                updatedAt=int(datetime.now().timestamp() * 1000),
                observation_count=len(source_shards),
                usage_count=0,
                usage_frequency=0.0,
                shardIds=[s.convex_id for s in source_shards if s.convex_id] or []
            )
            
            # If at crystal limit, try to replace the weakest crystal
            if len(existing_crystals) >= self.max_crystals_per_user:
                weakest_crystal = min(existing_crystals, key=self._crystal_relevance_score, default=None)
                if weakest_crystal:
                    logger.info(f"🔄 [EMERGENCY] Replacing weakest crystal: '{weakest_crystal.name}'")
                    emergency_crystal.crystal_id = weakest_crystal.crystal_id
                    await self._update_crystal_in_database(user_id, emergency_crystal)
                    action = "emergency_replaced"
                else:
                    await self._save_crystal_to_database(user_id, emergency_crystal)
                    action = "emergency_created"
            else:
                await self._save_crystal_to_database(user_id, emergency_crystal)
                action = "emergency_created"
            
            logger.warning(f"⚠️ [CRYSTAL MGMT] Emergency save completed: {action}")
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
            logger.error(f"💥 [CRYSTAL MGMT] CRITICAL: Even emergency save failed: {str(e)}")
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

    async def _ensure_formation_run(self, user_id: str, formation_run_id: Optional[str], initial_data: Dict) -> str:
        """
        Ensure we have a valid Convex formation run ID.
        Creates a new formation run if none provided or if the provided ID is not a valid Convex ID.
        """
        try:
            # If we have a valid Convex ID, use it as-is
            if formation_run_id and is_valid_convex_id(formation_run_id):
                logger.info(f"🔮 [CRYSTAL MGMT] Using existing formation run: {formation_run_id}")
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
                logger.info(f"🔮 [CRYSTAL MGMT] Created new formation run: {new_run_id}")
                return new_run_id
            else:
                error_msg = response.error or 'Unknown error'
                logger.error(f"Failed to create formation run: {error_msg}")
                raise Exception(f"Failed to create formation run: {error_msg}")
                
        except Exception as e:
            logger.error(f"Error ensuring formation run: {str(e)}")
            raise Exception(f"Cannot proceed without valid formation run: {str(e)}")

    async def _find_crystal_by_id(self, user_id: str, crystal_id: str) -> Optional[Crystal]:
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

    async def _track_formation_event(self, user_id: str, formation_run_id: str, event_type: str, data: Dict):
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

    async def _update_crystal_in_database(self, user_id: str, crystal: Crystal):
        """Update crystal in Convex database."""
        try:
            crystal_data = crystal.to_convex_payload()
            crystal_data["userId"] = user_id
            
            # Remove archival fields from regular updates - archival should only happen through _archive_crystal
            crystal_data.pop('archived', None)
            crystal_data.pop('archived_at', None)
            
            response = await mutate_crystal_data(
                table="crystals",
                operation="update",
                crystalId=crystal.crystal_id,
                data={
                    "userId": user_id,
                    "crystal_id": crystal.crystal_id,
                    **crystal_data
                }
            )
            
            if not response.get("success"):
                raise Exception(f"Database update failed: {response.get('error')}")
                
        except Exception as e:
            logger.error(f"Error updating crystal in database: {str(e)}")
            raise

    async def _create_new_crystal_with_management(
        self, 
        user_id: str, 
        new_crystal: Crystal,
        source_shards: List[CrystalShard],
        formation_run_id: str
    ) -> Crystal:
        """
        Create a new crystal with all programmatic fields properly set.
        """
        try:
            logger.info(f"🆕 [CRYSTAL MGMT] Creating new crystal '{new_crystal.name}'")
            
            # Set programmatic fields
            now = int(datetime.now().timestamp() * 1000)
            
            # Generate unique crystal ID
            new_crystal.crystal_id = f"crystal_{user_id}_{now}"
            
            # Shard linkage (CRITICAL)
            new_crystal.shardIds = [s.convex_id for s in source_shards if s.convex_id]
            
            # Evolution tracking - use 'created' for initial creation and include required triggering_shard_id
            triggering_shard_id = next((s.convex_id for s in source_shards if s.convex_id), None)
            if triggering_shard_id:
                new_crystal.evolution_history = [{
                    "timestamp": now,
                    "change_type": "created",  # Use 'created' for initial crystal formation
                    "description": f"Initial crystal formation from {len(source_shards)} shards",
                    "triggering_shard_id": triggering_shard_id  # Required field - use first available shard ID
                }]
            else:
                # If no shard IDs available, don't add evolution history for now
                new_crystal.evolution_history = []
            
            # Usage and observation tracking
            new_crystal.observation_count = len(source_shards)
            new_crystal.usage_count = 1
            new_crystal.usage_frequency = 0.0  # Will be calculated over time
            new_crystal.last_used = now
            new_crystal.last_evolution = now
            
            # Time span calculation
            new_crystal.time_span_days = self._calculate_time_span_from_shards(source_shards)
            
            # Evidence strength
            new_crystal.evidence_strength = self._calculate_evidence_strength_from_shards(source_shards)
            
            # Timestamps
            new_crystal.createdAt = now
            new_crystal.updatedAt = now
            new_crystal.next_review_due = int((datetime.now() + timedelta(days=30)).timestamp() * 1000)
            
            # Relationship fields (initially empty, will be populated by relationship update)
            new_crystal.related_crystals = []
            new_crystal.conflicting_crystals = []
            new_crystal.contradicting_shards = []
            
            # Save to database
            await self._save_crystal_to_database(user_id, new_crystal)
            
            return new_crystal
            
        except Exception as e:
            logger.error(f"Error creating crystal: {str(e)}")
            raise

    def _merge_insights(self, existing: str, new: str) -> str:
        """Intelligently merge core insights."""
        if not existing:
            return new
        if not new:
            return existing
        
        # Simple merge - in production could use LLM for intelligent merging
        if len(new) > len(existing):
            return f"{new} (evolved from: {existing[:100]}...)"
        else:
            return f"{existing} (reinforced by: {new[:100]}...)"

    def _merge_analysis(self, existing: str, new: str) -> str:
        """Intelligently merge detailed analysis."""
        if not existing:
            return new
        if not new:
            return existing
        
        return f"{existing}\n\n--- Updated Analysis ---\n{new}"

    def _calculate_evidence_strength(self, existing_crystal: Crystal, new_shards: List[CrystalShard]) -> str:
        """Calculate evidence strength based on shard count and quality."""
        total_shards = existing_crystal.observation_count + len(new_shards)
        
        if total_shards >= 20:
            return "overwhelming"
        elif total_shards >= 10:
            return "strong"
        elif total_shards >= 5:
            return "moderate"
        else:
            return "weak"

    def _calculate_evidence_strength_from_shards(self, shards: List[CrystalShard]) -> str:
        """Calculate evidence strength for new crystal."""
        shard_count = len(shards)
        
        if shard_count >= 15:
            return "overwhelming"
        elif shard_count >= 8:
            return "strong"
        elif shard_count >= 4:
            return "moderate"
        else:
            return "weak"

    def _calculate_confidence_score(self, existing: Crystal, new: Crystal) -> str:
        """Calculate updated confidence score."""
        # Simple logic - could be more sophisticated
        existing_scores = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        new_scores = {"developing": 1, "moderate": 2, "high": 3, "very_high": 4}
        
        existing_val = existing_scores.get(existing.confidence_score, 1)
        new_val = new_scores.get(new.confidence_score, 1)
        
        # Average and boost slightly for reinforcement
        avg_val = min(4, (existing_val + new_val) / 2 + 0.5)
        
        score_map = {1: "developing", 2: "moderate", 3: "high", 4: "very_high"}
        return score_map[int(avg_val)]

    def _calculate_time_span(self, existing_crystal: Crystal, new_shards: List[CrystalShard]) -> int:
        """Calculate time span covered by crystal evidence."""
        try:
            # Get timestamps from shards
            timestamps = []
            
            # Add existing time span (approximate)
            if existing_crystal.createdAt:
                timestamps.append(existing_crystal.createdAt)
            
            # Add new shard timestamps
            for shard in new_shards:
                if hasattr(shard, 'createdAt') and shard.createdAt:
                    timestamps.append(shard.createdAt)
                elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
                    timestamps.append(shard.extraction_timestamp)
            
            if len(timestamps) < 2:
                return existing_crystal.time_span_days or 1
            
            min_time = min(timestamps)
            max_time = max(timestamps)
            
            # Convert to days
            return max(1, int((max_time - min_time) / (1000 * 60 * 60 * 24)))
            
        except Exception as e:
            logger.error(f"Error calculating time span: {str(e)}")
            return existing_crystal.time_span_days or 1

    def _calculate_time_span_from_shards(self, shards: List[CrystalShard]) -> int:
        """Calculate time span for new crystal from shards."""
        try:
            timestamps = []
            
            for shard in shards:
                if hasattr(shard, 'createdAt') and shard.createdAt:
                    timestamps.append(shard.createdAt)
                elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
                    timestamps.append(shard.extraction_timestamp)
            
            if len(timestamps) < 2:
                return 1
            
            min_time = min(timestamps)
            max_time = max(timestamps)
            
            return max(1, int((max_time - min_time) / (1000 * 60 * 60 * 24)))
            
        except Exception as e:
            logger.error(f"Error calculating time span from shards: {str(e)}")
            return 1

    async def _enforce_crystal_caps(self, user_id: str, formation_run_id: str):
        """Enforce crystal caps by prioritizing updates over archival - only archive truly stale crystals."""
        try:
            # Get current crystals
            existing_crystals = await self._get_existing_crystals(user_id)
            
            if len(existing_crystals) <= self.max_crystals_per_user:
                return
            
            logger.info(f"🧹 [CRYSTAL MGMT] Enforcing caps: {len(existing_crystals)} > {self.max_crystals_per_user}")
            logger.info(f"🔄 [CRYSTAL MGMT] PRIORITY: Update existing crystals instead of archiving")
            
            # Sort by relevance (usage, confidence, recency)
            sorted_crystals = sorted(existing_crystals, key=self._crystal_relevance_score, reverse=True)
            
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
                    logger.info(f"📦 [CRYSTAL MGMT] Archival candidate: '{crystal.name}' "
                              f"(unused for {days_since_use:.1f} days, usage: {usage_freq:.3f})")
                else:
                    logger.info(f"🔄 [CRYSTAL MGMT] KEEPING for updates: '{crystal.name}' "
                              f"(last used {days_since_use:.1f} days ago, usage: {usage_freq:.3f})")
            
            # Archive only the truly stale crystals
            archived_count = 0
            for crystal, days_unused, usage_freq in candidates_for_archival:
                await self._archive_crystal(user_id, crystal, formation_run_id)
                archived_count += 1
            
            remaining_excess = len(existing_crystals) - self.max_crystals_per_user - archived_count
            
            if remaining_excess > 0:
                logger.warning(f"⚠️ [CRYSTAL MGMT] Still {remaining_excess} crystals over limit after archiving stale ones")
                logger.info(f"🔄 [CRYSTAL MGMT] Remaining crystals will be targeted for UPDATES in future formations")
                logger.info(f"💡 [CRYSTAL MGMT] System will prioritize evolving existing crystals over creating new ones")
            else:
                logger.info(f"✅ [CRYSTAL MGMT] Within limits after archiving {archived_count} truly stale crystals")
                
        except Exception as e:
            logger.error(f"Error enforcing crystal caps: {str(e)}")

    def _crystal_relevance_score(self, crystal: Crystal) -> float:
        """Calculate relevance score for crystal prioritization."""
        try:
            # Factors: usage frequency, confidence, recency, evidence strength
            usage_score = crystal.usage_frequency or 0.0
            
            confidence_scores = {"developing": 0.25, "moderate": 0.5, "high": 0.75, "very_high": 1.0}
            confidence_score = confidence_scores.get(crystal.confidence_score, 0.25)
            
            evidence_scores = {"weak": 0.25, "moderate": 0.5, "strong": 0.75, "overwhelming": 1.0}
            evidence_score = evidence_scores.get(crystal.evidence_strength, 0.25)
            
            # Recency (more recent = higher score)
            now = datetime.now().timestamp() * 1000
            days_old = (now - (crystal.last_used or crystal.createdAt or now)) / (1000 * 60 * 60 * 24)
            recency_score = max(0.1, 1.0 - (days_old / 365))  # Decay over a year
            
            return (usage_score * 0.3 + confidence_score * 0.3 + evidence_score * 0.2 + recency_score * 0.2)
            
        except Exception as e:
            logger.error(f"Error calculating relevance score: {str(e)}")
            return 0.0

    async def _update_crystal_relationships(self, user_id: str, crystals: List[Crystal]):
        """Update relationships between crystals (related, conflicting)."""
        try:
            logger.info(f"🔗 [CRYSTAL MGMT] Updating relationships for {len(crystals)} crystals")
            
            # This would analyze crystals for relationships
            # For now, placeholder implementation
            
        except Exception as e:
            logger.error(f"Error updating crystal relationships: {str(e)}")

    async def _update_crystal_by_id_in_database(self, user_id: str, crystal_id: str, update_data: Dict):
        """Update crystal in Convex database using crystal ID."""
        try:
            response = await mutate_crystal_data(
                table="crystals",
                operation="update",
                crystalId=crystal_id,
                data={
                    "userId": user_id,
                    "crystal_id": crystal_id,
                    **update_data
                }
            )
            
            if not response.get("success"):
                raise Exception(f"Database update failed: {response.get('error')}")
                
        except Exception as e:
            logger.error(f"Error updating crystal in database: {str(e)}")
            raise

    async def _save_crystal_to_database(self, user_id: str, crystal: Crystal):
        """Save new crystal to Convex database with duplicate check."""
        try:
            # First check if a crystal with this crystal_id already exists
            existing_crystals = await self._get_existing_crystals(user_id)
            for existing in existing_crystals:
                if existing.crystal_id == crystal.crystal_id:
                    logger.warning(f"🔄 [CRYSTAL MGMT] Crystal with ID {crystal.crystal_id} already exists, skipping save")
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
                
        except Exception as e:
            logger.error(f"Error saving crystal to database: {str(e)}")
            raise

    async def _archive_crystal(self, user_id: str, crystal: Crystal, formation_run_id: str):
        """Archive a crystal (soft delete or move to archive table)."""
        try:
            # Use the Convex document ID if available, otherwise fall back to crystal_id
            crystal_id_to_use = getattr(crystal, '_convex_document_id', crystal.crystal_id)
            
            # Mark as archived and track in formation
            await self._update_crystal_by_id_in_database(
                user_id, 
                crystal_id_to_use, 
                {"archived": True, "archived_at": int(datetime.now().timestamp() * 1000)}
            )
            
            # Track archival in formation system
            await self._track_formation_event(user_id, formation_run_id, "crystal_archived", {
                "crystal_id": crystal.crystal_id,
                "crystal_name": crystal.name,
                "reason": "cap_enforcement"
            })
            
        except Exception as e:
            logger.error(f"Error archiving crystal: {str(e)}")


# Global instance
crystal_management_system = CrystalManagementSystem()


# Convenience functions
async def process_crystals_with_management(
    user_id: str, 
    new_crystals: List[Crystal],
    source_shards: List[CrystalShard],
    formation_run_id: Optional[str]
) -> Tuple[List[Crystal], Dict[str, any]]:
    """Process crystals with proper management using vector search and modular components."""
    return await crystal_management_system.process_crystal_formation_with_management(
        user_id, new_crystals, source_shards, formation_run_id
    )
