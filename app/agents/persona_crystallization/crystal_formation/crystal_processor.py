"""
Crystal Processing Module

Handles crystal creation, validation, and storage operations.
Extracted from crystal_formation.py to improve modularity.
"""

import logging
import time
from typing import List, Dict, Tuple, Any, Optional
from collections import Counter

from app.models.crystal_models import Crystal, CrystalShard
# ID extraction helpers - no validation, Convex handles that
def safe_id_extract(obj):
    """Extract ID from object without validation"""
    if isinstance(obj, str):
        return obj
    if hasattr(obj, 'convex_id'):
        return obj.convex_id
    if hasattr(obj, '_id'):
        return obj._id
    if hasattr(obj, 'id'):
        return obj.id
    return None

def filter_valid_ids(ids, table_name=None):
    """Filter to non-empty IDs - Convex will validate them"""
    return [id_val for id_val in ids if id_val and isinstance(id_val, str) and id_val.strip()]

def extract_dimension_from_cluster_name(cluster_name: str) -> str:
    """
    Extract the primary dimension from a cluster name for proper crystal isolation.
    
    Cluster naming patterns:
    - 'creativity_broad_pattern' -> 'creativity'
    - 'learning_pattern_0' -> 'learning'
    - 'work_style_emergency_fallback_cluster' -> 'work_style'
    - 'decision_making_pattern_2' -> 'decision_making'
    
    Args:
        cluster_name: The cluster name to extract dimension from
        
    Returns:
        The primary dimension string
    """
    if not cluster_name:
        return "unknown"
    
    # Handle common patterns
    if "_broad_pattern" in cluster_name:
        return cluster_name.replace("_broad_pattern", "")
    elif "_pattern_" in cluster_name:
        return cluster_name.split("_pattern_")[0]
    elif "_emergency_fallback_cluster" in cluster_name:
        return cluster_name.replace("_emergency_fallback_cluster", "")
    elif "_fallback_cluster" in cluster_name:
        return cluster_name.replace("_fallback_cluster", "")
    
    # For other patterns, take the first part before any underscore + number
    parts = cluster_name.split("_")
    if len(parts) >= 2:
        # Check if last part is a number (like pattern_0, pattern_1)
        if parts[-1].isdigit():
            return "_".join(parts[:-1])
        else:
            return parts[0]
    
    return cluster_name

logger = logging.getLogger(__name__)


def extract_crystal_data_from_agent_response(run_output: Any) -> Crystal:
    """
    Safely extract Crystal data from RunOutput object returned by agent.run().
    
    Args:
        run_output: RunOutput object from crystal_agent.run()
        
    Returns:
        Crystal object with the extracted data
        
    Raises:
        ValueError: If the response format is not recognized or parseable
    """
    logger.debug(f"🔍 [CRYSTAL EXTRACTOR] Processing RunOutput type: {type(run_output)}")
    
    # Handle RunOutput object with content attribute (Agno v2.0 pattern)
    if hasattr(run_output, 'content'):
        content = run_output.content
        logger.debug(f"🔍 [CRYSTAL EXTRACTOR] Extracted content type: {type(content)}")
        
        # Handle CrystalListResponse wrapper
        if hasattr(content, 'crystals'):
            crystals_list = content.crystals
            if crystals_list and len(crystals_list) > 0:
                # Return the first crystal from the list
                crystal = crystals_list[0]
                logger.info(f"✅ [CRYSTAL EXTRACTOR] Extracted crystal from CrystalListResponse: '{crystal.name}'")
                return crystal
            else:
                raise ValueError("CrystalListResponse contains no crystals")
                
        # Handle direct Crystal object
        elif isinstance(content, Crystal):
            logger.info(f"✅ [CRYSTAL EXTRACTOR] Direct Crystal object: '{content.name}'")
            return content
            
        # Handle dictionary that needs to be converted to Crystal
        elif isinstance(content, dict):
            try:
                crystal = Crystal(**content)
                logger.info(f"✅ [CRYSTAL EXTRACTOR] Converted dict to Crystal: '{crystal.name}'")
                return crystal
            except Exception as e:
                raise ValueError(f"Failed to convert dict to Crystal: {e}")
                
        # Handle JSON string
        elif isinstance(content, str):
            try:
                import json
                parsed = json.loads(content)
                crystal = Crystal(**parsed)
                logger.info(f"✅ [CRYSTAL EXTRACTOR] Parsed JSON string to Crystal: '{crystal.name}'")
                return crystal
            except Exception as e:
                raise ValueError(f"Failed to parse JSON string to Crystal: {e}")
        else:
            raise ValueError(f"Unexpected content type in RunOutput: {type(content)}")
    
    # Handle direct Crystal object (fallback)
    elif isinstance(run_output, Crystal):
        logger.info(f"✅ [CRYSTAL EXTRACTOR] Direct Crystal object: '{run_output.name}'")
        return run_output
        
    # Handle dictionary (fallback)
    elif isinstance(run_output, dict):
        try:
            crystal = Crystal(**run_output)
            logger.info(f"✅ [CRYSTAL EXTRACTOR] Converted dict to Crystal: '{crystal.name}'")
            return crystal
        except Exception as e:
            raise ValueError(f"Failed to convert dict to Crystal: {e}")
    
    else:
        raise ValueError(f"Unrecognized agent response type: {type(run_output)}")


