""" 
Agent for extracting multiple crystal shards from a conversation.

This agent processes conversations and extracts multiple psychological insights
as crystal shards in a single pass, making it more efficient than processing
individual insights one at a time.
"""

import asyncio
import json
import time
from typing import List, Dict, Any, Optional
from datetime import datetime
from app.agents.agent_factory import create_agent
from app.convex_toolkit.api.crystal_convex import save_shard_response
from app.models.crystal_models import (
    CrystalShard, 
    CrystalShardCreate, 
    CrystalShardAI,
    ShardResponse, 
    ShardResponseAI,
    SourceType,
    ExtractionMethod,
    RecencyWeight
)
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona


def _calculate_recency_weight(creation_time: float) -> RecencyWeight:
    """
    Calculate recency weight based on how recent the content is.
    
    Args:
        creation_time: Unix timestamp when the content was created
        
    Returns:
        RecencyWeight enum value
    """
    current_time = time.time()
    days_since = (current_time - creation_time) / (24 * 60 * 60)  # Convert to days
    
    if days_since < 1:
        return RecencyWeight.recent
    elif days_since < 7:
        return RecencyWeight.moderate
    else:
        return RecencyWeight.old


def _insert_programmatic_fields(
    ai_shard: CrystalShardAI,
    user_id: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.direct_quote,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None
) -> CrystalShard:
    """
    Convert AI-generated shard to complete CrystalShard with programmatic fields.
    
    Args:
        ai_shard: AI-generated shard content
        user_id: User ID from auth context
        source_type: Type of source content (conversation, note, document)
        extraction_method: How the shard was extracted
        source_ids: Source document IDs
        source: Source description
        
    Returns:
        Complete CrystalShard with all fields populated
    """
    current_timestamp = datetime.now().timestamp()
    
    # Create complete shard with AI content + programmatic fields
    return CrystalShard(
        # === PROGRAMMATICALLY INSERTED FIELDS ===
        user_id=user_id,
        created_at=current_timestamp,
        updated_at=current_timestamp,
        extraction_timestamp=current_timestamp,
        extraction_method=extraction_method,
        source_type=source_type,
        source_ids=source_ids or [],
        source=source or f"{source_type.value}_source",
        recency_weight=_calculate_recency_weight(current_timestamp),
        reference_count=0.0,  # Start with no references
        last_referenced=None,  # Not referenced yet
        
        # === AI-GENERATED FIELDS (copied from AI model) ===
        exact_quote=ai_shard.exact_quote,
        what_it_reveals=ai_shard.what_it_reveals,
        why_significant=ai_shard.why_significant,
        situation_context=ai_shard.situation_context,
        dimension=ai_shard.dimension,
        confidence_level=ai_shard.confidence_level,
        emotional_weight=ai_shard.emotional_weight,
        linguistic_intensity=ai_shard.linguistic_intensity,
        specificity=ai_shard.specificity,
        temporal_context=ai_shard.temporal_context,
        connects_to=ai_shard.connects_to,
        contradicts=ai_shard.contradicts,
        reinforces=ai_shard.reinforces
    )


def _extract_ai_content_from_runoutput(result) -> List[CrystalShardAI]:
    """
    Extract CrystalShardAI objects from agent RunOutput result.
    
    Args:
        result: RunOutput object from agent.run()
        
    Returns:
        List of CrystalShardAI objects (AI-generated content only)
    """
    # Handle RunOutput object
    if hasattr(result, 'content'):
        content = result.content
    else:
        content = result
    
    # Handle different content types
    if isinstance(content, ShardResponseAI):
        # New structured response with AI shards field
        return content.shards
    elif isinstance(content, CrystalShardAI):
        return [content]
    elif isinstance(content, list):
        # Validate all items are CrystalShardAI objects
        shards = []
        for item in content:
            if isinstance(item, CrystalShardAI):
                shards.append(item)
            elif isinstance(item, dict):
                shards.append(CrystalShardAI(**item))
            else:
                raise ValueError(f"Unexpected item type in list: {type(item)}")
        return shards
    elif isinstance(content, dict):
        # Check if it's a ShardResponseAI dict with shards field
        if 'shards' in content:
            shard_data = content['shards']
            if isinstance(shard_data, list):
                return [CrystalShardAI(**item) for item in shard_data]
            else:
                raise ValueError(f"Expected 'shards' to be a list, got: {type(shard_data)}")
        else:
            # Single shard dict
            return [CrystalShardAI(**content)]
    elif isinstance(content, str):
        # Try to parse JSON
        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict) and 'shards' in parsed:
                # Structured response
                return [CrystalShardAI(**item) for item in parsed['shards']]
            elif isinstance(parsed, list):
                # Array of shards
                return [CrystalShardAI(**item) for item in parsed]
            else:
                # Single shard
                return [CrystalShardAI(**parsed)]
        except json.JSONDecodeError:
            raise ValueError(f"Could not parse JSON from string content: {content}")
    else:
        raise ValueError(f"Unexpected content type: {type(content)}")


