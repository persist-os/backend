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
            # Step 0: Aggressive deduplication using BOTH text similarity AND semantic embeddings
            # This prevents duplicates within the same formation batch
            logger.info(f"🔄 [CRYSTAL MGMT] Starting hybrid deduplication (text + embeddings) for {len(new_crystals)} crystals")
            
            # Phase 1: Text-based deduplication (fast, catches exact/near duplicates)
            unique_crystals = []
            text_merged_count = 0
            
            for crystal in new_crystals:
                name_normalized = crystal.name.lower().strip()
                dimension_normalized = crystal.dimension.lower().strip()
                name_words = set(name_normalized.split())
                
                is_duplicate = False
                for existing in unique_crystals:
                    existing_name = existing.name.lower().strip()
                    existing_dim = existing.dimension.lower().strip()
                    
                    # Exact name + dimension match
                    if name_normalized == existing_name and dimension_normalized == existing_dim:
                        logger.warning(f"🔄 [TEXT DEDUP] EXACT match: '{crystal.name}' = '{existing.name}'")
                        existing_shards = set(existing.shardIds or [])
                        new_shards = set(crystal.shardIds or [])
                        existing.shardIds = list(existing_shards.union(new_shards))
                        existing.observation_count = (existing.observation_count or 0) + (crystal.observation_count or 0)
                        is_duplicate = True
                        text_merged_count += 1
                        break
                    
                    # High name similarity + same dimension
                    existing_words = set(existing_name.split())
                    if existing_dim == dimension_normalized and name_words and existing_words:
                        overlap = len(name_words.intersection(existing_words))
                        total = len(name_words.union(existing_words))
                        similarity = overlap / total if total > 0 else 0
                        
                        if similarity > 0.75:
                            logger.warning(f"🔄 [TEXT DEDUP] SIMILAR match: '{crystal.name}' ~{similarity:.0%} similar to '{existing.name}'")
                            existing_shards = set(existing.shardIds or [])
                            new_shards = set(crystal.shardIds or [])
                            existing.shardIds = list(existing_shards.union(new_shards))
                            existing.observation_count = (existing.observation_count or 0) + (crystal.observation_count or 0)
                            is_duplicate = True
                            text_merged_count += 1
                            break
                
                if not is_duplicate:
                    unique_crystals.append(crystal)
            
            if text_merged_count > 0:
                logger.warning(f"🔄 [TEXT DEDUP] Merged {text_merged_count} text-based duplicates → {len(unique_crystals)} crystals")
            
            # Phase 2: Semantic deduplication using embeddings (catches conceptually similar crystals)
            semantic_merged_count = 0
            
            if len(unique_crystals) > 1:
                try:
                    logger.info(f"🧠 [SEMANTIC DEDUP] Generating embeddings for {len(unique_crystals)} crystals")
                    
                    # Generate embeddings for all crystals
                    from app.agents.shared_services.embedding_service import embedding_service, EmbeddingRequest
                    
                    embedding_requests = []
                    for crystal in unique_crystals:
                        # Create rich content for embedding - include MORE context to catch thematic similarity
                        implications = ' | '.join(crystal.behavioral_implications or []) if crystal.behavioral_implications else ''
                        tags = ' '.join(crystal.tags or []) if crystal.tags else ''
                        crystal_content = f"{crystal.name}. {crystal.core_insight or ''}. {crystal.description or ''}. {implications}. {tags}"
                        embedding_requests.append(EmbeddingRequest(
                            text=crystal_content,
                            content_id=crystal.name,
                            content_type="crystal_dedup",
                            user_id=user_id,
                            title=crystal.name
                        ))
                    
                    # Batch generate embeddings
                    embedding_results = await embedding_service.batch_generate_embeddings(embedding_requests, max_concurrent=3)
                    
                    # PRODUCTION FIX: Build mapping between crystals and their embeddings
                    # This prevents index misalignment when comparing crystals
                    crystal_embeddings = {}
                    for i, crystal in enumerate(unique_crystals):
                        if embedding_results[i].success:
                            crystal_embeddings[crystal.name] = embedding_results[i].embedding
                        else:
                            logger.warning(f"⚠️ [SEMANTIC DEDUP] Embedding failed for '{crystal.name}'")
                    
                    # Calculate semantic similarities
                    dedup_crystals = []
                    for i, crystal in enumerate(unique_crystals):
                        # Skip crystals without embeddings
                        if crystal.name not in crystal_embeddings:
                            logger.warning(f"⚠️ [SEMANTIC DEDUP] No embedding for '{crystal.name}', keeping crystal")
                            dedup_crystals.append(crystal)
                            continue
                        
                        crystal_embedding = crystal_embeddings[crystal.name]
                        is_semantic_duplicate = False
                        
                        # Compare with already deduplicated crystals
                        for existing in dedup_crystals:
                            # Skip if existing crystal doesn't have an embedding
                            if existing.name not in crystal_embeddings:
                                continue
                            
                            existing_embedding = crystal_embeddings[existing.name]
                            
                            # Calculate cosine similarity
                            similarity = self._cosine_similarity(crystal_embedding, existing_embedding)
                            
                            # ENHANCED: Multi-tier thematic deduplication
                            # Tier 1: Same dimension + very high similarity (strict)
                            # Tier 2: Same dimension + high similarity (moderate)  
                            # Tier 3: Cross-dimension + extremely high similarity (relaxed, catches themes spanning dimensions)
                            
                            same_dimension = crystal.dimension == existing.dimension
                            
                            is_duplicate = False
                            duplicate_reason = ""
                            
                            if same_dimension and similarity > 0.82:
                                # Tier 1 & 2: Same dimension with strong thematic overlap
                                is_duplicate = True
                                duplicate_reason = f"same dimension, {similarity:.0%} semantic similarity"
                            elif not same_dimension and similarity > 0.90:
                                # Tier 3: Cross-dimension themes (e.g., "efficiency" appears in work + learning)
                                is_duplicate = True
                                duplicate_reason = f"cross-dimension theme, {similarity:.0%} semantic similarity"
                            
                            if is_duplicate:
                                logger.warning(f"🧠 [SEMANTIC DEDUP] THEMATIC match: '{crystal.name}' ({crystal.dimension}) ↔ '{existing.name}' ({existing.dimension})")
                                logger.warning(f"  └─ Reason: {duplicate_reason}")
                                # Merge into existing - combine shards and evidence
                                existing_shards = set(existing.shardIds or [])
                                new_shards = set(crystal.shardIds or [])
                                existing.shardIds = list(existing_shards.union(new_shards))
                                existing.observation_count = (existing.observation_count or 0) + (crystal.observation_count or 0)
                                
                                # Enrich existing crystal with new insights
                                if crystal.behavioral_implications:
                                    existing_implications = set(existing.behavioral_implications or [])
                                    new_implications = set(crystal.behavioral_implications)
                                    existing.behavioral_implications = list(existing_implications.union(new_implications))
                                
                                is_semantic_duplicate = True
                                semantic_merged_count += 1
                                break
                        
                        if not is_semantic_duplicate:
                            dedup_crystals.append(crystal)
                    
                    unique_crystals = dedup_crystals
                    
                    if semantic_merged_count > 0:
                        logger.warning(f"🧠 [SEMANTIC DEDUP] Merged {semantic_merged_count} semantic duplicates → {len(unique_crystals)} crystals")
                    
                except Exception as semantic_error:
                    logger.error(f"❌ [SEMANTIC DEDUP] Semantic deduplication failed: {str(semantic_error)}")
                    logger.warning(f"🔄 [SEMANTIC DEDUP] Falling back to text-only deduplication")
            
            total_merged = text_merged_count + semantic_merged_count
            if total_merged > 0:
                logger.warning(f"✅ [HYBRID DEDUP] Total merged: {total_merged} duplicates ({text_merged_count} text + {semantic_merged_count} semantic)")
                logger.warning(f"✅ [HYBRID DEDUP] Reduced from {len(new_crystals)} to {len(unique_crystals)} unique crystals")
            
            new_crystals = unique_crystals
            
            # CRITICAL: Phase 3 - Ruthless merging with EXISTING database crystals based on shard overlap
            # This prevents the EXACT SAME SHARDS from forming multiple separate crystals
            # NOTE: Only check against PERSONA crystals, not project seeds
            logger.info(f"🔄 [SHARD DEDUP] Checking for shard overlap with existing persona crystals")
            
            try:
                # Get ONLY persona crystals (exclude project seeds from deduplication)
                from app.agents.persona_crystallization.crystal_intelligence.crystal_database_operations import crystal_db_ops
                existing_crystals_raw = await crystal_db_ops.get_existing_persona_crystals(user_id)
                
                # Convert Crystal objects to dicts for processing
                if existing_crystals_raw:
                    existing_crystals = [
                        {
                            '_id': c.convex_id,
                            'convex_id': c.convex_id,
                            'name': c.name,
                            'shardIds': c.shardIds or []
                        }
                        for c in existing_crystals_raw
                    ]
                    logger.info(f"🔄 [SHARD DEDUP] Found {len(existing_crystals)} existing persona crystals to check against")
                    
                    crystals_to_keep = []
                    crystals_to_merge = []
                    shard_merge_count = 0
                    
                    for new_crystal in new_crystals:
                        new_shard_ids = set(new_crystal.shardIds or [])
                        if not new_shard_ids:
                            crystals_to_keep.append(new_crystal)
                            continue
                        
                        merged_into_existing = False
                        
                        for existing_crystal in existing_crystals:
                            existing_shard_ids = set(existing_crystal.get('shardIds', []))
                            if not existing_shard_ids:
                                continue
                            
                            # Calculate shard overlap
                            overlap = new_shard_ids.intersection(existing_shard_ids)
                            total = new_shard_ids.union(existing_shard_ids)
                            overlap_percent = len(overlap) / len(new_shard_ids) if new_shard_ids else 0
                            
                            # If >80% of new crystal's shards are already in an existing crystal = MERGE
                            if overlap_percent > 0.80:
                                logger.warning(f"🔄 [SHARD DEDUP] MERGE: '{new_crystal.name}' has {overlap_percent:.0%} shard overlap with existing '{existing_crystal.get('name', 'unknown')}'")
                                logger.warning(f"  • New shards: {len(new_shard_ids)}, Existing shards: {len(existing_shard_ids)}, Overlap: {len(overlap)}")
                                
                                # Mark for merging (this will trigger evolution, not create new crystal)
                                crystals_to_merge.append({
                                    'new': new_crystal,
                                    'existing_id': existing_crystal.get('_id') or existing_crystal.get('convex_id'),
                                    'overlap_percent': overlap_percent
                                })
                                merged_into_existing = True
                                shard_merge_count += 1
                                break
                        
                        if not merged_into_existing:
                            crystals_to_keep.append(new_crystal)
                    
                    if shard_merge_count > 0:
                        logger.warning(f"✅ [SHARD DEDUP] Found {shard_merge_count} crystals with >80% shard overlap with existing crystals")
                        logger.warning(f"  • Keeping as new: {len(crystals_to_keep)}")
                        logger.warning(f"  • Merging into existing: {len(crystals_to_merge)}")
                        
                        # For now, we'll keep only truly new crystals and let the evolution system handle merges
                        # In the future, we could implement direct crystal merging here
                        new_crystals = crystals_to_keep
                else:
                    existing_crystals = []
                    logger.info(f"🔄 [SHARD DEDUP] No existing persona crystals found, skipping overlap check")
                    
            except Exception as shard_dedup_error:
                logger.error(f"❌ [SHARD DEDUP] Shard overlap check failed: {str(shard_dedup_error)}")
                logger.warning(f"🔄 [SHARD DEDUP] Continuing with crystals as-is")
            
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