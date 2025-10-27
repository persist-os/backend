"""
Crystal Formation Orchestrator

This module provides the complete end-to-end crystal formation pipeline,
bridging shard clustering with LLM-powered crystal synthesis and embedding generation.

Main Functions:
- complete_crystal_formation_pipeline: End-to-end orchestration
- form_crystals_from_clusters: Cluster → LLM → Crystal transformation
- prepare_cluster_for_llm: Context preparation for crystal agent
- save_crystal_with_embedding: Crystal storage with embedding generation

Architecture: 
- Temporary embeddings for clustering (discarded)
- Permanent embeddings only for final crystals
- Graceful failure handling throughout
"""

import time
import logging
from typing import List, Dict, Optional, Tuple, Any

from .shard_clustering import cluster_shards_for_crystal_formation
from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
# StardustCreate import removed - stardust detection moved to background jobs
from app.convex_toolkit.api.crystal_convex import get_crystals
from app.convex_toolkit.convex_response_handler import unwrap_convex_list
from app.agents.persona_crystallization.crystal_intelligence.crystal_management_system import process_crystals_with_management
from app.convex_toolkit.api.shard_convex import get_shards
        
# ShardLifecycleManager replaced with pure functions in shard_utils
# FlexibleId type alias - just a string or None
FlexibleId = Optional[str]

logger = logging.getLogger(__name__)


def _ensure_user_id_in_crystal_data(crystal_data: Dict, user_id: str) -> Dict:
    """Insert user_id into crystal data for Pydantic validation."""
    crystal_data['user_id'] = user_id
    return crystal_data