def _extract_content_from_runoutput(result) -> List[CrystalShard]:
    """
    LEGACY: Extract CrystalShard objects from agent RunOutput result.
    
    This function is kept for backward compatibility with older agent responses.
    New implementations should use _extract_ai_content_from_runoutput() + _insert_programmatic_fields().
    """
    # Handle RunOutput object
    if hasattr(result, 'content'):
        content = result.content
    else:
        content = result
    
    # Handle different content types
    if isinstance(content, ShardResponse):
        # New structured response with shards field
        return content.shards
    elif isinstance(content, CrystalShard):
        return [content]
    elif isinstance(content, list):
        # Validate all items are CrystalShard objects
        shards = []
        for item in content:
            if isinstance(item, CrystalShard):
                shards.append(item)
            elif isinstance(item, dict):
                shards.append(CrystalShard(**item))
            else:
                raise ValueError(f"Unexpected item type in list: {type(item)}")
        return shards
    elif isinstance(content, dict):
        # Check if it's a ShardResponse dict with shards field
        if 'shards' in content:
            shard_data = content['shards']
            if isinstance(shard_data, list):
                return [CrystalShard(**item) for item in shard_data]
            else:
                raise ValueError(f"Expected 'shards' to be a list, got: {type(shard_data)}")
        else:
            # Single shard dict
            return [CrystalShard(**content)]
    elif isinstance(content, str):
        # Try to parse JSON
        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict) and 'shards' in parsed:
                # Structured response
                return [CrystalShard(**item) for item in parsed['shards']]
            elif isinstance(parsed, list):
                # Array of shards
                return [CrystalShard(**item) for item in parsed]
            else:
                # Single shard
                return [CrystalShard(**parsed)]
        except json.JSONDecodeError:
            raise ValueError(f"Could not parse JSON from string content: {content}")
    else:
        raise ValueError(f"Unexpected content type: {type(content)}")


async def create_shard_agent(user_id: str, user_info: str = None):
    """Create a shard agent for extracting AI-generated crystal shard content."""
    if user_info is None:
        user_info = await get_user_info_and_persona(user_id)
    
    return create_agent(
        user_id=user_id,
        user_info=user_info,
        agent_type="shard",
        response_model=ShardResponseAI,  # Use AI-only model
        parse_response=True
    )


async def process_content_to_shards(
    user_id: str, 
    content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.direct_quote,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None
) -> List[tuple[str, CrystalShard]]:
    """
    Process content and return multiple tuples of (convex_id, CrystalShard).
    
    New workflow:
    1. AI generates semantic content only (CrystalShardAI)
    2. Programmatically insert metadata fields
    3. Create complete CrystalShard objects
    4. Save to database
    """
    # Get AI-generated content
    shard_agent = await create_shard_agent(user_id)
    response = shard_agent.run(content)
    ai_shards = _extract_ai_content_from_runoutput(response)
    
    # Convert AI shards to complete shards with programmatic fields
    complete_shards = []
    for ai_shard in ai_shards:
        complete_shard = _insert_programmatic_fields(
            ai_shard=ai_shard,
            user_id=user_id,
            source_type=source_type,
            extraction_method=extraction_method,
            source_ids=source_ids,
            source=source
        )
        complete_shards.append(complete_shard)
    
    # Save all shards and collect results
    results = []
    for shard in complete_shards:
        response = await save_shard_response(user_id, shard)
        if not response.success:
            raise ValueError(f"Failed to save shard: {response.error}")
        # Collect the Convex ID and shard
        results.append((response.data, shard))
    
    if not results:
        raise ValueError("No shards extracted from agent response")
    
    return results


async def process_content_to_single_shard(user_id: str, content: str) -> tuple[str, CrystalShard]:
    """
    Legacy function: Process content and return the first shard only.
    
    This function is provided for backward compatibility.
    Use process_content_to_shards() for the new multi-shard behavior.
    """
    results = await process_content_to_shards(user_id, content)
    if not results:
        raise ValueError("No shards extracted from agent response")
    return results[0]  # Return just the first shard for backward compatibility


async def process_batch_to_shards(
    user_id: str, 
    batch_content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.pattern_synthesis,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None
) -> List[tuple[str, CrystalShard]]:
    """
    Process batch content and return multiple tuples of (convex_id, CrystalShard).
    
    Uses the new AI + programmatic field workflow.
    """
    # Get AI-generated content
    shard_agent = await create_shard_agent(user_id)
    response = shard_agent.run(batch_content)
    ai_shards = _extract_ai_content_from_runoutput(response)
    
    # Convert AI shards to complete shards with programmatic fields
    complete_shards = []
    for ai_shard in ai_shards:
        complete_shard = _insert_programmatic_fields(
            ai_shard=ai_shard,
            user_id=user_id,
            source_type=source_type,
            extraction_method=extraction_method,
            source_ids=source_ids,
            source=source
        )
        complete_shards.append(complete_shard)
    
    # Save all shards and collect results
    results = []
    for shard in complete_shards:
        response = await save_shard_response(user_id, shard)
        if not response.success:
            raise ValueError(f"Failed to save shard: {response.error}")
        # Collect the Convex ID and shard
        results.append((response.data, shard))
    
    return results


