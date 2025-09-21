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
import uuid
import asyncio
from typing import List, Dict, Optional, Tuple
from datetime import datetime

from .shard_clustering import cluster_shards_for_crystal_formation
from .crystal_agent import create_crystal_agent
from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.crystal_convex import save_crystal_response, get_crystals
from app.convex_toolkit.api.vector_search_convex import generate_embedding
from app.convex_toolkit.convex_response_handler import unwrap_convex_list, check_response_success, get_response_error
from app.convex_toolkit.api.formation_convex import (
    check_formation_eligibility,
    start_formation,
    complete_formation,
    fail_formation
)
from ..crystal_management_system import process_crystals_with_management
from ..shard_management_system import update_shard_usage_tracking
from ..shard_lifecycle_manager import ShardLifecycleManager
from app.utility.async_resource_manager import TimeoutManager, AsyncBatchProcessor
from app.utility.id_validation import (
    safe_id_extract, filter_valid_ids, shard_id_validator, 
    ValidationPatterns, FlexibleId
)

logger = logging.getLogger(__name__)


async def complete_crystal_formation_pipeline(
    user_id: str, 
    user_shards: List[CrystalShard],
    formation_run_id: Optional[FlexibleId] = None
) -> Tuple[List[Crystal], Dict[str, any]]:
    """
    Complete end-to-end crystal formation pipeline with strict shard lifecycle management.
    
    REDESIGNED ARCHITECTURE:
    1. Use only unprocessed shards (never reuse consumed shards)
    2. Sequential processing to prevent race conditions
    3. Programmatic evolution tracking
    4. Deterministic shard consumption
    
    Args:
        user_id: User identifier
        user_shards: List of user's crystal shards (will be filtered for unprocessed only)
        formation_run_id: Optional unique identifier for this formation run
        
    Returns:
        Tuple of (created_crystals, formation_stats)
    """
    from .formation_helpers import (
        create_formation_stats, validate_shard_requirements, 
        create_insufficient_shards_response, handle_formation_error,
        finalize_formation_stats, log_formation_summary, mark_all_shards_consumed
    )
    
    # PHASE 1: Get only unprocessed shards (critical for preventing reuse)
    lifecycle_manager = ShardLifecycleManager()
    unprocessed_shards = await lifecycle_manager.get_unprocessed_shards(user_id, limit=1000)
    
    # Validate shard requirements
    is_valid, error_message = validate_shard_requirements(unprocessed_shards)
    if not is_valid:
        logger.warning(f"⚠️ [CRYSTAL FORMATION] {error_message}")
        return create_insufficient_shards_response(
            len(user_shards), len(unprocessed_shards), formation_run_id, error_message
        )
    
    formation_stats = create_formation_stats(len(user_shards), len(unprocessed_shards), formation_run_id)
    working_shards = unprocessed_shards
    
    logger.info(f"🔮 [CRYSTAL FORMATION] Starting pipeline: {len(unprocessed_shards)} unprocessed shards")
    
    try:
        # Step 1: Cluster shards using sophisticated ML + embedding pipeline
        shard_clusters = await cluster_shards_for_crystal_formation(working_shards)
        formation_stats["clusters_formed"] = len(shard_clusters)
        
        if not shard_clusters:
            logger.warning(f"🔮 [CRYSTAL FORMATION] No clusters formed from {len(working_shards)} shards")
            formation_stats["end_time"] = time.time()
            return [], formation_stats
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Formed {len(shard_clusters)} clusters")
        
        # Step 2: Transform clusters into crystals using LLM
        logger.info(f"🔮 [CRYSTAL FORMATION] Attempting to import form_crystals_from_clusters")
        try:
            from .crystal_processor import form_crystals_from_clusters
            logger.info(f"🔮 [CRYSTAL FORMATION] Successfully imported form_crystals_from_clusters")
        except ImportError as import_error:
            logger.error(f"🔮 [CRYSTAL FORMATION] IMPORT ERROR: {import_error}")
            logger.error(f"🔮 [CRYSTAL FORMATION] Full import traceback:", exc_info=True)
            raise
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Calling form_crystals_from_clusters with {len(shard_clusters)} clusters")
        raw_crystals, cluster_stats = await form_crystals_from_clusters(user_id, shard_clusters)
        logger.info(f"🔮 [CRYSTAL FORMATION] form_crystals_from_clusters completed, generated {len(raw_crystals)} crystals")
        
        # Step 3: Process crystals with management system (UPDATE vs CREATE)
        crystals, management_stats = await process_crystals_with_management(user_id, raw_crystals, working_shards, formation_run_id)
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Processed {len(crystals)} final crystals")
        
        # Step 4: Mark shards as consumed
        await mark_all_shards_consumed(crystals, formation_stats)
        
        # Step 5: Finalize and return results
        formation_stats = finalize_formation_stats(formation_stats, crystals, cluster_stats, management_stats)
        log_formation_summary(formation_stats, crystals)
        
        logger.info(f"🔮 [CRYSTAL FORMATION] PIPELINE SUCCESS: {len(crystals)} crystals created in {formation_stats['duration_seconds']:.2f}s (run_id: {formation_run_id})")
        logger.info(f"🔮 [CRYSTAL FORMATION] Average time per crystal: {formation_stats['duration_seconds']/max(1, len(crystals)):.2f}s")
        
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
            logger.info(f"🔍 [CRYSTAL CONTEXT] Getting relevant crystals for context query: '{context_query[:100]}...'")
            response = await get_relevant_crystals_for_context(user_id, context_query, limit)
        else:
            # Fallback to recent crystals if no context query
            logger.info(f"🔍 [CRYSTAL CONTEXT] Getting recent crystals (no context query provided)")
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
                    crystals.append(Crystal(**data))
                except Exception as e:
                    logger.warning(f"Failed to parse crystal data: {str(e)}")
                    continue
        
        logger.info(f"✅ [CRYSTAL CONTEXT] Retrieved {len(crystals)} crystals for context")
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