def extract_crystals_list_from_agent_response(run_output: Any) -> List[Crystal]:
    """
    Safely extract list of Crystal data from RunOutput object.
    
    Args:
        run_output: RunOutput object from crystal_agent.run()
        
    Returns:
        List of Crystal objects
        
    Raises:
        ValueError: If the response format is not recognized or parseable
    """
    logger.debug(f"🔍 [CRYSTALS LIST EXTRACTOR] Processing RunOutput type: {type(run_output)}")
    
    # Handle RunOutput object with content attribute
    if hasattr(run_output, 'content'):
        content = run_output.content
        
        # Handle CrystalListResponse wrapper
        if hasattr(content, 'crystals'):
            crystals_list = content.crystals
            logger.info(f"✅ [CRYSTALS LIST EXTRACTOR] Extracted {len(crystals_list)} crystals from CrystalListResponse")
            return crystals_list
            
        # Handle single Crystal object - wrap in list
        elif isinstance(content, Crystal):
            logger.info(f"✅ [CRYSTALS LIST EXTRACTOR] Single Crystal object wrapped in list: '{content.name}'")
            return [content]
            
        # Handle list of crystals directly
        elif isinstance(content, list):
            logger.info(f"✅ [CRYSTALS LIST EXTRACTOR] Direct list of {len(content)} crystals")
            return content
            
        else:
            # Try to extract single crystal and wrap in list
            crystal = extract_crystal_data_from_agent_response(run_output)
            return [crystal]
    
    # Fallback to single crystal extraction
    crystal = extract_crystal_data_from_agent_response(run_output)
    return [crystal]


