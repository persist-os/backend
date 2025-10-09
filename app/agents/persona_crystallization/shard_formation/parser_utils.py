"""
Utilities for parsing AI agent responses into CrystalShardAI objects.

This module handles the parsing of various response formats from the AI agent
into structured CrystalShardAI objects.
"""

import json
import logging
from typing import List, Any

from app.models.crystal_models import CrystalShardAI, ShardResponseAI, DualSpeciesResponseAI

logger = logging.getLogger(__name__)

# Maximum shards per extraction (enforced programmatically)
MAX_SHARDS_PER_EXTRACTION = 10


def extract_ai_shards_from_response(result: Any) -> List[CrystalShardAI]:
    """
    Extract CrystalShardAI objects from agent RunOutput result.
    
    Args:
        result: RunOutput object from agent.run()
        
    Returns:
        List of CrystalShardAI objects (AI-generated content only, max 10)
        
    Raises:
        ValueError: If the response format is not recognized or parseable
    """
    # Handle RunOutput object
    if hasattr(result, 'content'):
        content = result.content
    else:
        content = result
    
    # Handle different content types
    shards = []
    if isinstance(content, DualSpeciesResponseAI):
        # New dual-species model (shards + stardust)
        shards = content.shards
        logger.debug(f"📦 [PARSER] Extracted {len(shards)} shards from DualSpeciesResponseAI")
    elif isinstance(content, ShardResponseAI):
        # Legacy shards-only model
        shards = content.shards
    elif isinstance(content, CrystalShardAI):
        shards = [content]
    elif isinstance(content, list):
        shards = _parse_shard_list(content)
    elif isinstance(content, dict):
        shards = _parse_shard_dict(content)
    elif isinstance(content, str):
        shards = _parse_shard_string(content)
    else:
        raise ValueError(f"Unexpected content type: {type(content)}")
    
    # Enforce hard limit on shard count to prevent JSON generation issues
    if len(shards) > MAX_SHARDS_PER_EXTRACTION:
        logger.warning(
            f"⚠️ Truncating shards from {len(shards)} to {MAX_SHARDS_PER_EXTRACTION} "
            f"to stay within safe extraction limits"
        )
        shards = shards[:MAX_SHARDS_PER_EXTRACTION]
    
    return shards


def _parse_shard_list(content: List[Any]) -> List[CrystalShardAI]:
    """Parse a list of shard objects."""
    shards = []
    for item in content:
        if isinstance(item, CrystalShardAI):
            shards.append(item)
        elif isinstance(item, dict):
            shards.append(CrystalShardAI(**item))
        else:
            raise ValueError(f"Unexpected item type in list: {type(item)}")
    return shards


def _parse_shard_dict(content: dict) -> List[CrystalShardAI]:
    """Parse a dictionary that might contain shards (handles both single and dual-species)."""
    if 'shards' in content:
        shard_data = content['shards']
        if isinstance(shard_data, list):
            # Could be dual-species format with both shards and stardust_candidates
            # or legacy format with just shards
            if 'stardust_candidates' in content:
                logger.debug(f"📦 [PARSER] Dict contains both shards and stardust (dual-species format)")
            return [CrystalShardAI(**item) for item in shard_data]
        else:
            raise ValueError(f"Expected 'shards' to be a list, got: {type(shard_data)}")
    else:
        # Single shard dict
        return [CrystalShardAI(**content)]


def _parse_shard_string(content: str) -> List[CrystalShardAI]:
    """Parse a JSON string containing shard data."""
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
    except json.JSONDecodeError as e:
        raise ValueError(f"Could not parse JSON from string content: {content}") from e