async def complete_crystal_formation_pipeline(
    user_id: str, 
    user_shards: List[CrystalShard],
    embeddings_dict: Optional[Dict[str, List[float]]] = None,
    formation_run_id: Optional[FlexibleId] = None
) -> Tuple[List[Crystal], Dict[str, Any]]:
    """
    STREAMLINED crystal formation pipeline with 6 layers instead of 8+.
    
    SIMPLIFIED ARCHITECTURE:
    1. Embedding Extraction (if needed)
    2. Shard Clustering
    3. Attachment Detection & Processing (combined)
    4. Crystal Creation (for remaining clusters)
    5. Management System Processing
    6. Finalization
    
    Args:
        user_id: User identifier
        user_shards: List of user's crystal shards (will be filtered for unprocessed only)
        formation_run_id: Optional unique identifier for this formation run
        
    Returns:
        Tuple of (created_crystals, formation_stats)
    """
    from .formation_helpers import (
        create_formation_stats,
        create_insufficient_shards_response, finalize_formation_stats, log_formation_summary
    )
    
    # PHASE 1: Use the shards passed in (already validated by orchestrator)
    # NO validation here - orchestrator already validated and fetched embeddings
    unprocessed_shards = user_shards
    
    # Extract embeddings from contentEmbeddings table if none provided
    if not embeddings_dict:
        logger.info(f"🔍 [CRYSTAL FORMATION] Fetching embeddings from contentEmbeddings for {len(user_shards)} shards")
        embeddings_dict = await _extract_embeddings_from_contentembeddings(user_id, user_shards)
        
        if not embeddings_dict:
            error_message = "No embeddings found in contentEmbeddings table - crystal formation cannot proceed"
            logger.error(f"❌ [CRYSTAL FORMATION] {error_message}")
            return create_insufficient_shards_response(
                len(user_shards), len(unprocessed_shards), formation_run_id, error_message
            )
        
        logger.info(f"✅ [CRYSTAL FORMATION] Fetched {len(embeddings_dict)} embeddings from contentEmbeddings")
    
    formation_stats = create_formation_stats(len(user_shards), len(unprocessed_shards), formation_run_id)
    working_shards = unprocessed_shards
    
    logger.info(f"🔮 [CRYSTAL FORMATION] Starting pipeline: {len(unprocessed_shards)} unprocessed shards (already reserved)")
    
    try:
        # Step 1: Cluster shards using pre-fetched embeddings (no redundant fetching!)
        try:
            shard_clusters = await cluster_shards_for_crystal_formation(working_shards, embeddings_dict, user_id)
            formation_stats["clusters_formed"] = len(shard_clusters)
        except Exception as clustering_error:
            logger.warning(f"🔄 [CRYSTAL FORMATION] Clustering failed: {str(clustering_error)} - using fallback single cluster")
            return [], formation_stats
        if not shard_clusters:
            logger.warning(f"🔮 [CRYSTAL FORMATION] No clusters formed from {len(working_shards)} shards")
            formation_stats["end_time"] = time.time()
            return [], formation_stats
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Formed {len(shard_clusters)} clusters")
        
        # Step 3: STREAMLINED ATTACHMENT PROCESSING - Combined detection and attachment
        logger.info(f"🔮 [CRYSTAL FORMATION] Processing attachment opportunities for {len(shard_clusters)} clusters")
        
        from .attachment_detector import attachment_detector
        from .crystal_attacher import crystal_attacher
        
        # Find attachment opportunities and attach in one step
        attachment_mappings, remaining_clusters = await attachment_detector.find_attachment_opportunities(
            user_id, shard_clusters, embeddings_dict
        )
        
        # Attach clusters to existing crystals
        attached_crystals = []
        attachment_stats = {}
        
        if attachment_mappings:
            logger.info(f"🔗 [CRYSTAL FORMATION] Attaching {len(attachment_mappings)} clusters to existing crystals")
            attached_crystals, attachment_stats = await crystal_attacher.attach_clusters_to_crystals(
                user_id, attachment_mappings, shard_clusters
            )
            logger.info(f"🔗 [CRYSTAL FORMATION] Attached {len(attached_crystals)} crystals successfully")
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Attachment processing complete: {len(attached_crystals)} attached, {len(remaining_clusters)} need new crystals")
        # Step 4: Create new crystals for remaining clusters
        raw_crystals = []
        cluster_stats = {}
        
        if remaining_clusters:
            logger.info(f"🔮 [CRYSTAL FORMATION] Creating new crystals for {len(remaining_clusters)} remaining clusters")
            try:
                from .crystal_processor import form_crystals_from_clusters
                raw_crystals, cluster_stats = await form_crystals_from_clusters(user_id, remaining_clusters)
                logger.info(f"🔮 [CRYSTAL FORMATION] Created {len(raw_crystals)} new crystals")
            except ImportError as import_error:
                logger.error(f"🔮 [CRYSTAL FORMATION] IMPORT ERROR: {import_error}")
                raise
        
        # Step 5: Process crystals with management system
        crystals = attached_crystals.copy()
        management_stats = {}
        
        if raw_crystals:
            new_crystals, management_stats = await process_crystals_with_management(user_id, raw_crystals, working_shards, formation_run_id, embeddings_dict)
            crystals.extend(new_crystals)
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Processed {len(crystals)} final crystals")
        
        # Step 6: Finalize and return results
        formation_stats = finalize_formation_stats(formation_stats, crystals, cluster_stats, management_stats)
        
        # Add attachment stats to formation stats
        if attachment_stats:
            formation_stats["attachment_stats"] = attachment_stats
            formation_stats["crystals_attached"] = len(attached_crystals)
            formation_stats["crystals_created"] = len(crystals) - len(attached_crystals)
        log_formation_summary(formation_stats, crystals)
        
        logger.info(f"🔮 [CRYSTAL FORMATION] STREAMLINED PIPELINE SUCCESS: {len(crystals)} crystals processed in {formation_stats['duration_seconds']:.2f}s (run_id: {formation_run_id})")
        logger.info(f"🔮 [CRYSTAL FORMATION] Pipeline efficiency: {formation_stats['duration_seconds']/max(1, len(crystals)):.2f}s per crystal")
        
        # MAB-based intelligence triggering is now handled by the background job system
        # See: executors.py -> crystal_formation_hook() -> intelligence_bandit_controller.decide_intelligence_trigger()
        # This happens automatically after formation jobs complete via Redis workers
        
        return crystals, formation_stats
        
    except Exception as e:
        error_msg = f"Crystal formation pipeline failed: {str(e)}"
        logger.error(f"🔮 [CRYSTAL FORMATION] PIPELINE FAILURE: {error_msg} (run_id: {formation_run_id})")
        logger.error(f"🔮 [CRYSTAL FORMATION] Failure context:")
        logger.error(f"  • User ID: {user_id}")
        logger.error(f"  • Formation Run ID: {formation_run_id}")
        logger.error(f"  • Input shards: {len(user_shards)}")
        logger.error(f"  • Clusters formed: {formation_stats.get('clusters_formed', 0)}")
        logger.error(f"  • Raw crystals generated: {formation_stats.get('raw_crystals_generated', 0)}")
        logger.error(f"  • Pipeline stage: {formation_stats.get('current_stage', 'unknown')}")
        
        formation_stats["errors"].append(error_msg)
        formation_stats["end_time"] = time.time()
        formation_stats["duration_seconds"] = formation_stats["end_time"] - formation_stats["start_time"]
        formation_stats["pipeline_failed"] = True
        
        return [], formation_stats


