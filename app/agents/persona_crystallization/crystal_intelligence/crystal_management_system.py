"""
Crystal Management System (Refactored)

Orchestrates crystal lifecycle management using modular components:
- Database operations (crystal_database_operations.py)
- Formation tracking (crystal_formation_tracker.py)
- Calculations and scoring (crystal_calculator.py)
- Fallback handling (crystal_fallback_handler.py)
- Core processing (crystal_processor.py)
- Lifecycle management (crystal_lifecycle_manager.py)

This system ensures crystals evolve intelligently rather than proliferate endlessly.
"""

import logging
import time
from typing import List, Dict, Optional, Tuple

from app.models.crystal_models import Crystal, CrystalShard
from app.agents.persona_crystallization.crystal_formation.crystal_formation_tracker import formation_tracker
from app.agents.persona_crystallization.crystal_intelligence.crystal_calculator import crystal_calculator
from app.agents.persona_crystallization.crystal_processor import crystal_processor
from app.agents.persona_crystallization.crystal_intelligence.crystal_lifecycle_manager import lifecycle_manager
from app.convex_toolkit.api.crystal_convex import get_crystals
from app.convex_toolkit.convex_response_handler import unwrap_convex_list

logger = logging.getLogger(__name__)

class CrystalManagementSystem:
    """Manages crystal lifecycle to prevent endless creation and ensure proper evolution."""
    
    def __init__(self):
        self.max_crystals_per_user = 20  # Soft limit with graduated consolidation
        self.max_crystals_per_dimension = 4  # Reduced for broader crystals
        self.similarity_threshold = 0.45  # FURTHER REDUCED to prevent duplicates
        self.evolution_confidence_threshold = 0.1  # When to trigger evolution
        self.semantic_similarity_threshold = 0.85  # Semantic similarity for deduplication
        
        # Configure modular components
        crystal_processor.max_crystals_per_user = self.max_crystals_per_user
        crystal_processor.similarity_threshold = self.similarity_threshold
        lifecycle_manager.max_crystals_per_user = self.max_crystals_per_user
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        magnitude1 = sum(a * a for a in vec1) ** 0.5
        magnitude2 = sum(b * b for b in vec2) ** 0.5
        
        if magnitude1 == 0 or magnitude2 == 0:
            return 0.0
        
        return dot_product / (magnitude1 * magnitude2)
        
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
        
        CRITICAL: source_shards parameter contains ALL formation shards for legacy/fallback purposes.
        Crystals arriving here ALREADY have correct cluster-specific shardIds set.
        DO NOT use source_shards to override crystal.shardIds - only use as fallback if missing.
        """
        try:
            # Step 0: Deduplicate using unified ConsolidationEngine
            from app.agents.persona_crystallization.entities.crystal_entity import CrystalEntity
            from app.agents.persona_crystallization.entities.consolidation import ConsolidationEngine
            consolidation_engine = ConsolidationEngine()
            
            logger.info(f"🔄 [CRYSTAL MGMT] Starting consolidation for {len(new_crystals)} crystals")
            
            # Convert Crystal models to CrystalEntity for consolidation
            crystal_entities = []
            for crystal in new_crystals:
                # Convert Crystal model to dict format expected by from_dict
                crystal_dict = {
                    'crystal_id': crystal.crystal_id or '',
                    'userId': crystal.user_id,
                    'name': crystal.name,
                    'description': crystal.description or '',
                    'crystal_type': crystal.crystal_type,
                    'dimension': crystal.dimension,
                    'core_insight': crystal.core_insight or '',
                    'behavioral_implications': crystal.behavioral_implications or [],
                    'interaction_guidance': crystal.interaction_guidance or [],
                    'confidence_score': getattr(crystal, 'confidence_score', 0.5),
                    'evidence_strength': getattr(crystal, 'evidence_strength', 'weak'),
                    'shardIds': crystal.shardIds or [],
                    'observation_count': crystal.observation_count or 0,
                    'source_ids': getattr(crystal, 'source_ids', []),
                    'source_count': getattr(crystal, 'source_count', 0),
                }
                crystal_entities.append(CrystalEntity.from_dict(crystal_dict))
            
            # Get existing crystals for consolidation comparison
            existing_crystals_response = await get_crystals(user_id, limit=100)
            existing_crystals = unwrap_convex_list(existing_crystals_response, context="existing_crystals_for_consolidation")
            
            # Convert existing crystals to CrystalEntity objects for consolidation
            existing_entities = []
            for crystal_dict in existing_crystals:
                try:
                    existing_entities.append(CrystalEntity.from_dict(crystal_dict))
                except Exception as e:
                    logger.warning(f"[CONSOLIDATION] Failed to convert existing crystal: {str(e)}")
            
            logger.info(f"[CONSOLIDATION] Found {len(existing_entities)} existing crystals for comparison")
            
            # Run consolidation using new batch method
            consolidation_result = await consolidation_engine.consolidate_batch(
                user_id=user_id,
                candidates=crystal_entities,
                existing=existing_entities
            )
            
            # Convert back to Crystal models from created entities
            new_crystals = []
            for entity in consolidation_result["created"]:
                crystal_dict = entity.to_dict()
                # Map back to Crystal fields
                crystal_dict['crystal_id'] = crystal_dict.pop('crystal_id', '')
                crystal_dict['userId'] = crystal_dict.pop('userId')
                crystal_dict['confidence_score'] = crystal_dict.pop('confidence_score', 'medium')
                new_crystals.append(Crystal(**crystal_dict))
            
            consolidated_count = len(consolidation_result["absorbed"])
            if consolidated_count > 0:
                logger.warning(f"✅ [CONSOLIDATION] Consolidated {consolidated_count} duplicates → {len(new_crystals)} unique crystals")
            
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
            
            actual_run_id = await formation_tracker.ensure_formation_run(user_id, formation_run_id, {
                "crystal_count": len(new_crystals),
                "shard_count": len(source_shards)
            })
            
            run_id_duration = time.time() - run_id_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Formation run ID ensured: {actual_run_id} (took {run_id_duration:.2f}s)")
            
            # Step 2: Create context query from source shards for better matching
            logger.info(f"🔮 [CRYSTAL MGMT] Step 2: Creating context query from {len(source_shards)} source shards")
            context_start_time = time.time()
            
            context_query = crystal_calculator.create_context_query_from_shards(source_shards)
            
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
                    result = await crystal_processor.process_single_crystal_with_vector_search(
                        user_id, new_crystal, source_shards, context_query, actual_run_id
                    )
                    
                    crystal_duration = time.time() - crystal_start_time
                    
                    if result:
                        processed_crystals.append(result["crystal"])
                        action = result['action']
                        stats[f"crystals_{action}"] = stats.get(f"crystals_{action}", 0) + 1
                        
                        # Track fallback usage
                        fallback_level = result.get("fallback_level", "none")
                        if fallback_level != "none":
                            stats[f"fallback_{fallback_level}"] = stats.get(f"fallback_{fallback_level}", 0) + 1
                        
                        if result.get("evolution_event"):
                            stats["evolution_events"] = stats.get("evolution_events", 0) + 1
                        if result.get("vector_match_used"):
                            stats["vector_matches_found"] = stats.get("vector_matches_found", 0) + 1
                        if result.get("agent_recommendation_used"):
                            stats["agent_recommendations_used"] = stats.get("agent_recommendations_used", 0) + 1
                        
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
                    logger.error(f"💥 [CRYSTAL MGMT] CRITICAL ERROR processing '{new_crystal.name}' in {crystal_duration:.2f}s: {str(e)}", exc_info=True)
                    
                    # Don't create emergency crystals - track failure and continue
                    stats["crystals_failed"] = stats.get("crystals_failed", 0) + 1
                    logger.warning(f"⚠️ [CRYSTAL MGMT] Skipping failed crystal '{new_crystal.name}' - no emergency save")
            
            # Step 4: Enforce caps and archive old crystals if needed
            logger.info(f"🔮 [CRYSTAL MGMT] Step 4: Enforcing crystal caps for user {user_id}")
            caps_start_time = time.time()
            
            await lifecycle_manager.enforce_crystal_caps(user_id, actual_run_id)
            
            caps_duration = time.time() - caps_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Crystal caps enforced in {caps_duration:.2f}s")
            
            # Step 5: Generate embeddings for ALL crystals (batch operation)
            logger.info(f"🔮 [CRYSTAL MGMT] Step 5: Generating embeddings for {len(processed_crystals)} crystals")
            embedding_start_time = time.time()
            
            embeddings_generated = 0
            embeddings_failed = 0
            
            for crystal in processed_crystals:
                try:
                    from app.agents.persona_crystallization.crystal_formation.crystal_processor import save_crystal_with_embedding_only
                    success = await save_crystal_with_embedding_only(user_id, crystal)
                    if success:
                        embeddings_generated += 1
                    else:
                        embeddings_failed += 1
                except Exception as embed_error:
                    logger.warning(f"⚠️ [CRYSTAL MGMT] Embedding generation failed for '{crystal.name}': {str(embed_error)}")
                    embeddings_failed += 1
            
            embedding_duration = time.time() - embedding_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Embedding generation completed in {embedding_duration:.2f}s")
            logger.info(f"  • Embeddings generated: {embeddings_generated}/{len(processed_crystals)}")
            logger.info(f"  • Embeddings failed: {embeddings_failed}/{len(processed_crystals)}")
            
            # Step 6: Track formation completion
            logger.info(f"🔮 [CRYSTAL MGMT] Step 6: Tracking formation completion")
            tracking_start_time = time.time()
            
            # Calculate final stats
            processing_duration = time.time() - processing_start_time
            stats["processing_duration"] = processing_duration
            stats["average_time_per_crystal"] = processing_duration / max(1, len(new_crystals))
            stats["embeddings_generated"] = embeddings_generated
            stats["embeddings_failed"] = embeddings_failed
            
            await formation_tracker.track_formation_event(user_id, actual_run_id, "crystal_processing_completed", stats)
            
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
            await formation_tracker.track_formation_event(user_id, run_id_to_use, "crystal_processing_failed", {
                "error": str(e),
                "processing_duration": error_duration,
                "crystals_attempted": len(new_crystals),
                "source_shards": len(source_shards)
            })
            return [], {"error": str(e), "processing_duration": error_duration}


# All individual crystal operations have been moved to modular components:
# - crystal_database_operations.py: Database CRUD operations
# - crystal_formation_tracker.py: Formation run management 
# - crystal_calculator.py: Calculations and scoring
# - crystal_fallback_handler.py: Fallback and emergency operations
# - crystal_processor.py: Core processing logic
# - crystal_lifecycle_manager.py: Lifecycle and archival management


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