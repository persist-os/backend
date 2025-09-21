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
from app.convex_toolkit.api.formation_convex import (
    check_formation_eligibility,
    start_formation,
    complete_formation,
    fail_formation
)
from ..crystal_management_system import process_crystals_with_management
from ..shard_management_system import update_shard_usage_tracking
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
    Complete end-to-end crystal formation pipeline.
    
    This is the main orchestrator that connects all crystal formation components:
    1. Shard clustering (ML + embeddings + constraints)
    2. LLM-powered crystal synthesis  
    3. Crystal storage with embedding generation
    
    Args:
        user_id: User identifier
        user_shards: List of user's crystal shards
        formation_run_id: Optional unique identifier for this formation run. If not provided, 
                         a UUID will be generated automatically.
        
    Returns:
        Tuple of (created_crystals, formation_stats)
    """
    # Use formation_run_id if provided, otherwise it will be created by the management system
    # The management system will create a proper Convex ID when needed
    
    formation_stats = {
        "input_shards": len(user_shards),
        "clusters_formed": 0,
        "crystals_created": 0,
        "crystals_failed": 0,
        "embeddings_generated": 0,
        "embeddings_failed": 0,
        "start_time": time.time(),
        "formation_run_id": formation_run_id,  # May be None initially, will be set by management system
        "errors": []
    }
    
    logger.info(f"🔮 [CRYSTAL FORMATION] Starting pipeline for user {user_id} with {len(user_shards)} shards (run_id: {formation_run_id})")
    logger.info(f"🔮 [CRYSTAL FORMATION] TRIGGER DETAILS:")
    logger.info(f"  • Formation Run ID: {formation_run_id}")
    logger.info(f"  • User ID: {user_id}")
    logger.info(f"  • Input Shard Count: {len(user_shards)}")
    logger.info(f"  • Pipeline Start Time: {datetime.fromtimestamp(formation_stats['start_time'])}")
    
    # Log detailed shard information for debugging
    shard_dimensions = {}
    shard_sources = {}
    for shard in user_shards:
        dim = shard.dimension or "unknown"
        shard_dimensions[dim] = shard_dimensions.get(dim, 0) + 1
        
        source = getattr(shard, 'source', 'unknown')
        shard_sources[source] = shard_sources.get(source, 0) + 1
    
    logger.info(f"🔮 [CRYSTAL FORMATION] SHARD ANALYSIS:")
    logger.info(f"  • Shard dimensions: {dict(shard_dimensions)}")
    logger.info(f"  • Shard sources: {dict(shard_sources)}")
    logger.info(f"  • Convex IDs present: {sum(1 for s in user_shards if getattr(s, 'convex_id', None))}/{len(user_shards)}")
    
    try:
        # Step 1: Cluster shards using sophisticated ML + embedding pipeline
        logger.info("🔮 [CRYSTAL FORMATION] Step 1: Clustering shards...")
        logger.info(f"🔮 [CRYSTAL FORMATION] CLUSTERING TRIGGER: Starting clustering for {len(user_shards)} shards")
        clustering_start_time = time.time()
        
        shard_clusters = await cluster_shards_for_crystal_formation(user_shards)
        formation_stats["clusters_formed"] = len(shard_clusters)
        
        clustering_duration = time.time() - clustering_start_time
        logger.info(f"🔮 [CRYSTAL FORMATION] CLUSTERING COMPLETE: {len(shard_clusters)} clusters formed in {clustering_duration:.2f}s")
        
        if not shard_clusters:
            logger.warning(f"🔮 [CRYSTAL FORMATION] CLUSTERING FAILED: No clusters formed from {len(user_shards)} shards")
            logger.warning(f"🔮 [CRYSTAL FORMATION] This may indicate:")
            logger.warning(f"  • Insufficient shard diversity")
            logger.warning(f"  • Quality filters too restrictive")
            logger.warning(f"  • ML clustering parameters too strict")
            formation_stats["end_time"] = time.time()
            return [], formation_stats
        
        logger.info(f"🔮 [CRYSTAL FORMATION] CLUSTERING SUCCESS: Formed {len(shard_clusters)} clusters: {list(shard_clusters.keys())}")
        for cluster_name, cluster_shards in shard_clusters.items():
            logger.info(f"  • Cluster '{cluster_name}': {len(cluster_shards)} shards")
        
        # Step 2: Transform clusters into crystals using LLM
        logger.info("🔮 [CRYSTAL FORMATION] Step 2: Synthesizing crystals from clusters...")
        logger.info(f"🔮 [CRYSTAL FORMATION] SYNTHESIS TRIGGER: Starting LLM synthesis for {len(shard_clusters)} clusters")
        synthesis_start_time = time.time()
        
        raw_crystals, cluster_stats = await form_crystals_from_clusters(user_id, shard_clusters)
        
        synthesis_duration = time.time() - synthesis_start_time
        logger.info(f"🔮 [CRYSTAL FORMATION] SYNTHESIS COMPLETE: Generated {len(raw_crystals)} raw crystals in {synthesis_duration:.2f}s")
        
        # Step 3: Process crystals with management system (UPDATE vs CREATE)
        logger.info(f"🔮 [CRYSTAL FORMATION] Step 3: Processing crystals with management system (run_id: {formation_run_id})...")
        logger.info(f"🔮 [CRYSTAL FORMATION] MANAGEMENT TRIGGER: Processing {len(raw_crystals)} raw crystals")
        logger.info(f"🔮 [CRYSTAL FORMATION] Formation Run ID for tracking: {formation_run_id}")
        management_start_time = time.time()
        
        crystals, management_stats = await process_crystals_with_management(user_id, raw_crystals, user_shards, formation_run_id)
        
        management_duration = time.time() - management_start_time
        logger.info(f"🔮 [CRYSTAL FORMATION] MANAGEMENT COMPLETE: Processed {len(crystals)} final crystals in {management_duration:.2f}s")
        logger.info(f"🔮 [CRYSTAL FORMATION] Management actions: {management_stats}")
        
        # Step 4: Update shard usage tracking
        logger.info("🔮 [CRYSTAL FORMATION] Step 4: Updating shard usage tracking...")
        logger.info(f"🔮 [CRYSTAL FORMATION] TRACKING TRIGGER: Updating usage for {len(user_shards)} shards")
        tracking_start_time = time.time()
        
        # Use the new ID validation utility to safely extract shard IDs
        shard_ids = [safe_id_extract(shard) for shard in user_shards]
        valid_shard_ids = filter_valid_ids(shard_ids, "crystal_shards")
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Valid shard IDs for tracking: {len(valid_shard_ids)}/{len(user_shards)}")
        
        if valid_shard_ids:
            await update_shard_usage_tracking(user_id, valid_shard_ids)
            tracking_duration = time.time() - tracking_start_time
            logger.info(f"🔮 [CRYSTAL FORMATION] TRACKING COMPLETE: Updated {len(valid_shard_ids)} shard records in {tracking_duration:.2f}s")
        else:
            logger.warning(f"🔮 [CRYSTAL FORMATION] TRACKING SKIPPED: No valid shard IDs found for tracking")
        
        # Update stats with management system results
        formation_stats["crystals_created"] = management_stats.get("crystals_created", 0)
        formation_stats["crystals_updated"] = management_stats.get("crystals_updated", 0)
        formation_stats["crystals_merged"] = management_stats.get("crystals_merged", 0)
        formation_stats["evolution_events"] = management_stats.get("evolution_events", 0)
        # Update formation_run_id with the actual ID used by management system
        if "formation_run_id" in management_stats:
            formation_stats["formation_run_id"] = management_stats["formation_run_id"]
        formation_stats["crystals_failed"] = cluster_stats["crystals_failed"]
        formation_stats["raw_crystals_generated"] = cluster_stats["crystals_created"]  # Before management
        formation_stats["embeddings_generated"] = cluster_stats.get("embeddings_generated", 0)
        formation_stats["embeddings_failed"] = cluster_stats.get("embeddings_failed", 0)
        formation_stats["errors"].extend(cluster_stats["errors"])
        
        # Log detailed final stats
        logger.info(f"📊 [CRYSTAL FORMATION] PIPELINE COMPLETE - FINAL STATISTICS:")
        logger.info(f"  • Formation Run ID: {formation_stats.get('formation_run_id', formation_run_id)}")
        logger.info(f"  • User ID: {user_id}")
        logger.info(f"  • Input shards: {formation_stats['input_shards']}")
        logger.info(f"  • Clusters formed: {formation_stats['clusters_formed']}")
        logger.info(f"  • Raw crystals generated: {formation_stats['raw_crystals_generated']}")
        logger.info(f"  • Final crystals created: {formation_stats['crystals_created']}")
        logger.info(f"  • Crystals updated: {formation_stats['crystals_updated']}")
        logger.info(f"  • Crystals merged: {formation_stats['crystals_merged']}")
        logger.info(f"  • Evolution events: {formation_stats['evolution_events']}")
        logger.info(f"  • Failed crystals: {formation_stats['crystals_failed']}")
        logger.info(f"  • Embeddings generated: {formation_stats['embeddings_generated']}")
        logger.info(f"  • Embeddings failed: {formation_stats['embeddings_failed']}")
        
        formation_stats["end_time"] = time.time()
        formation_stats["duration_seconds"] = formation_stats["end_time"] - formation_stats["start_time"]
        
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


async def form_crystals_from_clusters(
    user_id: str, 
    shard_clusters: Dict[str, List[CrystalShard]]
) -> Tuple[List[Crystal], Dict[str, any]]:
    """
    Transform clustered shards into crystals using LLM analysis.
    
    This is the core transformation step that bridges clustering and crystal creation.
    Each cluster is processed independently with graceful error handling.
    
    Args:
        user_id: User identifier
        shard_clusters: Dictionary of cluster_name -> [shards]
        
    Returns:
        Tuple of (created_crystals, processing_stats)
    """
    crystals = []
    stats = {
        "crystals_created": 0,
        "crystals_failed": 0,
        "embeddings_generated": 0,
        "embeddings_failed": 0,
        "errors": []
    }
    
    logger.info(f"🔮 [CRYSTAL SYNTHESIS] SYNTHESIS STARTING: Processing {len(shard_clusters)} clusters for user {user_id}")
    
    # Log cluster details for debugging
    for cluster_name, cluster_shards in shard_clusters.items():
        logger.info(f"🔮 [CRYSTAL SYNTHESIS] Cluster '{cluster_name}': {len(cluster_shards)} shards")
        dimensions = [s.dimension for s in cluster_shards if s.dimension]
        logger.info(f"  • Dimensions: {list(set(dimensions))}")
        confidence_levels = [s.confidence_level for s in cluster_shards if s.confidence_level]
        logger.info(f"  • Confidence levels: {list(set(confidence_levels))}")
    
    # Step 0: Get existing crystals to provide context to agents (OPTIMIZED with batch operations)
    logger.info(f"🔍 [CRYSTAL SYNTHESIS] CONTEXT TRIGGER: Fetching existing crystals for context using batch operations")
    context_start_time = time.time()
    
    from app.convex_toolkit.api.batch_operations import BatchOperationsManager
    
    batch_manager = BatchOperationsManager(user_id)
    cluster_contexts = await batch_manager.optimize_crystal_formation_context(shard_clusters)
    
    context_duration = time.time() - context_start_time
    logger.info(f"🔍 [CRYSTAL SYNTHESIS] CONTEXT COMPLETE: Retrieved context in {context_duration:.2f}s")
    
    # For backward compatibility, create a combined list of all existing crystals
    existing_crystals = []
    for cluster_crystals in cluster_contexts.values():
        existing_crystals.extend(cluster_crystals)
    
    # Remove duplicates while preserving order
    seen_ids = set()
    unique_crystals = []
    for crystal in existing_crystals:
        if crystal.crystal_id not in seen_ids:
            unique_crystals.append(crystal)
            seen_ids.add(crystal.crystal_id)
    
    existing_crystals = unique_crystals
    logger.info(f"📚 [CRYSTAL SYNTHESIS] Found {len(existing_crystals)} unique existing crystals for context")
    
    # Process each cluster individually with detailed logging
    cluster_count = 0
    total_clusters = len(shard_clusters)
    
    for cluster_name, cluster_shards in shard_clusters.items():
        cluster_count += 1
        cluster_start_time = time.time()
        
        try:
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] CLUSTER PROCESSING ({cluster_count}/{total_clusters}): '{cluster_name}' with {len(cluster_shards)} shards")
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Cluster details:")
            logger.info(f"  • Cluster name: {cluster_name}")
            logger.info(f"  • Shard count: {len(cluster_shards)}")
            logger.info(f"  • Shard IDs: {[getattr(s, 'convex_id', 'No ID') for s in cluster_shards[:3]]}{'...' if len(cluster_shards) > 3 else ''}")
            
            # Log sample shard content for debugging
            if cluster_shards:
                sample_shard = cluster_shards[0]
                logger.info(f"  • Sample quote: '{(sample_shard.exact_quote or 'No quote')[:100]}{'...' if len(sample_shard.exact_quote or '') > 100 else ''}'")
                logger.info(f"  • Primary dimension: {sample_shard.dimension}")
                logger.info(f"  • Confidence level: {sample_shard.confidence_level}")
            
            # Step 1: Prepare cluster content for LLM analysis with existing crystal context (OPTIMIZED)
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Step 1: Preparing context for cluster '{cluster_name}'")
            context_prep_start = time.time()
            
            # Use cluster-specific context if available, otherwise fall back to all existing crystals
            cluster_specific_crystals = cluster_contexts.get(cluster_name, existing_crystals)
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Using {len(cluster_specific_crystals)} existing crystals for context")
            
            cluster_context = prepare_cluster_for_llm_with_context(
                cluster_shards, cluster_name, cluster_specific_crystals
            )
            
            context_prep_duration = time.time() - context_prep_start
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Context prepared in {context_prep_duration:.2f}s ({len(cluster_context)} chars)")
            
            # Step 2: Generate crystals using LLM agent
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Step 2: Invoking LLM agent for cluster '{cluster_name}'")
            agent_start_time = time.time()
            
            crystal_agent = create_crystal_agent(user_id)
            crystal_response = crystal_agent.run(cluster_context)
            
            agent_duration = time.time() - agent_start_time
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] LLM agent completed in {agent_duration:.2f}s")
            
            # Step 3: Extract parsed crystals from RunOutput (agent returns CrystalListResponse)
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Step 3: Extracting crystals from agent response for cluster '{cluster_name}'")
            extraction_start_time = time.time()
            
            parsed_crystals = []
            if hasattr(crystal_response, 'content'):
                # This is a RunOutput object from Agno v2.0
                if hasattr(crystal_response.content, 'crystals'):
                    # Agent returns CrystalListResponse object with crystals field
                    parsed_crystals = crystal_response.content.crystals
                    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Extracted {len(parsed_crystals)} crystals from CrystalListResponse")
                elif isinstance(crystal_response.content, list):
                    # Fallback: Agent returns list of Crystal objects (legacy)
                    parsed_crystals = crystal_response.content
                    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Extracted {len(parsed_crystals)} crystals from list response")
                elif hasattr(crystal_response.content, 'name') and hasattr(crystal_response.content, 'crystal_type'):
                    # Single crystal returned (check for Crystal attributes instead of isinstance)
                    parsed_crystals = [crystal_response.content]
                    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Extracted 1 crystal from single response")
                else:
                    logger.error(f"🔮 [CRYSTAL SYNTHESIS] AGENT ERROR: Expected CrystalListResponse, Crystal or list of Crystals, got {type(crystal_response.content)}")
                    raise ValueError(f"Agent returned unexpected content type: {type(crystal_response.content)}")
            else:
                logger.error(f"🔮 [CRYSTAL SYNTHESIS] AGENT ERROR: Agent response missing content attribute: {type(crystal_response)}")
                raise ValueError(f"Agent response missing content: {type(crystal_response)}")
            
            extraction_duration = time.time() - extraction_start_time
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Crystal extraction completed in {extraction_duration:.2f}s")
            
            # Step 4: Process each crystal from the cluster
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Step 4: Processing {len(parsed_crystals)} crystals from cluster '{cluster_name}'")
            
            for i, parsed_crystal in enumerate(parsed_crystals):
                crystal_process_start = time.time()
                try:
                    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Processing crystal {i+1}/{len(parsed_crystals)} from cluster '{cluster_name}'")
                    
                    # Create crystal object with metadata (includes name validation)
                    crystal = create_crystal_from_response(
                        user_id=user_id,
                        cluster_name=f"{cluster_name}_{i}" if len(parsed_crystals) > 1 else cluster_name,
                        cluster_shards=cluster_shards,
                        llm_response=parsed_crystal
                    )
                    
                    crystal_process_duration = time.time() - crystal_process_start
                    
                    # Note: We don't save crystals here anymore - that's handled by the management system
                    crystals.append(crystal)
                    stats["crystals_created"] += 1
                    
                    logger.info(f"✅ [CRYSTAL SYNTHESIS] Crystal '{crystal.name}' prepared successfully in {crystal_process_duration:.2f}s")
                    logger.info(f"  • Crystal ID: {crystal.crystal_id}")
                    logger.info(f"  • Crystal type: {crystal.crystal_type}")
                    logger.info(f"  • Dimension: {crystal.dimension}")
                    logger.info(f"  • Confidence: {crystal.confidence_score}")
                    logger.info(f"  • Evidence strength: {crystal.evidence_strength}")
                    logger.info(f"  • Linked shards: {len(crystal.shardIds)}")
                    
                except ValueError as ve:
                    crystal_process_duration = time.time() - crystal_process_start
                    # Handle validation errors (like invalid crystal names) specifically
                    if "Invalid crystal name" in str(ve):
                        error_msg = f"Crystal {i+1} from cluster '{cluster_name}' rejected due to invalid name: {str(ve)}"
                        logger.warning(f"⚠️ [CRYSTAL SYNTHESIS] {error_msg} (failed in {crystal_process_duration:.2f}s)")
                    else:
                        error_msg = f"Crystal {i+1} from cluster '{cluster_name}' validation failed: {str(ve)}"
                        logger.error(f"❌ [CRYSTAL SYNTHESIS] {error_msg} (failed in {crystal_process_duration:.2f}s)")
                    stats["crystals_failed"] += 1
                    stats["errors"].append(error_msg)
                    continue
                except Exception as e:
                    crystal_process_duration = time.time() - crystal_process_start
                    error_msg = f"Failed to create crystal {i+1} from cluster '{cluster_name}': {str(e)}"
                    logger.error(f"❌ [CRYSTAL SYNTHESIS] {error_msg} (failed in {crystal_process_duration:.2f}s)")
                    stats["crystals_failed"] += 1
                    stats["errors"].append(error_msg)
                    continue
            
            cluster_duration = time.time() - cluster_start_time
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] CLUSTER COMPLETE: '{cluster_name}' processed in {cluster_duration:.2f}s")
            logger.info(f"  • Crystals created: {len([c for c in crystals if cluster_name in c.crystal_id])}")
            logger.info(f"  • Crystals failed: {sum(1 for e in stats['errors'] if cluster_name in e)}")
                
        except Exception as e:
            cluster_duration = time.time() - cluster_start_time
            error_msg = f"Failed to form crystals from cluster '{cluster_name}': {str(e)}"
            logger.error(f"❌ [CRYSTAL SYNTHESIS] CLUSTER FAILED: {error_msg} (failed in {cluster_duration:.2f}s)")
            stats["crystals_failed"] += 1
            stats["errors"].append(error_msg)
            continue
    
    # Final synthesis summary
    total_synthesis_duration = time.time() - context_start_time
    logger.info(f"🔮 [CRYSTAL SYNTHESIS] SYNTHESIS COMPLETE:")
    logger.info(f"  • Total clusters processed: {total_clusters}")
    logger.info(f"  • Crystals created: {stats['crystals_created']}")
    logger.info(f"  • Crystals failed: {stats['crystals_failed']}")
    logger.info(f"  • Total synthesis time: {total_synthesis_duration:.2f}s")
    logger.info(f"  • Average time per cluster: {total_synthesis_duration/max(1, total_clusters):.2f}s")
    
    return crystals, stats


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
        
        # Handle both ConvexResponse objects and dict responses
        success = False
        crystal_data = []
        error_msg = "Unknown error"
        
        if hasattr(response, 'success'):
            # ConvexResponse object
            success = response.success
            crystal_data = response.data or []
            error_msg = response.error or "Unknown error"
        elif isinstance(response, dict):
            # Dict response
            success = response.get("success", False)
            crystal_data = response.get("data", [])
            error_msg = response.get("error", "Unknown error")
        
        if success:
            crystals = []
            
            for data in crystal_data:
                if isinstance(data, dict):
                    try:
                        crystals.append(Crystal(**data))
                    except Exception as e:
                        logger.warning(f"Failed to parse crystal data: {str(e)}")
                        continue
            
            logger.info(f"✅ [CRYSTAL CONTEXT] Retrieved {len(crystals)} crystals for context")
            return crystals
        else:
            logger.warning(f"Failed to fetch existing crystals: {error_msg}")
            return []
            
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
        crystal_id=f"{user_id}_{cluster_name}_{int(current_time)}",
        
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
        
        if save_response.success:
            crystal_saved = True
            logger.info(f"✅ [CRYSTAL STORAGE] Crystal '{crystal.name}' saved successfully")
        else:
            logger.error(f"❌ [CRYSTAL STORAGE] Failed to save crystal: {save_response.error}")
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
