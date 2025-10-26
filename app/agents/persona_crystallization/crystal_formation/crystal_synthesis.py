"""
Crystal Synthesis Module - LLM-Powered Crystal Formation

Essential functions for forming crystals from shard clusters using LLM analysis.
Lean implementation focusing only on LLM formation logic.
Management/lifecycle handled by unified entities system.
"""

import logging
import time
from typing import List, Dict, Tuple, Any, Optional

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
logger = logging.getLogger(__name__)


def extract_dimension_from_cluster_name(cluster_name: str) -> str:
    """Extract primary dimension from cluster name for proper crystal isolation."""
    if not cluster_name:
        return "unknown"
    
    if "_broad_pattern" in cluster_name:
        return cluster_name.replace("_broad_pattern", "")
    elif "_pattern_" in cluster_name:
        return cluster_name.split("_pattern_")[0]
    elif "_emergency_fallback_cluster" in cluster_name:
        return cluster_name.replace("_emergency_fallback_cluster", "")
    elif "_fallback_cluster" in cluster_name:
        return cluster_name.replace("_fallback_cluster", "")
    
    parts = cluster_name.split("_")
    if len(parts) >= 2 and parts[-1].isdigit():
        return "_".join(parts[:-1])
    elif len(parts) >= 2:
        return parts[0]
    
    return cluster_name


def extract_crystal_data_from_agent_response(run_output: Any) -> Crystal:
    """Safely extract Crystal data from RunOutput object returned by agent.run()."""
    if hasattr(run_output, 'content'):
        content = run_output.content
        
        if hasattr(content, 'crystals'):
            crystals_list = content.crystals
            if crystals_list and len(crystals_list) > 0:
                return crystals_list[0]
            raise ValueError("CrystalListResponse contained no crystals")
        
        if isinstance(content, Crystal):
            return content
        
        raise ValueError(f"Unrecognized content type: {type(content)}")
    
    if isinstance(run_output, Crystal):
        return run_output
    
    raise ValueError(f"Cannot extract Crystal from type: {type(run_output)}")


def extract_context_from_shards(shards: List[CrystalShard]) -> Dict[str, Optional[str]]:
    """Extract project/widget context from source shards."""
    project_id = None
    widget_id = None
    
    for shard in shards:
        if hasattr(shard, 'project_id') and shard.project_id:
            project_id = shard.project_id
        if hasattr(shard, 'widget_id') and shard.widget_id:
            widget_id = shard.widget_id
        if project_id and widget_id:
            break
    
    return {"project_id": project_id, "widget_id": widget_id}


def create_crystal_from_response(
    user_id: str,
    cluster_name: str,
    cluster_shards: List[CrystalShard],
    extracted_crystal: Crystal
) -> Crystal:
    """Create complete crystal object from LLM response and cluster metadata."""
    now = time.time()
    
    shard_ids = [
        shard.convex_id for shard in cluster_shards 
        if hasattr(shard, 'convex_id') and shard.convex_id
    ]
    
    crystal_dimension = extract_dimension_from_cluster_name(cluster_name)
    
    crystal = Crystal(
        user_id=user_id,
        name=extracted_crystal.name,
        description=extracted_crystal.description or "",
        crystal_type=extracted_crystal.crystal_type or "stable_trait",
        dimension=crystal_dimension,
        core_insight=extracted_crystal.core_insight or "",
        behavioral_implications=extracted_crystal.behavioral_implications or [],
        interaction_guidance=extracted_crystal.interaction_guidance or [],
        confidence_score=extracted_crystal.confidence_score or "medium",
        evidence_strength=extracted_crystal.evidence_strength or "moderate",
        lifecycle_stage=extracted_crystal.lifecycle_stage or "embryo",
        shardIds=shard_ids,
        observation_count=len(cluster_shards),
        createdAt=now,
        updatedAt=now,
    )
    
    return crystal


def prepare_cluster_for_llm_with_context(
    cluster_shards: List[CrystalShard], 
    cluster_name: str,
    existing_crystals: List[Crystal],
    user_info_formatted: str = "",
    vector_search_results: List[Dict[str, Any]] = None,
    shard_results: List[Dict[str, Any]] = None
) -> str:
    """Convert shard cluster into LLM-digestible context with existing crystal awareness."""
    from app.agents.persona_crystallization.crystal_formation.crystal_formation import prepare_cluster_for_llm
    
    base_context = prepare_cluster_for_llm(cluster_shards, cluster_name)
    
    if user_info_formatted:
        base_context += f"\n\n=== USER CONTEXT ===\n{user_info_formatted}"
    
    if vector_search_results:
        base_context += f"\n\n=== RELEVANT CONTENT ({len(vector_search_results)} items) ===\n"
        for idx, result in enumerate(vector_search_results[:5], 1):
            content_type = result.get('type', 'unknown')
            text_preview = result.get('text', '')[:200]
            base_context += f"\n{idx}. [{content_type}] {text_preview}..."
    
    if shard_results:
        base_context += f"\n\n=== RELATED SHARDS ({len(shard_results)} shards) ===\n"
        for idx, shard in enumerate(shard_results[:10], 1):
            quote = shard.get('exact_quote', '')[:100]
            reveals = shard.get('what_it_reveals', '')[:100]
            base_context += f"\n{idx}. \"{quote}\" → {reveals}"
    
    if not existing_crystals:
        return base_context + "\n\nNOTE: No existing crystals found. Create new crystals as appropriate."
    
    primary_dimension = cluster_shards[0].dimension if cluster_shards else "unknown"
    relevant_crystals = [
        c for c in existing_crystals 
        if c.dimension == primary_dimension or primary_dimension in (c.secondary_dimensions or [])
    ]
    
    if not relevant_crystals:
        return base_context + f"\n\nNOTE: No existing crystals found for dimension '{primary_dimension}'."
    
    existing_context = f"\n\nEXISTING CRYSTALS ({len(relevant_crystals)} in related dimensions):"
    existing_context += "\nConsider whether insights should UPDATE existing crystal, CREATE new, or MERGE."
    
    for i, crystal in enumerate(relevant_crystals[:5], 1):
        existing_context += f"""
        
        Crystal {i}:
        • Name: {crystal.name}
        • Type: {crystal.crystal_type}
        • Dimension: {crystal.dimension}
        • Core Insight: {crystal.core_insight}
        • Confidence: {crystal.confidence_score}
        • Evidence: {crystal.evidence_strength}
        • Observations: {crystal.observation_count}
        • ID: {crystal.crystal_id}
        """
    
    existing_context += """
    
    DECISION GUIDANCE:
    - >75% overlap with existing → suggest UPDATE
    - Complementary to existing → suggest MERGE
    - Genuinely different pattern → CREATE new
    - Include decision reasoning in 'contradiction_analysis' field with crystal_id if UPDATE/MERGE
    """
    
    return base_context + existing_context


