"""
Shard Agent - Main interface for crystal shard extraction.

This module provides the core functionality for extracting psychological insights
from conversations and converting them into crystal shards.

Key workflow:
1. AI analyzes content and extracts semantic insights (CrystalShardAI)
2. System programmatically adds metadata fields
3. Complete shards are saved to database

This separation reduces AI processing load by ~46% while maintaining quality.
"""

from typing import List, Optional, Tuple

from app.models.crystal_models import (
    CrystalShard,
    SourceType,
    ExtractionMethod
)

from .shard_agent_factory import create_shard_agent
from .field_utils import insert_programmatic_fields
from .parser_utils import extract_ai_shards_from_response
from .storage_utils import save_shards_and_collect_results


async def process_content_to_shards(
    user_id: str, 
    content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.direct_quote,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None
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
        
    Returns:
        List of tuples containing (convex_id, complete_shard)
    """
    # Get AI-generated semantic content
    agent = await create_shard_agent(user_id)
    response = agent.run(content)
    ai_shards = extract_ai_shards_from_response(response)
    
    # Add programmatic fields to create complete shards
    complete_shards = [
        insert_programmatic_fields(
            ai_shard=ai_shard,
            user_id=user_id,
            source_type=source_type,
            extraction_method=extraction_method,
            source_ids=source_ids,
            source=source
        )
        for ai_shard in ai_shards
    ]
    
    # Save shards and return results with Convex IDs
    return await save_shards_and_collect_results(user_id, complete_shards)


async def process_batch_to_shards(
    user_id: str, 
    batch_content: str,
    source_type: SourceType = SourceType.conversation,
    extraction_method: ExtractionMethod = ExtractionMethod.pattern_synthesis,
    source_ids: Optional[List[str]] = None,
    source: Optional[str] = None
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
        
    Returns:
        List of tuples containing (convex_id, complete_shard)
    """
    return await process_content_to_shards(
        user_id=user_id,
        content=batch_content,
        source_type=source_type,
        extraction_method=extraction_method,
        source_ids=source_ids,
        source=source
    )
