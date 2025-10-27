"""
Shard Agent - Main interface for crystal shard extraction.

This module provides the core functionality for extracting psychological insights
from conversations and converting them into crystal shards.

Key workflow:
1. AI analyzes content and extracts semantic insights (CrystalShardAI)
2. System programmatically adds metadata fields
3. Complete shards are saved to database

🌟 DUAL-SPECIES EXTRACTION:
Now also extracts stardust candidates (project mentions) in the same LLM call.
- Shards: "Who You Are" (crystals - psychological insights)
- Stardust: "What You Do" (stars - concrete projects/goals)

This separation reduces AI processing load by ~46% while maintaining quality.
"""

import logging
from typing import List, Optional, Tuple, Dict, Any

from app.models.crystal_models import (
    SourceType,
    ExtractionMethod,
)
from app.models.shard_models import CrystalShard
from app.models.stardust_models import StardustCandidateAI

from .shard_agent_factory import create_shard_agent
from .field_utils import insert_programmatic_fields
from .parser_utils import extract_ai_shards_from_response
from .shard_storage import save_shards_and_collect_results
from app.agents.persona_crystallization.crystal_formation.shard_management_system import process_shard_with_management

logger = logging.getLogger(__name__)


async def save_stardust_candidates(
    user_id: str,
    candidates: List[StardustCandidateAI],
    source_ids: Optional[List[str]] = None,
    conversation_id: Optional[str] = None
) -> List[str]:
    """
    Save stardust candidates using EntityProcessor pattern.
    
    Uses the unified EntityProcessor for consolidation and storage.
    
    Args:
        user_id: User ID
        candidates: List of stardust candidates from LLM
        source_ids: Source content IDs
        conversation_id: Conversation ID if from chat
        
    Returns:
        List of created/updated stardust IDs
    """
    from app.agents.persona_crystallization.entities.processor import EntityProcessor
    from app.agents.persona_crystallization.entities.stardust_entity import StardustEntity
    from app.models.stardust_models import StardustCreate
    import uuid
    
    # Create EntityProcessor for stardust
    processor = EntityProcessor(entity_type="stardust")
    
    # Convert candidates to StardustEntity objects
    entity_candidates = []
    for candidate in candidates:
        try:
            # Create StardustCreate model from candidate
            stardust_create = StardustCreate(
                user_id=user_id,
                stardust_id=None,  # Will be set by Convex after creation
                name=f"{candidate.project_name} Project",
                description=candidate.description,
                confidence=candidate.confidence,
                source_shard_ids=[],  # Will be populated if needed
                keywords=candidate.keywords[:10],
                dimension=candidate.dimension,
                suggested_project_name=candidate.project_name,
                suggested_project_description=candidate.description,
                suggested_domain=candidate.domain,
                suggested_complexity=5,
                suggested_time_horizon=candidate.temporal_context,
                related_note_ids=list(source_ids) if source_ids else [],
                related_conversation_ids=[conversation_id] if conversation_id else [],
                shard_count=1,
                evidence_strength="weak"
            )
            
            # Convert to StardustEntity
            entity = StardustEntity.from_stardust_create(stardust_create)
            entity_candidates.append(entity)
            
        except Exception as e:
            logger.error(f"❌ [STARDUST] Error creating entity for candidate '{candidate.project_name}': {str(e)}", exc_info=True)
    
    if not entity_candidates:
        logger.warning("No valid stardust candidates to process")
        return []
    
    logger.info(f"🌟 [STARDUST] Processing {len(entity_candidates)} candidates using EntityProcessor")
    
    # Process all candidates through the unified pipeline
    result = await processor.process_batch(
        user_id=user_id,
        candidates=entity_candidates,
        check_consolidation=True,
        evolve_lifecycle=True
    )
    
    # Combine created and updated IDs
    all_ids = result["created_ids"] + result["updated_ids"]
    
    logger.info(
        f"✅ [STARDUST] Complete: {result['created_count']} created, {result['updated_count']} updated "
        f"({result['consolidation_rate']:.0%} consolidation rate)"
    )
    
    return all_ids


def extract_stardust_from_response(result: Any) -> List[StardustCandidateAI]:
    """
    Extract stardust candidates from dual-species agent response.
    
    Args:
        result: RunOutput object from agent.run()
        
    Returns:
        List of StardustCandidateAI objects (may be empty if none detected)
    """
    try:
        # Handle RunOutput object
        if hasattr(result, 'content'):
            content = result.content
        else:
            content = result
        
        # Extract stardust_candidates field (defaults to empty list if not present)
        if hasattr(content, 'stardust_candidates'):
            candidates = content.stardust_candidates or []
            if candidates:
                logger.info(f"🌟 [STARDUST EXTRACTION] Found {len(candidates)} project mentions")
            return candidates
        else:
            # Legacy response model (shards only) - no stardust
            return []
            
    except Exception as e:
        logger.warning(f"⚠️ [STARDUST EXTRACTION] Failed to extract stardust: {str(e)}")
        return []