async def form_crystals_from_clusters(
    user_id: str, 
    shard_clusters: Dict[str, List[CrystalShard]]
) -> Tuple[List[Crystal], Dict[str, Any]]:
    """
    Transform clustered shards into crystals using LLM analysis.
    Returns raw Crystal objects (not saved) for EntityProcessor to handle.
    """
    from .crystal_agent import create_crystal_agent
    # BatchOperationsManager removed - not used in this file
    from app.agents.shared.context_enrichment_service import ContextEnrichmentService
    
    crystals = []
    stats = {
        "raw_crystals_generated": 0,
        "crystals_failed": 0,
        "errors": []
    }
    
    
    cluster_themes = list(shard_clusters.keys())
    search_query = " ".join(cluster_themes[:5])
    
    user_context_result = await ContextEnrichmentService.enrich_context(
        user_id=user_id,
        user_message=search_query,
        use_vector_search=True,
        vector_search_limit=10,
        vector_search_threshold=0.3,
        content_types=["crystal", "note", "conversation"],
        include_user_info=True,
        shard_params={
            "limit": 15,
            "dimensions": None,
            "min_confidence": "medium"
        }
    )
    
    user_info_formatted = ""
    vector_results = []
    shard_results = []
    
    if user_context_result and isinstance(user_context_result, dict):
        user_info_formatted = user_context_result.get("user_info_formatted", "")
        vector_results = user_context_result.get("vector_search_results", [])
        shard_results = user_context_result.get("shard_results", [])
        
        if not isinstance(vector_results, list):
            vector_results = []
        if not isinstance(shard_results, list):
            shard_results = []
    
    # Simplified approach - get existing crystals once for all clusters
    from app.convex_toolkit.api.crystal_convex import get_crystals
    from app.convex_toolkit.convex_response_handler import unwrap_convex_list
    from app.models.crystal_models import Crystal
    
    existing_crystals_response = await get_crystals(user_id, limit=50)
    existing_crystals_data = unwrap_convex_list(existing_crystals_response, context="existing_crystals")
    existing_crystals = [Crystal(**data) for data in existing_crystals_data]
    
    # Use same crystals for all clusters
    cluster_contexts = {cluster_name: existing_crystals for cluster_name in shard_clusters.keys()}
    
    formation_run_crystals_by_dimension = {}
    
    for cluster_name, cluster_shards in shard_clusters.items():
        try:
            existing_crystals_from_db = cluster_contexts.get(cluster_name, [])
            cluster_dimension = extract_dimension_from_cluster_name(cluster_name)
            dimension_formation_crystals = formation_run_crystals_by_dimension.get(cluster_dimension, [])
            all_context_crystals = existing_crystals_from_db + dimension_formation_crystals
            shard_context = extract_context_from_shards(cluster_shards)
            
            crystal_agent = create_crystal_agent(user_id)
            cluster_context = prepare_cluster_for_llm_with_context(
                cluster_shards, 
                cluster_name, 
                all_context_crystals,
                user_info_formatted,
                vector_results,
                shard_results
            )
            
            agent_response = crystal_agent.run(cluster_context)
            
            if agent_response:
                try:
                    extracted_crystal = extract_crystal_data_from_agent_response(agent_response)
                except Exception as e:
                    logger.error(f"[CRYSTAL SYNTHESIS] Failed to extract crystal for '{cluster_name}': {str(e)}")
                    continue
                
                crystal = create_crystal_from_response(user_id, cluster_name, cluster_shards, extracted_crystal)
                crystal.project_id = shard_context["project_id"]
                crystal.widget_id = shard_context["widget_id"]
                
                crystals.append(crystal)
                
                if cluster_dimension not in formation_run_crystals_by_dimension:
                    formation_run_crystals_by_dimension[cluster_dimension] = []
                formation_run_crystals_by_dimension[cluster_dimension].append(crystal)
            else:
                logger.warning(f"[CRYSTAL SYNTHESIS] LLM failed for cluster '{cluster_name}'")
                
        except Exception as e:
            logger.error(f"[CRYSTAL SYNTHESIS] Failed cluster '{cluster_name}': {str(e)}", exc_info=True)
    
    logger.info(f"[CRYSTAL SYNTHESIS] Complete: {len(crystals)} crystals generated")
    
    return crystals, {}