async def save_crystal_with_embedding(
    user_id: str, 
    crystal: Crystal
) -> Tuple[bool, bool]:
    """
    Save crystal to database and generate embedding.
    
    **DEPRECATED**: This function is no longer used in the main formation flow.
    Use save_crystal_with_embedding_only() after saving via crystal_db_ops instead.
    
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
    from app.convex_toolkit.api.crystal_convex import save_crystal_response
    from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service
    from app.convex_toolkit.convex_response_handler import check_response_success, get_response_error
    
    crystal_saved = False
    embedding_generated = False
    
    try:
        # Step 1: Save crystal to Convex database
        save_response = await save_crystal_response(user_id, crystal)
        
        if check_response_success(save_response, context="crystal_save"):
            crystal_saved = True
            logger.info(f"✅ [CRYSTAL PROCESSOR] Crystal '{crystal.name}' saved successfully")
        else:
            error_msg = get_response_error(save_response, context="crystal_save")
            logger.error(f"❌ [CRYSTAL PROCESSOR] Failed to save crystal: {error_msg}")
            return False, False
            
    except Exception as e:
        logger.error(f"❌ [CRYSTAL PROCESSOR] Exception saving crystal '{crystal.name}': {str(e)}")
        return False, False
    
    try:
        # Step 2: Generate embedding for crystal (non-blocking)
        crystal_content = create_crystal_embedding_content(crystal)
        
        # Generate embedding using new embedding service with timeout protection
        try:
            request = EmbeddingRequest(
                text=crystal_content,
                content_id=crystal.convex_id or f"crystal_{crystal.name.lower().replace(' ', '_')}",
                content_type="crystal",
                user_id=user_id,
                title=crystal.name
            )
            
            # Add timeout protection for embedding generation
            import asyncio
            embedding_result = await asyncio.wait_for(
                embedding_service.generate_embedding(request),
                timeout=30.0  # 30 second timeout for embedding generation
            )
            
            if embedding_result and embedding_result.success:
                embedding_generated = True
                logger.info(f"✅ [CRYSTAL PROCESSOR] Embedding generated for crystal '{crystal.name}'")
            else:
                logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Failed to generate embedding for crystal '{crystal.name}': {embedding_result.error if embedding_result else 'No result'}")
                
        except asyncio.TimeoutError:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Embedding generation timed out for crystal '{crystal.name}' - continuing without embedding")
        except Exception as embedding_error:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Embedding service error for crystal '{crystal.name}': {str(embedding_error)} - continuing without embedding")
            
    except Exception as e:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Exception generating embedding for crystal '{crystal.name}': {str(e)}")
        # Non-blocking failure - crystal is still saved
    
    return crystal_saved, embedding_generated


async def save_crystal_with_embedding_only(
    user_id: str, 
    crystal: Crystal
) -> bool:
    """
    Generate embedding for an already-saved crystal.
    
    Used after a crystal has been saved via crystal_db_ops to generate its vector embedding
    for similarity search. This is the preferred approach in the formation flow to avoid
    duplicate crystal creation.
    
    Args:
        user_id: User identifier
        crystal: Crystal object that's already saved (must have convex_id)
        
    Returns:
        bool: True if embedding was generated successfully
    """
    from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service
    
    try:
        if not crystal.convex_id:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Cannot generate embedding - crystal '{crystal.name}' has no Convex ID")
            return False
        
        # Generate embedding for crystal content
        crystal_content = create_crystal_embedding_content(crystal)
        
        # Create embedding request
        request = EmbeddingRequest(
            text=crystal_content,
            content_id=crystal.convex_id,
            content_type="crystal",
            user_id=user_id,
            title=crystal.name
        )
        
        # Generate embedding with timeout protection
        import asyncio
        embedding_result = await asyncio.wait_for(
            embedding_service.generate_embedding(request),
            timeout=30.0
        )
        
        if embedding_result and embedding_result.success:
            logger.info(f"✅ [CRYSTAL PROCESSOR] Embedding generated for crystal '{crystal.name}'")
            return True
        else:
            logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Failed to generate embedding for crystal '{crystal.name}': {embedding_result.error if embedding_result else 'No result'}")
            return False
            
    except asyncio.TimeoutError:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Embedding generation timed out for crystal '{crystal.name}'")
        return False
    except Exception as e:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Exception generating embedding for crystal '{crystal.name}': {str(e)}")
        return False


def create_crystal_embedding_content(crystal: Crystal) -> str:
    """Create content string for crystal embedding generation."""
    return f"""
    {crystal.name}
    
    {crystal.description}
    
    Core Insight: {crystal.core_insight}
    
    Analysis: {crystal.detailed_analysis}
    
    Behavioral Implications: {' | '.join(crystal.behavioral_implications or [])}
    """.strip()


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
        ValueError: If crystal name is invalid or shards missing IDs
    """
    current_time = time.time()
    
    # Validate crystal name first
    crystal_name = llm_response.name
    if not crystal_name or not crystal_name.strip():
        error_msg = f"❌ INVALID CRYSTAL: Crystal name is invalid ('{crystal_name}') for cluster '{cluster_name}'"
        logger.error(error_msg)
        raise ValueError(f"Invalid crystal name: '{crystal_name}'. Crystal names cannot be None, empty, or whitespace-only.")
    
    # Extract shard IDs using the centralized ID validation utility
    extracted_ids = [safe_id_extract(shard) for shard in cluster_shards]
    shard_ids = filter_valid_ids(extracted_ids, "crystal_shards")
    
    # Check for failed extractions
    failed_count = len(cluster_shards) - len(shard_ids)
    if failed_count > 0:
        error_msg = f"❌ CRITICAL: {failed_count} shard(s) missing valid Convex IDs"
        logger.error(error_msg)
        raise ValueError(f"Shards missing proper Convex IDs. Failed shards: {failed_count}/{len(cluster_shards)}")
    
    logger.info(f"✅ Successfully extracted {len(shard_ids)} shard IDs from {len(cluster_shards)} shards")
    
    # Check if all shards are from chatgpt_import and tag crystal accordingly
    crystal_tags = llm_response.tags or []
    if cluster_shards:
        shard_sources = {shard.source for shard in cluster_shards if hasattr(shard, 'source')}
        if shard_sources == {"chatgpt_import"}:
            # All shards from ChatGPT import - tag crystal for easy cleanup
            if "chatgpt_import" not in crystal_tags:
                crystal_tags.append("chatgpt_import")
            logger.info(f"🏷️ Crystal tagged with 'chatgpt_import' (all {len(cluster_shards)} shards from import)")
    
    # Create crystal with LLM content + metadata
    crystal = Crystal(
        user_id=user_id,
        crystal_id="",  # Will be set when saved to database
        
        # LLM-generated core content
        name=crystal_name.strip(),
        crystal_type=llm_response.crystal_type,
        dimension=llm_response.dimension,
        description=llm_response.description,
        core_insight=llm_response.core_insight,
        detailed_analysis=llm_response.detailed_analysis,
        
        # Supporting evidence
        shardIds=shard_ids,
        supporting_quotes=llm_response.supporting_quotes or [],
        
        # Confidence and reliability
        confidence_score=llm_response.confidence_score,
        evidence_strength=llm_response.evidence_strength,
        consistency_rating=llm_response.consistency_rating,
        
        # Pattern metadata
        secondary_dimensions=llm_response.secondary_dimensions or [],
        tags=crystal_tags,  # Use tags with potential chatgpt_import tag added
        behavioral_implications=llm_response.behavioral_implications or [],
        interaction_guidance=llm_response.interaction_guidance or [],
        
        # Contradictions and nuance
        contradicting_shards=llm_response.contradicting_shards or [],
        contradiction_analysis=llm_response.contradiction_analysis or "",
        
        # Cross-crystal relationships
        related_crystals=llm_response.related_crystals or [],
        conflicting_crystals=llm_response.conflicting_crystals or [],
        
        # Programmatic metadata
        observation_count=len(cluster_shards),
        time_span_days=calculate_time_span_days(cluster_shards),
        created_at=current_time,
        updated_at=current_time,
        last_evolution=current_time,
        
        # Evolution tracking
        evolution_history=[],
        stability_trend=llm_response.stability_trend or "stable",
        
        # Usage metadata
        usage_count=0,
        usage_frequency=0.0,
        last_used=None,
        review_priority=llm_response.review_priority or "medium",
        
        # 🌱 Project seed specific fields (only populated for project_seed crystal_type)
        suggested_project_name=llm_response.suggested_project_name if hasattr(llm_response, 'suggested_project_name') else None,
        suggested_project_description=llm_response.suggested_project_description if hasattr(llm_response, 'suggested_project_description') else None,
        suggested_domain=llm_response.suggested_domain if hasattr(llm_response, 'suggested_domain') else None,
        suggested_complexity=llm_response.suggested_complexity if hasattr(llm_response, 'suggested_complexity') else None,
        suggested_time_horizon=llm_response.suggested_time_horizon if hasattr(llm_response, 'suggested_time_horizon') else None,
        related_note_ids=llm_response.related_note_ids if hasattr(llm_response, 'related_note_ids') else [],
        related_conversation_ids=llm_response.related_conversation_ids if hasattr(llm_response, 'related_conversation_ids') else [],
        auto_promoted=False,  # Not yet promoted
        promoted_to_project_id=None,  # Will be set when promoted
        confidence_at_promotion=None  # Will be set when promoted
    )
    
    return crystal