def create_crystal_from_response(
    user_id: str,
    cluster_name: str,
    cluster_shards: List[CrystalShard],
    llm_response: Crystal
) -> Crystal:
    """
    Create a complete Crystal object from LLM response and cluster metadata.
    
    Combines the LLM-generated content with programmatic metadata
    to create a complete crystal ready for storage.
    
    Args:
        user_id: User identifier
        cluster_name: Source cluster identifier
        cluster_shards: Source shards for the crystal
        llm_response: LLM-generated crystal content
        
    Returns:
        Complete Crystal object ready for storage
        
    Raises:
        ValueError: If crystal name is invalid (None, empty, or whitespace-only)
    """
    current_time = time.time()
    
    # Validate crystal name first - reject invalid names immediately
    crystal_name = llm_response.name
    if not crystal_name or not crystal_name.strip():
        error_msg = f"❌ INVALID CRYSTAL: Crystal name is invalid ('{crystal_name}') for cluster '{cluster_name}'. LLM returned malformed response."
        logger.error(error_msg)
        raise ValueError(f"Invalid crystal name: '{crystal_name}'. Crystal names cannot be None, empty, or whitespace-only.")
    
    # Extract shard IDs using the centralized ID validation utility
    extracted_ids = [safe_id_extract(shard) for shard in cluster_shards]
    shard_ids = filter_valid_ids(extracted_ids, "crystal_shards")
    
    # Check for failed extractions
    failed_count = len(cluster_shards) - len(shard_ids)
    if failed_count > 0:
        failed_shards = []
        for i, shard in enumerate(cluster_shards):
            if not safe_id_extract(shard):
                shard_info = {
                    'index': i,
                    'convex_id': getattr(shard, 'convex_id', None),
                    '_id': getattr(shard, '_id', None),
                    'id': getattr(shard, 'id', None),
                    'quote_preview': shard.exact_quote[:50] if hasattr(shard, 'exact_quote') and shard.exact_quote else 'No quote'
                }
                failed_shards.append(shard_info)
        
        error_details = []
        for failed in failed_shards:
            error_details.append(f"Shard {failed['index']}: convex_id={failed['convex_id']}, _id={failed['_id']}, id={failed['id']}, quote='{failed['quote_preview']}'")
        
        error_msg = f"❌ CRITICAL: {failed_count} shard(s) missing valid Convex IDs:\n" + "\n".join(error_details)
        logger.error(error_msg)
        raise ValueError(f"Shards missing proper Convex IDs. This indicates a pipeline bug that must be fixed. Failed shards: {failed_count}/{len(cluster_shards)}")
    
    logger.info(f"✅ Successfully extracted {len(shard_ids)} shard IDs from {len(cluster_shards)} shards")
    
    # Create crystal with LLM content + metadata
    crystal = Crystal(
        user_id=user_id,
        crystal_id="",  # Will be set when saved to database
        
        # LLM-generated core content (name is already validated)
        name=crystal_name.strip(),
        crystal_type=llm_response.crystal_type,
        dimension=llm_response.dimension,
        description=llm_response.description,
        core_insight=llm_response.core_insight,
        detailed_analysis=llm_response.detailed_analysis,
        confidence_score=llm_response.confidence_score,
        evidence_strength=llm_response.evidence_strength,
        consistency_rating=llm_response.consistency_rating,
        stability_trend=llm_response.stability_trend,
        
        # LLM-generated guidance
        tags=llm_response.tags or [],
        behavioral_implications=llm_response.behavioral_implications or [],
        interaction_guidance=llm_response.interaction_guidance or [],
        contradiction_analysis=llm_response.contradiction_analysis or "",
        
        # Programmatic metadata
        shardIds=shard_ids,
        supporting_quotes=[s.exact_quote for s in cluster_shards if s.exact_quote],
        observation_count=len(cluster_shards),
        time_span_days=calculate_time_span_days(cluster_shards),
        
        # Default utilization metadata
        usage_count=0,
        usage_frequency=0.0,
        last_used=current_time,
        next_review_due=current_time + (86400 * 30),  # Review in 30 days
        
        # Relationship metadata (to be populated later by relationship analysis)
        secondary_dimensions=llm_response.secondary_dimensions or [],
        related_crystals=[],
        conflicting_crystals=[],
        contradicting_shards=[],
        evolution_history=[]
    )
    
    return crystal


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


