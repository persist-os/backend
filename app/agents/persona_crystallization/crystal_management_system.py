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
from .crystal_database_operations import crystal_db_ops
from .crystal_formation_tracker import formation_tracker
from .crystal_calculator import crystal_calculator
from .crystal_processor import crystal_processor
from .crystal_lifecycle_manager import lifecycle_manager

logger = logging.getLogger(__name__)

class CrystalManagementSystem:
    """Manages crystal lifecycle to prevent endless creation and ensure proper evolution."""
    
    def __init__(self):
        self.max_crystals_per_user = 15  # Cap to prevent explosion
        self.max_crystals_per_dimension = 4  # Reduced for broader crystals
        self.similarity_threshold = 0.45  # FURTHER REDUCED to prevent duplicates
        self.evolution_confidence_threshold = 0.1  # When to trigger evolution
        
        # Configure modular components
        crystal_processor.max_crystals_per_user = self.max_crystals_per_user
        crystal_processor.similarity_threshold = self.similarity_threshold
        lifecycle_manager.max_crystals_per_user = self.max_crystals_per_user
        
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
            # Step 0: Deduplicate input crystals based on content, not empty IDs
            unique_crystals = []
            seen_crystal_signatures = set()
            for crystal in new_crystals:
                # Create a content-based signature since crystal_id is empty
                crystal_signature = f"{crystal.name}|{crystal.dimension}|{crystal.core_insight or ''}"
                if crystal_signature not in seen_crystal_signatures:
                    unique_crystals.append(crystal)
                    seen_crystal_signatures.add(crystal_signature)
                else:
                    logger.warning(f"🔄 [CRYSTAL MGMT] Duplicate crystal detected and filtered: '{crystal.name}' (content-based)")
            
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
                    logger.error(f"💥 [CRYSTAL MGMT] CRITICAL ERROR processing '{new_crystal.name}' in {crystal_duration:.2f}s: {str(e)}")
                    
                    # Emergency fallback - try to save the crystal in some form
                    try:
                        from .crystal_fallback_handler import fallback_handler
                        emergency_result = await fallback_handler.emergency_crystal_save(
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
            
            await lifecycle_manager.enforce_crystal_caps(user_id, actual_run_id)
            
            caps_duration = time.time() - caps_start_time
            logger.info(f"🔮 [CRYSTAL MGMT] Crystal caps enforced in {caps_duration:.2f}s")
            
            # Step 5: Track formation completion
            logger.info(f"🔮 [CRYSTAL MGMT] Step 5: Tracking formation completion")
            tracking_start_time = time.time()
            
            # Calculate final stats
            processing_duration = time.time() - processing_start_time
            stats["processing_duration"] = processing_duration
            stats["average_time_per_crystal"] = processing_duration / max(1, len(new_crystals))
            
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