def calculate_time_span_days(shards: List[CrystalShard]) -> int:
    """
    Calculate the time span in days covered by the shards.
    
    Args:
        shards: List of crystal shards
        
    Returns:
        Number of days spanned by the shards
    """
    if not shards:
        return 0
    
    timestamps = []
    for shard in shards:
        if hasattr(shard, 'created_at') and shard.created_at:
            timestamps.append(shard.created_at)
        elif hasattr(shard, 'extraction_timestamp') and shard.extraction_timestamp:
            timestamps.append(shard.extraction_timestamp)
    
    if len(timestamps) < 2:
        return 0
    
    min_time = min(timestamps)
    max_time = max(timestamps)
    return int((max_time - min_time) / 86400)  # Convert seconds to days


def validate_crystal_completeness(crystal: Crystal) -> Tuple[bool, List[str]]:
    """
    Validate that a crystal has all required fields for storage.
    
    Returns:
        Tuple of (is_valid, list_of_missing_fields)
    """
    missing_fields = []
    
    # Check required fields
    if not crystal.name or not crystal.name.strip():
        missing_fields.append("name")
    
    if not crystal.core_insight:
        missing_fields.append("core_insight")
    
    if not crystal.dimension:
        missing_fields.append("dimension")
    
    if not crystal.shardIds:
        missing_fields.append("shardIds")
    
    if not crystal.user_id:
        missing_fields.append("user_id")
    
    return len(missing_fields) == 0, missing_fields


