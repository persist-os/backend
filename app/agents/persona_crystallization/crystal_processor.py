"""
Crystal Processor Module

Handles core crystal processing logic:
- Single crystal processing with vector search
- Crystal creation with proper field management
- Agent recommendation parsing
- Crystal matching coordination

Separated from main management system for cleaner architecture.
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.agents.persona_crystallization.entities.storage import get_storage_for_entity_type
from app.agents.persona_crystallization.entities.processor import EntityProcessor
from app.agents.persona_crystallization.crystal_intelligence.crystal_calculator import crystal_calculator
from app.agents.persona_crystallization.crystal_intelligence.crystal_fallback_handler import fallback_handler
from app.agents.persona_crystallization.crystal_formation.crystal_matching import parse_agent_crystal_recommendation

logger = logging.getLogger(__name__)

class CrystalProcessor:
    """Handles core crystal processing logic."""
    
    def __init__(self, max_crystals_per_user: int = 20, similarity_threshold: float = 0.45):
        self.max_crystals_per_user = max_crystals_per_user
        self.similarity_threshold = similarity_threshold
    
    async def process_single_crystal_with_vector_search(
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
        logger.info(f"🔮 [PROCESSOR] Processing crystal: '{new_crystal.name}' with robust fallbacks")
        
        # FALLBACK CHAIN: Try advanced → simple → basic → emergency
        fallback_level = "advanced"
        
        try:
            # STEP 1: Get ONLY persona crystals (exclude project seeds from limit)
            storage = get_storage_for_entity_type("crystal")
            all_crystals_data = await storage.list(user_id)
            
            # Convert to Crystal objects and filter persona crystals
            all_crystals = []
            for crystal_data in all_crystals_data:
                try:
                    crystal = Crystal(**crystal_data)
                    all_crystals.append(crystal)
                except Exception as e:
                    logger.warning(f"⚠️ [PROCESSOR] Failed to parse crystal data: {e}")
                    continue
            
            # Filter persona crystals (exclude project seeds)
            existing_crystals = [c for c in all_crystals if c.crystal_type != "project_seed"]
            at_crystal_limit = len(existing_crystals) >= self.max_crystals_per_user
            
            if at_crystal_limit:
                logger.info(f"🚨 [PROCESSOR] User at PERSONA crystal limit ({len(existing_crystals)}/{self.max_crystals_per_user}) - PRIORITIZING UPDATES")
                logger.info(f"   (Project seeds excluded from this count)")
            
            # STEP 2: Try agent recommendation (ADVANCED)
            try:
                agent_rec = parse_agent_crystal_recommendation(new_crystal)
                if agent_rec and agent_rec.get("action") in ["UPDATE", "MERGE"]:
                    logger.info(f"🤖 [PROCESSOR] Agent recommendation: {agent_rec}")
                    # Find crystal by ID using storage
                    target_crystal_data = await storage.get(agent_rec.get("crystal_id"))
                    target_crystal = Crystal(**target_crystal_data) if target_crystal_data else None
                    if target_crystal:
                        return await fallback_handler.safe_update_crystal(user_id, target_crystal, new_crystal, source_shards, formation_run_id, "agent_recommendation")
            except Exception as e:
                logger.warning(f"⚠️ [PROCESSOR] Agent recommendation failed, continuing: {str(e)}")
                fallback_level = "simple"
            
            # STEP 3: Try vector search matching (ADVANCED/SIMPLE)
            try:
                matches = await fallback_handler.find_matches_with_fallback(user_id, new_crystal, context_query, at_crystal_limit)
                
                if matches:
                    best_match, match_score, match_reason = matches[0]
                    logger.info(f"🎯 [PROCESSOR] Vector match found: '{best_match.name}' (score: {match_score:.3f})")
                    return await fallback_handler.safe_update_crystal(user_id, best_match, new_crystal, source_shards, formation_run_id, "vector_match", match_score, match_reason)
                    
            except Exception as e:
                logger.warning(f"⚠️ [PROCESSOR] Vector search failed, trying simpler matching: {str(e)}")
                fallback_level = "basic"
            
            # STEP 4: Try dimension-based matching (BASIC)
            if at_crystal_limit:
                try:
                    dimension_match = await fallback_handler.find_crystal_by_dimension_for_update(user_id, new_crystal)
                    if dimension_match:
                        logger.info(f"📂 [PROCESSOR] Dimension match found: '{dimension_match.name}' - fallback update")
                        return await fallback_handler.safe_update_crystal(user_id, dimension_match, new_crystal, source_shards, formation_run_id, "dimension_fallback")
                except Exception as e:
                    logger.warning(f"⚠️ [PROCESSOR] Dimension matching failed: {str(e)}")
                    fallback_level = "emergency"
            
            # STEP 5: Create new crystal (if allowed) or intelligent merge if at limit
            if not at_crystal_limit:
                # Normal creation - below crystal limit
                created_crystal = await self.create_new_crystal_with_management(user_id, new_crystal, source_shards, formation_run_id)
                # Save crystal using EntityProcessor
                processor = EntityProcessor(entity_type="crystal")
                result = await processor.process_single(
                    user_id=user_id,
                    candidate=created_crystal,
                    check_consolidation=False,
                    evolve_lifecycle=False
                )
                
                # NOTE: Embedding generation happens in batch AFTER all crystals are processed
                # This prevents race conditions where embeddings aren't ready for vector search
                logger.info(f"✅ [PROCESSOR] Created new crystal: '{created_crystal.name}' (embedding will be generated in batch)")
                
                return {
                    "crystal": created_crystal,
                    "action": "created",
                    "evolution_event": False,
                    "vector_match_used": False,
                    "agent_recommendation_used": False,
                    "fallback_level": fallback_level
                }
            else:
                # At crystal limit - find best merge candidate using sophisticated matching
                logger.info(f"⚠️ [PROCESSOR] At crystal limit - finding best merge candidate")
                merge_target = await self._find_best_merge_target(user_id, new_crystal, existing_crystals)
                
                if merge_target:
                    logger.info(f"🔀 [PROCESSOR] Merging '{new_crystal.name}' into '{merge_target.name}'")
                    from app.agents.persona_crystallization.crystal_intelligence.crystal_evolution import CrystalEvolutionTracker
                    
                    # Use sophisticated evolution/merge logic with LLM
                    tracker = CrystalEvolutionTracker(user_id)
                    evolved_crystal = await tracker.evolve_crystal(
                        user_id=user_id,
                        existing_crystal=merge_target,
                        new_crystal=new_crystal,
                        source_shards=source_shards,
                        formation_run_id=formation_run_id,
                        evolution_type="merged_at_limit",
                        force_evolution=True  # Force since we're at limit
                    )
                    
                    # Update crystal using EntityStorage
                    await storage.update(
                        entity_id=evolved_crystal.convex_id,
                        updates=evolved_crystal.to_convex_payload()
                    )
                    
                    return {
                        "crystal": evolved_crystal,
                        "action": "merged",
                        "evolution_event": True,
                        "vector_match_used": False,
                        "agent_recommendation_used": False,
                        "fallback_level": "intelligent_merge"
                    }
                else:
                    # No good merge candidate - skip this crystal
                    logger.warning(f"⚠️ [PROCESSOR] No suitable merge target found - skipping crystal '{new_crystal.name}'")
                    return None
                
        except Exception as e:
            logger.error(f"❌ [PROCESSOR] Critical error in crystal processing: {str(e)}", exc_info=True)
            # Don't create emergency crystals - raise error for proper handling upstream
            raise Exception(f"Crystal processing failed for '{new_crystal.name}': {str(e)}")

    async def _find_best_merge_target(
        self,
        user_id: str,
        new_crystal: Crystal,
        existing_crystals: List[Crystal]
    ) -> Optional[Crystal]:
        """
        Find the best existing crystal to merge with when at limit.
        
        Priority:
        1. Same dimension + high relevance
        2. Related dimension + moderate relevance
        3. Lowest relevance score (replace weakest)
        """
        if not existing_crystals:
            return None
        
        # Strategy 1: Find same dimension crystals
        same_dimension = [c for c in existing_crystals if c.dimension == new_crystal.dimension]
        if same_dimension:
            # Sort by relevance, return highest (to strengthen it further)
            same_dimension.sort(key=lambda c: crystal_calculator.crystal_relevance_score(c), reverse=True)
            logger.info(f"🎯 [MERGE TARGET] Found {len(same_dimension)} same-dimension crystals, selecting highest relevance")
            return same_dimension[0]
        
        # Strategy 2: Find related dimensions (e.g., work_style + decision_making)
        related_dimensions = {
            'work_style': ['decision_making', 'goals'],
            'communication_style': ['relationships', 'emotional_processing'],
            'learning_preferences': ['interests', 'goals']
        }
        
        related = related_dimensions.get(new_crystal.dimension, [])
        related_crystals = [c for c in existing_crystals if c.dimension in related]
        if related_crystals:
            related_crystals.sort(key=lambda c: crystal_calculator.crystal_relevance_score(c), reverse=True)
            logger.info(f"🔗 [MERGE TARGET] Found {len(related_crystals)} related-dimension crystals")
            return related_crystals[0]
        
        # Strategy 3: Replace weakest crystal
        weakest = min(existing_crystals, key=lambda c: crystal_calculator.crystal_relevance_score(c))
        logger.info(f"🔄 [MERGE TARGET] No related crystals, replacing weakest: '{weakest.name}'")
        return weakest
    
    async def create_new_crystal_with_management(
        self, 
        user_id: str, 
        new_crystal: Crystal,
        source_shards: List[CrystalShard],
        formation_run_id: str
    ) -> Crystal:
        """
        Create a new crystal with all programmatic fields properly set.
        
        CRITICAL: source_shards may contain ALL formation shards (not cluster-specific).
        The crystal's existing shardIds (set during cluster formation) take precedence.
        Only use source_shards as fallback if shardIds is empty/missing.
        """
        try:
            logger.info(f"🆕 [PROCESSOR] Creating new crystal '{new_crystal.name}'")
            
            # Set programmatic fields
            now = int(datetime.now().timestamp() * 1000)
            
            # Crystal ID will be generated by Convex when saved
            new_crystal.crystal_id = ""
            
            # Shard linkage (CRITICAL)
            # PRESERVE existing shardIds if already set (from cluster formation)
            # Only use source_shards as fallback if shardIds is empty
            if not new_crystal.shardIds or len(new_crystal.shardIds) == 0:
                new_crystal.shardIds = [s.convex_id for s in source_shards if s.convex_id]
                logger.info(f"🔗 [PROCESSOR] Set shardIds from source_shards: {len(new_crystal.shardIds)} shards")
            else:
                logger.info(f"🔗 [PROCESSOR] Preserved existing shardIds: {len(new_crystal.shardIds)} shards (NOT overwriting with source_shards)")
            
            # Evolution tracking - use 'created' for initial creation and include required triggering_shard_id
            triggering_shard_id = next((s.convex_id for s in source_shards if s.convex_id), None)
            if not triggering_shard_id:
                # Use a placeholder if no shard IDs available
                triggering_shard_id = f"missing_shard_id_{formation_run_id}"
                logger.warning(f"No shard IDs available for evolution history - using placeholder: {triggering_shard_id}")
            
            new_crystal.evolution_history = [{
                "timestamp": now,
                "change_type": "created",  # Use 'created' for initial crystal formation
                "description": f"Initial crystal formation from {len(source_shards)} shards",
                "triggering_shard_id": triggering_shard_id  # Required field - use first available shard ID or placeholder
            }]
            
            # Usage and observation tracking
            new_crystal.observation_count = len(source_shards)
            new_crystal.usage_count = 1
            new_crystal.usage_frequency = 0.0  # Will be calculated over time
            new_crystal.last_used = now
            new_crystal.last_evolution = now
            
            # Time span calculation
            new_crystal.time_span_days = crystal_calculator.calculate_time_span_from_shards(source_shards)
            
            # Evidence strength
            new_crystal.evidence_strength = crystal_calculator.calculate_evidence_strength_from_shards(source_shards)
            
            # Timestamps
            new_crystal.createdAt = now
            new_crystal.updatedAt = now
            new_crystal.next_review_due = int((datetime.now() + timedelta(days=30)).timestamp() * 1000)
            
            # Relationship fields (initially empty, will be populated by relationship update)
            new_crystal.related_crystals = []
            new_crystal.conflicting_crystals = []
            new_crystal.contradicting_shards = []
            
            return new_crystal
            
        except Exception as e:
            logger.error(f"Error creating crystal: {str(e)}")
            raise


# Global instance
crystal_processor = CrystalProcessor()