# Large functions moved to crystal_processor.py and formation_helpers.py for modularity


def prepare_cluster_for_llm(
    cluster_shards: List[CrystalShard], 
    cluster_name: str
) -> str:
    """
    Convert shard cluster into LLM-digestible context for crystal synthesis.
    
    Creates a structured prompt that gives the LLM all necessary context
    to synthesize a meaningful crystal from the clustered shards.
    
    Args:
        cluster_shards: List of shards in the cluster
        cluster_name: Name/identifier of the cluster
        
    Returns:
        Formatted context string for LLM processing
    """
    # Extract cluster metadata
    primary_dimension = cluster_shards[0].dimension if cluster_shards else "unknown"
    confidence_levels = [s.confidence_level for s in cluster_shards if s.confidence_level]
    emotional_weights = [s.emotional_weight for s in cluster_shards if s.emotional_weight]
    
    # Build individual shard summaries
    shard_summaries = []
    for i, shard in enumerate(cluster_shards, 1):
        shard_summary = f"""
        Shard {i}:
        • Quote: {shard.exact_quote or 'N/A'}
        • Reveals: {shard.what_it_reveals or 'N/A'}
        • Context: {shard.situation_context or 'N/A'}
        • Significance: {shard.why_significant or 'N/A'}
        • Confidence: {shard.confidence_level or 'N/A'}
        • Emotional Weight: {shard.emotional_weight or 'N/A'}
        • Temporal Context: {shard.temporal_context or 'N/A'}
        """
        shard_summaries.append(shard_summary.strip())
    
    # Create comprehensive LLM context
    llm_context = f"""
    TASK: Synthesize the following personality insights into a cohesive crystal pattern.

    CLUSTER METADATA:
    • Cluster ID: {cluster_name}
    • Primary Dimension: {primary_dimension}
    • Shard Count: {len(cluster_shards)}
    • Confidence Distribution: {', '.join(confidence_levels) if confidence_levels else 'N/A'}
    • Emotional Weight Distribution: {', '.join(emotional_weights) if emotional_weights else 'N/A'}

    INDIVIDUAL INSIGHTS:
    {chr(10).join(shard_summaries)}

    SYNTHESIS REQUIREMENTS:
    1. Create a unified crystal that captures the common pattern across these shards
    2. Identify the core insight that connects all these observations
    3. Provide specific behavioral implications and interaction guidance
    4. Note any contradictions or nuances within the pattern
    5. Assign appropriate confidence based on evidence strength
    6. Generate actionable tags for retrieval and application

    Please synthesize these insights into a comprehensive personality crystal.
    """
    
    return llm_context.strip()


async def get_existing_crystals_for_context(user_id: str, context_query: str = "", limit: int = 20) -> List[Crystal]:
    """
    Get existing crystals to provide context to crystal agents using vector search.
    
    This allows agents to consider the most relevant existing crystals when deciding whether to 
    create new ones or suggest updates to existing ones.
    
    Args:
        user_id: The user ID to get crystals for
        context_query: Optional query to find most relevant crystals (e.g., shard content summary)
        limit: Maximum number of crystals to return
    """
    try:
        from app.convex_toolkit.api.formation_convex import get_relevant_crystals_for_context
        
        # Use vector search to get most relevant crystals
        if context_query:
            response = await get_relevant_crystals_for_context(user_id, context_query, limit)
        else:
            # Fallback to recent crystals if no context query
            response = await get_crystals(user_id, limit=limit)
        
        # Use centralized response handler instead of manual unwrapping
        crystal_data = unwrap_convex_list(response, context="existing_crystals")
        
        crystals = []
        for data in crystal_data:
            if isinstance(data, dict):
                try:
                    # Ensure the Convex ID is properly mapped before creating the Crystal
                    if "_id" in data and "convex_id" not in data:
                        data["convex_id"] = data["_id"]
                    # Ensure user_id is present for Pydantic validation
                    data = _ensure_user_id_in_crystal_data(data, user_id)
                    crystals.append(Crystal(**data))
                except Exception as e:
                    logger.warning(f"Failed to parse crystal data: {str(e)}")
                    continue
        
        return crystals
            
    except Exception as e:
        logger.error(f"Error fetching existing crystals for context: {str(e)}")
        return []


