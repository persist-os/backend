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
from typing import List, Dict, Optional, Tuple
from datetime import datetime

from .shard_clustering import cluster_shards_for_crystal_formation
from .crystal_agent import create_crystal_agent
from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.crystal_convex import save_crystal_response
from app.convex_toolkit.api.vector_search_convex import generate_embedding

logger = logging.getLogger(__name__)


async def complete_crystal_formation_pipeline(
    user_id: str, 
    user_shards: List[CrystalShard]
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
        
    Returns:
        Tuple of (created_crystals, formation_stats)
    """
    formation_stats = {
        "input_shards": len(user_shards),
        "clusters_formed": 0,
        "crystals_created": 0,
        "crystals_failed": 0,
        "embeddings_generated": 0,
        "embeddings_failed": 0,
        "start_time": time.time(),
        "errors": []
    }
    
    logger.info(f"🔮 [CRYSTAL FORMATION] Starting pipeline for user {user_id} with {len(user_shards)} shards")
    
    try:
        # Step 1: Cluster shards using sophisticated ML + embedding pipeline
        logger.info("🔮 [CRYSTAL FORMATION] Step 1: Clustering shards...")
        shard_clusters = await cluster_shards_for_crystal_formation(user_shards)
        formation_stats["clusters_formed"] = len(shard_clusters)
        
        if not shard_clusters:
            logger.warning(f"🔮 [CRYSTAL FORMATION] No clusters formed from {len(user_shards)} shards")
            formation_stats["end_time"] = time.time()
            return [], formation_stats
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Formed {len(shard_clusters)} clusters: {list(shard_clusters.keys())}")
        
        # Step 2: Transform clusters into crystals using LLM
        logger.info("🔮 [CRYSTAL FORMATION] Step 2: Synthesizing crystals from clusters...")
        crystals, cluster_stats = await form_crystals_from_clusters(user_id, shard_clusters)
        
        # Update stats
        formation_stats["crystals_created"] = cluster_stats["crystals_created"]
        formation_stats["crystals_failed"] = cluster_stats["crystals_failed"]
        formation_stats["embeddings_generated"] = cluster_stats["embeddings_generated"]
        formation_stats["embeddings_failed"] = cluster_stats["embeddings_failed"]
        formation_stats["errors"].extend(cluster_stats["errors"])
        
        formation_stats["end_time"] = time.time()
        formation_stats["duration_seconds"] = formation_stats["end_time"] - formation_stats["start_time"]
        
        logger.info(f"🔮 [CRYSTAL FORMATION] Pipeline complete: {len(crystals)} crystals created")
        return crystals, formation_stats
        
    except Exception as e:
        error_msg = f"Crystal formation pipeline failed: {str(e)}"
        logger.error(f"🔮 [CRYSTAL FORMATION] {error_msg}")
        formation_stats["errors"].append(error_msg)
        formation_stats["end_time"] = time.time()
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
    
    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Processing {len(shard_clusters)} clusters for user {user_id}")
    
    for cluster_name, cluster_shards in shard_clusters.items():
        try:
            logger.info(f"🔮 [CRYSTAL SYNTHESIS] Processing cluster '{cluster_name}' with {len(cluster_shards)} shards")
            
            # Step 1: Prepare cluster content for LLM analysis
            cluster_context = prepare_cluster_for_llm(cluster_shards, cluster_name)
            
            # Step 2: Generate crystal using LLM agent
            crystal_agent = create_crystal_agent(user_id)
            crystal_response = crystal_agent.run(cluster_context)
            
            # Step 3: Extract parsed Crystal from RunOutput
            if hasattr(crystal_response, 'content'):
                # This is a RunOutput object from Agno v2.0
                if isinstance(crystal_response.content, Crystal):
                    parsed_crystal = crystal_response.content
                else:
                    logger.error(f"Expected Crystal object, got {type(crystal_response.content)}")
                    raise ValueError(f"Agent returned unexpected content type: {type(crystal_response.content)}")
            else:
                logger.error(f"Agent response missing content attribute: {type(crystal_response)}")
                raise ValueError(f"Agent response missing content: {type(crystal_response)}")
            
            # Step 4: Create crystal object with metadata
            crystal = create_crystal_from_response(
                user_id=user_id,
                cluster_name=cluster_name,
                cluster_shards=cluster_shards,
                llm_response=parsed_crystal
            )
            
            # Step 5: Save crystal with embedding generation
            crystal_saved, embedding_success = await save_crystal_with_embedding(user_id, crystal)
            
            if crystal_saved:
                crystals.append(crystal)
                stats["crystals_created"] += 1
                
                if embedding_success:
                    stats["embeddings_generated"] += 1
                else:
                    stats["embeddings_failed"] += 1
                    
                logger.info(f"✅ [CRYSTAL SYNTHESIS] Crystal '{crystal.name}' created successfully")
            else:
                stats["crystals_failed"] += 1
                stats["errors"].append(f"Failed to save crystal from cluster {cluster_name}")
                
        except Exception as e:
            error_msg = f"Failed to form crystal from cluster '{cluster_name}': {str(e)}"
            logger.error(f"❌ [CRYSTAL SYNTHESIS] {error_msg}")
            stats["crystals_failed"] += 1
            stats["errors"].append(error_msg)
            continue
    
    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Completed: {stats['crystals_created']} created, {stats['crystals_failed']} failed")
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
    """
    current_time = time.time()
    
    # Extract shard IDs (handles both string IDs and object references)
    shard_ids = []
    for shard in cluster_shards:
        if hasattr(shard, 'id') and shard.id:
            shard_ids.append(shard.id)
        elif hasattr(shard, '_id') and shard._id:
            shard_ids.append(shard._id)
        else:
            # Generate temporary ID if none exists
            shard_ids.append(f"temp_{hash(str(shard.exact_quote or '') + str(shard.created_at))}")
    
    # Create crystal with LLM content + metadata
    crystal = Crystal(
        crystal_id=f"{user_id}_{cluster_name}_{int(current_time)}",
        
        # LLM-generated core content
        name=llm_response.name,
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
        # Fetch user shards from database
        from app.convex_toolkit.api.crystal_convex import get_shards
        
        shards_response = await get_shards(user_id, limit=max_shards or 1000)
        
        if not shards_response.get("success"):
            logger.error(f"Failed to fetch shards for user {user_id}: {shards_response.get('error')}")
            return [], {"error": "Failed to fetch user shards"}
        
        user_shards = shards_response.get("data", [])
        
        # Convert to CrystalShard objects if needed
        if user_shards and isinstance(user_shards[0], dict):
            user_shards = [CrystalShard(**shard_data) for shard_data in user_shards]
        
        # Run complete crystal formation pipeline
        return await complete_crystal_formation_pipeline(user_id, user_shards)
        
    except Exception as e:
        error_msg = f"Failed to process user shards to crystals: {str(e)}"
        logger.error(error_msg)
        return [], {"error": error_msg}