def extract_context_from_shards(shards: List[CrystalShard]) -> Dict[str, Optional[str]]:
    """
    Extract project/widget context from shards using majority/consensus.
    
    Args:
        shards: List of CrystalShard objects
        
    Returns:
        Dict with project_id and widget_id (or None if no consensus)
    """
    if not shards:
        return {"project_id": None, "widget_id": None}
    
    # Collect all context values
    project_ids = [s.project_id for s in shards if hasattr(s, 'project_id') and s.project_id]
    widget_ids = [s.widget_id for s in shards if hasattr(s, 'widget_id') and s.widget_id]
    
    # Use most common context (or None if no consensus)
    most_common_project = Counter(project_ids).most_common(1)[0][0] if project_ids else None
    most_common_widget = Counter(widget_ids).most_common(1)[0][0] if widget_ids else None
    
    return {
        "project_id": most_common_project,
        "widget_id": most_common_widget
    }


async def form_crystals_from_clusters(
    user_id: str, 
    shard_clusters: Dict[str, List[CrystalShard]]
) -> Tuple[List[Crystal], Dict[str, Any]]:
    """
    Transform clustered shards into crystals using LLM analysis.
    Moved from crystal_formation.py to reduce file length.
    """
    logger.info(f"🔮 [CRYSTAL PROCESSOR] Starting form_crystals_from_clusters for user {user_id}")
    logger.info(f"🔮 [CRYSTAL PROCESSOR] Attempting to import crystal_agent")
    try:
        from .crystal_agent import create_crystal_agent
        logger.info(f"🔮 [CRYSTAL PROCESSOR] Successfully imported crystal_agent")
    except ImportError as e:
        logger.error(f"🔮 [CRYSTAL PROCESSOR] Failed to import crystal_agent: {e}")
        raise
    
    logger.info(f"🔮 [CRYSTAL PROCESSOR] Attempting to import BatchOperationsManager")
    try:
        from app.convex_toolkit.api.batch_operations import BatchOperationsManager
        logger.info(f"🔮 [CRYSTAL PROCESSOR] Successfully imported BatchOperationsManager")
    except ImportError as e:
        logger.error(f"🔮 [CRYSTAL PROCESSOR] Failed to import BatchOperationsManager: {e}")
        raise
    
    crystals = []
    stats = {
        "raw_crystals_generated": 0,  # Changed from crystals_created - these are raw, unsaved
        "crystals_failed": 0,
        "errors": []
    }
    
    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Processing {len(shard_clusters)} clusters")
    
    # Get user context enrichment for crystal formation
    from app.agents.shared.context_enrichment_service import ContextEnrichmentService
    
    logger.info(f"🔮 [CRYSTAL PROCESSOR] Fetching user context for {user_id}")
    
    # Build a search query from all cluster names and themes
    cluster_themes = list(shard_clusters.keys())
    search_query = " ".join(cluster_themes[:5])  # Use first 5 cluster names as search query
    logger.info(f"🔍 [CRYSTAL PROCESSOR] Context search query length: {len(search_query)} chars")
    
    # Get rich context: vector search + shard search for maximum context
    user_context_result = await ContextEnrichmentService.enrich_context(
        user_id=user_id,
        user_message=search_query,  # Search for content related to cluster themes
        use_vector_search=True,  # Enable vector search to find similar existing content
        vector_search_limit=10,  # Get up to 10 relevant items
        vector_search_threshold=0.3,  # Lower threshold for broader context
        content_types=["crystal", "note", "conversation"],  # Search across all content types
        include_user_info=True,
        shard_params={
            "limit": 15,  # Get up to 15 related shards
            "dimensions": None,  # All dimensions
            "min_confidence": "medium"  # Medium+ confidence shards
        }
    )
    
    # Safely extract results with None checks
    user_info_formatted = ""
    vector_results = []
    shard_results = []
    
    if user_context_result and isinstance(user_context_result, dict):
        user_info_formatted = user_context_result.get("user_info_formatted", "")
        vector_results = user_context_result.get("vector_search_results", [])
        shard_results = user_context_result.get("shard_results", [])
        
        # Ensure results are lists
        if not isinstance(vector_results, list):
            vector_results = []
        if not isinstance(shard_results, list):
            shard_results = []
    else:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] Invalid enrichment result type: {type(user_context_result)}")
    
    if user_info_formatted:
        logger.info(f"✅ [CRYSTAL PROCESSOR] User context fetched successfully for {user_id}")
    else:
        logger.warning(f"⚠️ [CRYSTAL PROCESSOR] No user context available for {user_id}")
    
    if vector_results:
        logger.info(f"🔍 [CRYSTAL PROCESSOR] Found {len(vector_results)} similar items via vector search")
    else:
        logger.info(f"🔍 [CRYSTAL PROCESSOR] No similar content found via vector search")
    
    if shard_results:
        logger.info(f"💎 [CRYSTAL PROCESSOR] Found {len(shard_results)} related shards for context")
    else:
        logger.info(f"💎 [CRYSTAL PROCESSOR] No related shards found")
    
    # Get existing crystals for context
    batch_manager = BatchOperationsManager(user_id)
    cluster_contexts = await batch_manager.optimize_crystal_formation_context(shard_clusters)
    
    # PRODUCTION FIX: Track crystals created in THIS formation run PER DIMENSION
    # This prevents context pollution across different dimensions
    formation_run_crystals_by_dimension = {}
    
    # Process each cluster
    for cluster_name, cluster_shards in shard_clusters.items():
        try:
            # Get context for this specific cluster (existing crystals from DB)
            existing_crystals_from_db = cluster_contexts.get(cluster_name, [])
            
            # Extract dimension from cluster name for proper isolation
            cluster_dimension = extract_dimension_from_cluster_name(cluster_name)
            
            # Get formation run crystals ONLY for this dimension
            dimension_formation_crystals = formation_run_crystals_by_dimension.get(cluster_dimension, [])
            
            # CRITICAL: Combine DB crystals + crystals created in THIS run for SAME DIMENSION ONLY
            # This prevents LLM from creating duplicates while avoiding context pollution
            all_context_crystals = existing_crystals_from_db + dimension_formation_crystals
            
            logger.info(f"🔮 [CRYSTAL PROCESSOR] Cluster '{cluster_name}' (dimension: '{cluster_dimension}'): {len(existing_crystals_from_db)} DB crystals + {len(dimension_formation_crystals)} formation run crystals")
            
            # Extract project/widget context from source shards
            shard_context = extract_context_from_shards(cluster_shards)
            if shard_context["project_id"] or shard_context["widget_id"]:
                logger.info(f"🏷️ [CRYSTAL PROCESSOR] Cluster '{cluster_name}' context: {shard_context}")
            
            # Create crystal from cluster
            crystal_agent = create_crystal_agent(user_id)
            cluster_context = prepare_cluster_for_llm_with_context(
                cluster_shards, 
                cluster_name, 
                all_context_crystals,
                user_info_formatted,  # Pass user context to LLM
                vector_results,  # Pass vector search results for broader context
                shard_results  # Pass related shards for granular context
            )
            
            # Get LLM response (RunOutput object)
            agent_response = crystal_agent.run(cluster_context)
            
            if agent_response:
                # Extract Crystal object from RunOutput
                try:
                    extracted_crystal = extract_crystal_data_from_agent_response(agent_response)
                    logger.info(f"✅ [CRYSTAL PROCESSOR] Successfully extracted crystal '{extracted_crystal.name}' from agent response")
                except Exception as e:
                    logger.error(f"❌ [CRYSTAL PROCESSOR] Failed to extract crystal from agent response for cluster '{cluster_name}': {str(e)}")
                    stats["crystals_failed"] += 1
                    stats["errors"].append(f"Failed to extract crystal data for cluster '{cluster_name}': {str(e)}")
                    continue
                
                # Create complete crystal object (RAW - not saved yet)
                # The management system will handle deduplication and saving
                crystal = create_crystal_from_response(user_id, cluster_name, cluster_shards, extracted_crystal)
                
                # Inherit project/widget context from source shards
                crystal.project_id = shard_context["project_id"]
                crystal.widget_id = shard_context["widget_id"]
                
                # 🌱 LOG PROJECT SEED DETECTION
                if crystal.crystal_type == "project_seed":
                    logger.info(f"🌱 [SEED DETECTION] PROJECT SEED DETECTED!")
                    logger.info(f"   • Name: '{crystal.name}'")
                    logger.info(f"   • Confidence: {crystal.confidence_score}")
                    logger.info(f"   • Suggested Project: {crystal.suggested_project_name}")
                    logger.info(f"   • Domain: {crystal.suggested_domain}")
                    logger.info(f"   • Time Horizon: {crystal.suggested_time_horizon}")
                    logger.info(f"   • Complexity: {crystal.suggested_complexity}")
                    logger.info(f"   • Cluster: '{cluster_name}' ({len(cluster_shards)} shards)")
                else:
                    logger.debug(f"📊 [CRYSTAL TYPE] Persona crystal: '{crystal.name}' (type={crystal.crystal_type or 'standard'})")
                
                # Add to crystals list for management system processing
                crystals.append(crystal)
                stats["raw_crystals_generated"] += 1
                
                # PRODUCTION FIX: Add to formation run crystals for THIS DIMENSION ONLY
                # This prevents context pollution across different dimensions
                if cluster_dimension not in formation_run_crystals_by_dimension:
                    formation_run_crystals_by_dimension[cluster_dimension] = []
                formation_run_crystals_by_dimension[cluster_dimension].append(crystal)
                
                logger.info(f"✅ [CRYSTAL PROCESSOR] Created RAW crystal '{crystal.name}' (will be shown to subsequent LLM calls)")
            else:
                stats["crystals_failed"] += 1
                stats["errors"].append(f"LLM failed to generate crystal for cluster '{cluster_name}'")
                
        except Exception as e:
            logger.error(f"❌ [CRYSTAL SYNTHESIS] Failed to process cluster '{cluster_name}': {str(e)}")
            stats["crystals_failed"] += 1
            stats["errors"].append(f"Cluster '{cluster_name}' error: {str(e)}")
    
    # 🌱 LOG SEED DETECTION SUMMARY
    project_seeds = [c for c in crystals if c.crystal_type == "project_seed"]
    persona_crystals = [c for c in crystals if c.crystal_type != "project_seed"]
    
    logger.info(f"🔮 [CRYSTAL SYNTHESIS] Complete: {len(crystals)} total crystals created")
    logger.info(f"   • Project Seeds: {len(project_seeds)}")
    logger.info(f"   • Persona Crystals: {len(persona_crystals)}")
    
    if len(project_seeds) > 0:
        logger.info(f"🌱 [SEED DETECTION] Seeds detected:")
        for seed in project_seeds:
            logger.info(f"      - '{seed.name}' (suggested project: {seed.suggested_project_name})")
    else:
        logger.info(f"🌱 [SEED DETECTION] No project seeds detected in this formation run")
    
    return crystals, stats