def prepare_cluster_for_llm_with_context(
    cluster_shards: List[CrystalShard], 
    cluster_name: str,
    existing_crystals: List[Crystal]
) -> str:
    """
    Convert shard cluster into LLM-digestible context with existing crystal awareness.
    
    This enhanced version includes existing crystals so the agent can decide whether
    to create new crystals or suggest updates to existing ones.
    """
    # Get the base cluster context
    base_context = prepare_cluster_for_llm(cluster_shards, cluster_name)
    
    # Add existing crystals context if any exist
    if not existing_crystals:
        return base_context + "\n\nNOTE: No existing crystals found. Create new crystals as appropriate."
    
    # Filter existing crystals by relevance to current cluster
    primary_dimension = cluster_shards[0].dimension if cluster_shards else "unknown"
    relevant_crystals = [
        c for c in existing_crystals 
        if c.dimension == primary_dimension or primary_dimension in (c.secondary_dimensions or [])
    ]
    
    if not relevant_crystals:
        return base_context + f"\n\nNOTE: No existing crystals found for dimension '{primary_dimension}'. Create new crystals as appropriate."
    
    # Build existing crystals context
    existing_context = "\n\nEXISTING CRYSTALS TO CONSIDER:"
    existing_context += f"\nFound {len(relevant_crystals)} existing crystals in related dimensions. Consider whether the new insights should:"
    existing_context += "\n1. UPDATE an existing crystal (if very similar pattern)"
    existing_context += "\n2. CREATE a new crystal (if genuinely different pattern)"
    existing_context += "\n3. MERGE with existing crystal (if complementary insights)"
    
    existing_context += "\n\nRELEVANT EXISTING CRYSTALS:"
    for i, crystal in enumerate(relevant_crystals[:5], 1):  # Limit to top 5 for context
        existing_context += f"""
        
        Existing Crystal {i}:
        • Name: {crystal.name}
        • Type: {crystal.crystal_type}
        • Dimension: {crystal.dimension}
        • Core Insight: {crystal.core_insight}
        • Confidence: {crystal.confidence_score}
        • Evidence: {crystal.evidence_strength}
        • Observations: {crystal.observation_count}
        • Crystal ID: {crystal.crystal_id}
        """
    
    existing_context += f"""
    
    DECISION GUIDANCE:
    - If your new insights are very similar to an existing crystal (>75% overlap), suggest UPDATE
    - If your new insights are complementary to an existing crystal, suggest MERGE  
    - If your new insights represent a genuinely different pattern, CREATE new crystal
    - Always explain your reasoning for the decision
    
    IMPORTANT: You are still creating new Crystal objects, but include a note in the 'contradiction_analysis' field about whether this should update an existing crystal (include the crystal_id) or is genuinely new.
    """
    
    return base_context + existing_context

def calculate_time_span_days(shards: List[CrystalShard]) -> int:
    """Calculate the time span in days covered by the shards."""
    timestamps = []
    for shard in shards:
        if hasattr(shard, 'created_at') and shard.created_at:
            timestamps.append(shard.created_at)
        elif hasattr(shard, 'createdAt') and shard.createdAt:
            timestamps.append(shard.createdAt)
    
    if len(timestamps) < 2:
        return 0
    
    min_time = min(timestamps)
    max_time = max(timestamps)
    return int((max_time - min_time) / 86400)  # Convert seconds to days