async def process_content_to_shards(
    user_id: str, 
    content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.direct_quote,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None,
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    conversation_id: Optional[str] = None
) -> List[Tuple[str, CrystalShard]]:
    """
    Process content and extract multiple crystal shards.
    
    Workflow:
    1. AI analyzes content and extracts semantic insights
    2. System adds programmatic metadata fields
    3. Complete shards are saved to database
    
    Args:
        user_id: User identifier
        content: Text content to analyze
        source_type: Type of source (conversation, note, document)
        extraction_method: How shards were extracted
        source_ids: Optional source document IDs
        source: Optional source description
        project_id: Optional project context
        widget_id: Optional widget context
        conversation_id: Optional conversation context
        
    Returns:
        List of tuples containing (convex_id, complete_shard)
    """
    # Get AI-generated semantic content (with dual-species extraction)
    agent = await create_shard_agent(user_id, use_dual_species=True)
    response = agent.run(content)
    
    # Debug: Log the response to understand what the agent is returning
    logger.info(f"[SHARD_AGENT] 🔍 Agent response type: {type(response)}")
    if hasattr(response, 'content'):
        logger.info(f"[SHARD_AGENT] 🔍 Response content type: {type(response.content)}")
        if hasattr(response.content, 'shards'):
            logger.info(f"[SHARD_AGENT] 🔍 Shards in response: {len(response.content.shards) if response.content.shards else 0}")
        else:
            logger.info(f"[SHARD_AGENT] 🔍 Response content: {str(response.content)[:200]}...")
    else:
        logger.info(f"[SHARD_AGENT] 🔍 Response: {str(response)[:200]}...")
    
    # Extract both species from response
    ai_shards = extract_ai_shards_from_response(response)
    stardust_candidates = extract_stardust_from_response(response)
    
    logger.info(f"[SHARD_AGENT] 🔍 Extracted {len(ai_shards)} shards and {len(stardust_candidates)} stardust candidates")
    
    # Add programmatic fields to create complete shards
    complete_shards = []
    for ai_shard in ai_shards:
        # First, add basic programmatic fields
        shard_with_basic_fields = insert_programmatic_fields(
            ai_shard=ai_shard,
            user_id=user_id,
            source_type=source_type,
            extraction_method=extraction_method,
            source_ids=source_ids,
            source=source,
            project_id=project_id,
            widget_id=widget_id,
            conversation_id=conversation_id
        )
        
        # Validate that source IDs were properly set
        if not shard_with_basic_fields.source_ids and (source_ids or conversation_id):
            logger.warning(
                f"[SHARD_AGENT] ⚠️ CRITICAL: Shard created with empty source_ids but source data available! "
                f"source_ids: {source_ids}, conversation_id: {conversation_id}, source_type: {source_type}"
            )
            # Fix the issue by setting source_ids from available data
            if source_ids:
                shard_with_basic_fields.source_ids = source_ids
            elif conversation_id:
                shard_with_basic_fields.source_ids = [conversation_id]
        
        # Then, process with management system for advanced field management
        managed_shard = await process_shard_with_management(
            user_id=user_id,
            shard=shard_with_basic_fields,
            source_content=content,
            source_id=source_ids[0] if source_ids else None,
            source_type=source_type.value if hasattr(source_type, 'value') else str(source_type)
        )
        
        complete_shards.append(managed_shard)
    
    # Save shards and return results with Convex IDs
    shard_results = await save_shards_and_collect_results(user_id, complete_shards)
    
    # Save stardust candidates
    if stardust_candidates:
        logger.info(f"🌟 [STARDUST] Detected {len(stardust_candidates)} stardust candidates, saving...")
        await save_stardust_candidates(
            user_id=user_id,
            candidates=stardust_candidates,
            source_ids=source_ids,
            conversation_id=conversation_id
        )
    
    return shard_results


async def process_batch_to_shards(
    user_id: str, 
    batch_content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.pattern_synthesis,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None,
    project_id: Optional[str] = None,
    widget_id: Optional[str] = None,
    conversation_id: Optional[str] = None
) -> List[Tuple[str, CrystalShard]]:
    """
    Process batch content and extract multiple crystal shards.
    
    This is identical to process_content_to_shards but with different default
    extraction method for batch processing scenarios.
    
    Args:
        user_id: User identifier
        batch_content: Batch text content to analyze
        source_type: Type of source (conversation, note, document)
        extraction_method: How shards were extracted (defaults to pattern_synthesis)
        source_ids: Optional source document IDs
        source: Optional source description
        project_id: Optional project context
        widget_id: Optional widget context
        conversation_id: Optional conversation context
        
    Returns:
        List of tuples containing (convex_id, complete_shard)
    """
    return await process_content_to_shards(
        user_id=user_id,
        content=batch_content,
        source_type=source_type,
        extraction_method=extraction_method,
        source_ids=source_ids,
        source=source,
        project_id=project_id,
        widget_id=widget_id,
        conversation_id=conversation_id
    )