async def save_crystal_with_embedding(
    user_id: str, 
    crystal: Crystal
) -> Tuple[bool, bool]:
    """
    Save crystal to database and generate embedding (Option 2 approach).
    
    Implements the crystals-only embedding strategy:
    - Save crystal to Convex database
    - Generate single embedding for crystal content
    - Handle failures gracefully (crystal saved even if embedding fails)
    
    Args:
        user_id: User identifier
        crystal: Crystal object to save
        
    Returns:
        Tuple of (crystal_saved_success, embedding_generated_success)
    """
    crystal_saved = False
    embedding_generated = False
    
    try:
        # Step 1: Save crystal to Convex database
        logger.info(f"💾 [CRYSTAL STORAGE] Saving crystal '{crystal.name}' to database")
        save_response = await save_crystal_response(user_id, crystal)
        
        if check_response_success(save_response, context="crystal_save"):
            crystal_saved = True
            logger.info(f"✅ [CRYSTAL STORAGE] Crystal '{crystal.name}' saved successfully")
        else:
            error_msg = get_response_error(save_response, context="crystal_save")
            logger.error(f"❌ [CRYSTAL STORAGE] Failed to save crystal: {error_msg}")
            return False, False
            
    except Exception as e:
        logger.error(f"❌ [CRYSTAL STORAGE] Exception saving crystal '{crystal.name}': {str(e)}")
        return False, False
    
    try:
        # Step 2: Generate embedding for crystal (non-blocking)
        logger.info(f"🎯 [CRYSTAL EMBEDDING] Generating embedding for crystal '{crystal.name}'")
        
        # Combine crystal content for embedding
        crystal_content = f"""
        {crystal.name}
        
        {crystal.description}
        
        Core Insight: {crystal.core_insight}
        
        Analysis: {crystal.detailed_analysis}
        
        Behavioral Implications: {' | '.join(crystal.behavioral_implications)}
        """.strip()
        
        # Generate embedding using Convex API
        embedding_result = await generate_embedding(crystal_content)
        
        if embedding_result and embedding_result.get("success"):
            embedding_generated = True
            logger.info(f"✅ [CRYSTAL EMBEDDING] Embedding generated for crystal '{crystal.name}'")
        else:
            logger.warning(f"⚠️ [CRYSTAL EMBEDDING] Failed to generate embedding for crystal '{crystal.name}': {embedding_result}")
            
    except Exception as e:
        logger.warning(f"⚠️ [CRYSTAL EMBEDDING] Exception generating embedding for crystal '{crystal.name}': {str(e)}")
        # Non-blocking failure - crystal is still saved
    
    return crystal_saved, embedding_generated


# Convenience function for external API integration
async def process_user_shards_to_crystals(
    user_id: str, 
    max_shards: Optional[int] = None
) -> Tuple[List[Crystal], Dict[str, any]]:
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
        # Fetch user shards from database with detailed logging
        from app.convex_toolkit.api.crystal_convex import get_shards
        
        logger.info(f"📡 [PROCESS SHARDS TO CRYSTALS] ===== SHARD RETRIEVAL =====")
        logger.info(f"📡 [PROCESS SHARDS TO CRYSTALS] Fetching shards for user {user_id} (limit: {max_shards or 1000})")
        
        shards_response = await get_shards(user_id, limit=max_shards or 1000)
        
        # Log the raw response for debugging
        logger.info(f"📡 [PROCESS SHARDS TO CRYSTALS] Raw API response type: {type(shards_response)}")
        logger.info(f"📡 [PROCESS SHARDS TO CRYSTALS] Raw API response keys: {list(shards_response.keys()) if isinstance(shards_response, dict) else 'Not a dict'}")
        
        if not shards_response.get("success"):
            error_msg = shards_response.get("error", "Unknown error")
            logger.error(f"❌ [PROCESS SHARDS TO CRYSTALS] Failed to fetch shards for user {user_id}: {error_msg}")
            logger.error(f"❌ [PROCESS SHARDS TO CRYSTALS] Full response: {shards_response}")
            return [], {"error": "Failed to fetch user shards"}
        
        user_shards = shards_response.get("data", [])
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
                if not converted_shard.convex_id and '_id' in shard_data:
                    converted_shard.convex_id = shard_data['_id']
                
                converted_shards.append(converted_shard)
                
            user_shards = converted_shards
            
            # Validation: Ensure all shards have Convex IDs
            missing_ids = [i for i, shard in enumerate(user_shards) if not shard.convex_id]
            if missing_ids:
                logger.error(f"❌ CRITICAL: {len(missing_ids)} shards missing Convex IDs at indices: {missing_ids}")
                raise ValueError(f"Shards missing Convex IDs. This will cause crystal formation to fail.")
        
        # Run complete crystal formation pipeline
        return await complete_crystal_formation_pipeline(user_id, user_shards)
        
    except Exception as e:
        error_msg = f"Failed to process user shards to crystals: {str(e)}"
        logger.error(error_msg)
        return [], {"error": error_msg}