# Convenience function for external API integration
async def process_user_shards_to_crystals(
    user_id: str, 
    max_shards: Optional[int] = None
) -> Tuple[List[Crystal], Dict[str, Any]]:
    """
    Convenience function to process all user shards into crystals.
    
    Fetches user shards from database and runs complete crystal formation pipeline.
    Useful for batch processing and API endpoints.
    
    Args:
        user_id: User identifier
        max_shards: Optional limit on number of shards to process
        
    Returns:
        Tuple of (created_crystals, formation_stats)
    """
    try:
        logger.info(f"📡 [PROCESS SHARDS TO CRYSTALS] ===== SHARD RETRIEVAL =====")
        logger.info(f"📡 [PROCESS SHARDS TO CRYSTALS] Fetching shards for user {user_id} (limit: {max_shards or 1000})")
        
        shards_response = await get_shards(user_id, limit=max_shards or 1000)
        
        # Use response handler to properly unwrap the response
        user_shards = unwrap_convex_list(shards_response, context="shards")
        
        if not user_shards:
            logger.error(f"❌ [PROCESS SHARDS TO CRYSTALS] Failed to fetch shards for user {user_id}")
            return [], {"error": "Failed to fetch user shards"}
        shard_count = len(user_shards)
        
        logger.info(f"📊 [PROCESS SHARDS TO CRYSTALS] ===== SHARD RETRIEVAL SUCCESS =====")
        logger.info(f"📊 [PROCESS SHARDS TO CRYSTALS] Total shards retrieved: {shard_count}")
        
        if shard_count == 0:
            logger.warning(f"⚠️ [PROCESS SHARDS TO CRYSTALS] No shards found for user {user_id}")
            return [], {"warning": "No shards found for user"}
        
        # Convert to CrystalShard objects if needed (CRITICAL: Preserve Convex IDs)
        if user_shards and isinstance(user_shards[0], dict):
            converted_shards = []
            for shard_data in user_shards:
                # CRITICAL: Ensure Convex ID is preserved during conversion
                if '_id' in shard_data and 'convex_id' not in shard_data:
                    shard_data['convex_id'] = shard_data['_id']
                
                converted_shard = CrystalShard(**shard_data)
                
                # Double-check: Ensure Convex ID is set
                if not getattr(converted_shard, 'convex_id', None) and '_id' in shard_data:
                    converted_shard.convex_id = shard_data['_id']
                
                converted_shards.append(converted_shard)
                
            user_shards = converted_shards
            
            # Validation: Ensure all shards have Convex IDs
            missing_ids = [i for i, shard in enumerate(user_shards) if not getattr(shard, 'convex_id', None)]
            if missing_ids:
                logger.error(f"❌ CRITICAL: {len(missing_ids)} shards missing Convex IDs at indices: {missing_ids}")
                raise ValueError(f"Shards missing Convex IDs. This will cause crystal formation to fail.")
        
        # Run complete crystal formation pipeline
        return await complete_crystal_formation_pipeline(user_id, user_shards)
        
    except Exception as e:
        error_msg = f"Failed to process user shards to crystals: {str(e)}"
        logger.error(error_msg)
        return [], {"error": error_msg}


async def _extract_embeddings_from_contentembeddings(user_id: str, shards: List[CrystalShard]) -> Dict[str, List[float]]:
    """
    Extract embeddings from contentEmbeddings table.
    
    SINGLE SOURCE OF TRUTH: All embeddings now stored in contentEmbeddings table.
    
    Args:
        user_id: User identifier
        shards: List of CrystalShard objects
        
    Returns:
        Dict mapping shard_id -> embedding vector
    """
    embeddings_dict = {}
    extracted_count = 0
    
    logger.info(f"🔍 [EMBEDDING EXTRACTION] Fetching embeddings from contentEmbeddings for {len(shards)} shards")
    
    # Extract shard IDs
    shard_ids = []
    for shard in shards:
        shard_id = getattr(shard, 'convex_id', None)
        if shard_id:
            shard_ids.append(shard_id)
        else:
            logger.warning(f"⚠️ [EMBEDDING EXTRACTION] Shard missing convex_id, skipping")
    
    if not shard_ids:
        logger.warning(f"⚠️ [EMBEDDING EXTRACTION] No valid shard IDs found")
        return embeddings_dict
    
    # Query contentEmbeddings table for shard embeddings
    try:
        from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
        
        response = await get_embeddings_by_content_ids(
            user_id=user_id,
            content_type="shard",
            content_ids=shard_ids
        )
        
        if response.success and response.data:
            # Build mapping from response data
            for item in response.data:
                content_id = item.get("contentId")
                embedding = item.get("embedding")
                if content_id and embedding:
                    embeddings_dict[content_id] = embedding
                    extracted_count += 1
                    logger.debug(f"✅ [EMBEDDING EXTRACTION] Fetched embedding for shard {content_id}")
            
            logger.info(f"✅ [EMBEDDING EXTRACTION] Fetched {extracted_count}/{len(shard_ids)} embeddings from contentEmbeddings")
        else:
            logger.error(f"❌ [EMBEDDING EXTRACTION] Failed to fetch embeddings: {response.error}")
            
    except Exception as e:
        logger.error(f"❌ [EMBEDDING EXTRACTION] Error fetching embeddings from contentEmbeddings: {str(e)}")
    
    return embeddings_dict