def prepare_cluster_for_llm_with_context(
    cluster_shards: List[CrystalShard], 
    cluster_name: str,
    existing_crystals: List[Crystal],
    user_info_formatted: str = "",
    vector_search_results: List[Dict[str, Any]] = None,
    shard_search_results: List[Dict[str, Any]] = None
) -> str:
    """
    Prepare cluster context for LLM crystal synthesis.
    
    Args:
        cluster_shards: Shards in this cluster
        cluster_name: Name of the cluster
        existing_crystals: Existing crystals for context
        user_info_formatted: Formatted user information (name, preferences, etc.)
        vector_search_results: Similar content from vector search (crystals, notes, conversations)
        shard_search_results: Related shards from Convex search (additional context shards)
        
    Returns:
        Formatted context string for LLM
    """
    # Start with user context if available
    context_parts = []
    
    if user_info_formatted:
        context_parts.append("=== USER CONTEXT ===")
        context_parts.append(user_info_formatted)
        context_parts.append("")  # Empty line for spacing
    
    # Add vector search results for broader context (no truncation)
    if vector_search_results:
        from app.agents.shared.context_enrichment_service import ContextEnrichmentService
        vector_context = ContextEnrichmentService.format_vector_search_context(
            vector_search_results
            # No limits - uses generous defaults (all items, 10k chars/item)
        )
        if vector_context:
            context_parts.append(vector_context)
            context_parts.append("")  # Empty line for spacing
    
    # Add related shards for additional granular context (no truncation)
    if shard_search_results:
        from app.agents.shared.context_enrichment_service import ContextEnrichmentService
        shard_context = ContextEnrichmentService.format_shard_context(
            shard_search_results
            # No limits - uses generous defaults (all items, 8k chars/item)
        )
        if shard_context:
            context_parts.append(shard_context)
            context_parts.append("")  # Empty line for spacing
    
    # Base context about the cluster
    base_context = f"""
You are analyzing a cluster named '{cluster_name}' containing {len(cluster_shards)} related shards.

Your task is to synthesize these shards into a cohesive crystal that represents a meaningful pattern in this person's personality or behavior.

CLUSTER SHARDS:
"""
    context_parts.append(base_context)
    
    # Add each shard's content
    shards_content = []
    for i, shard in enumerate(cluster_shards, 1):
        quote = getattr(shard, 'exact_quote', 'No quote available')
        reveals = getattr(shard, 'what_it_reveals', 'No analysis available')
        context = getattr(shard, 'situation_context', 'No context available')
        
        shards_content.append(f"""
Shard {i}:
- Quote: "{quote}"
- What it reveals: {reveals}
- Context: {context}
""")
    
    context_parts.extend(shards_content)
    
    # Add existing crystals context if available
    if existing_crystals:
        # Separate crystals: DB crystals vs crystals created in THIS formation run
        db_crystals = [c for c in existing_crystals if hasattr(c, 'convex_id') and c.convex_id]
        formation_crystals = [c for c in existing_crystals if not (hasattr(c, 'convex_id') and c.convex_id)]
        
        existing_context = "\n\n⚠️ CRITICAL: AVOID CREATING DUPLICATES\n"
        
        if formation_crystals:
            existing_context += f"""
🚨 CRYSTALS JUST CREATED IN THIS SESSION ({len(formation_crystals)}):
You JUST created these crystals moments ago. DO NOT create similar ones!

"""
            for crystal in formation_crystals[:5]:
                existing_context += f"""- "{crystal.name}" ({crystal.dimension}): {crystal.core_insight[:100] if crystal.core_insight else 'N/A'}
"""
            
            existing_context += "\n⚠️ If your new cluster is similar to ANY of the above, SKIP IT or recommend UPDATE.\n"
        
        if db_crystals:
            existing_context += f"""
📊 EXISTING CRYSTALS FROM DATABASE ({len(db_crystals)}):
These already exist in the database. Consider:
1. Is this cluster truly DIFFERENT from the above crystals?
2. Or is it just more EVIDENCE for an existing pattern?

Existing: {', '.join([c.name for c in db_crystals[:5]])}
"""
        
        existing_context += """
IMPORTANT: You are creating new Crystal objects, but use 'contradiction_analysis' field to note if this should UPDATE an existing crystal or is genuinely NEW.
"""
        context_parts.append(existing_context)
    
    return "\n".join(context_parts)
