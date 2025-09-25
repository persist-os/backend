"""
Utilities for parsing AI agent responses into CrystalShardAI objects.

This module handles the parsing of various response formats from the AI agent
into structured CrystalShardAI objects.
"""

import json
from typing import List, Any

from app.models.crystal_models import CrystalShardAI, ShardResponseAI


def extract_ai_shards_from_response(result: Any) -> List[CrystalShardAI]:
    """
    Extract CrystalShardAI objects from agent RunOutput result.
    
    Args:
        result: RunOutput object from agent.run()
        
    Returns:
        List of CrystalShardAI objects (AI-generated content only)
        
    Raises:
        ValueError: If the response format is not recognized or parseable
    """
    # Handle RunOutput object
    if hasattr(result, 'content'):
        content = result.content
    else:
        content = result
    
    # Handle different content types
    if isinstance(content, ShardResponseAI):
        return content.shards
    elif isinstance(content, CrystalShardAI):
        return [content]
    elif isinstance(content, list):
        return _parse_shard_list(content)
    elif isinstance(content, dict):
        return _parse_shard_dict(content)
    elif isinstance(content, str):
        return _parse_shard_string(content)
    else:
        raise ValueError(f"Unexpected content type: {type(content)}")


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
    """Parse a dictionary that might contain shards."""
    if 'shards' in content:
        shard_data = content['shards']
        if isinstance(shard_data, list):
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
