"""
Formation Utilities - Clean helpers for layer input formatting and data extraction.

Keeps the executor focused on orchestration, not data wrangling.
"""

import logging
from typing import Dict, List, Any, Optional
import json

logger = logging.getLogger(__name__)


def format_shards_text(shards: List[Dict], limit: int = 50) -> str:
    """Format shards as numbered text blocks."""
    formatted = []
    for i, shard in enumerate(shards[:limit], 1):
        content = shard.get("content") or shard.get("text", "")
        shard_id = shard.get("_id", f"shard_{i}")
        formatted.append(f"[SHARD {i} - {shard_id}]\n{content}\n")
    return "\n".join(formatted)


def format_stardust_summary(stardust: List[Dict], limit: int = 10) -> str:
    """Format stardust as simple list."""
    if not stardust:
        return "No stardust available"
    
    formatted = []
    for i, star in enumerate(stardust[:limit], 1):
        title = star.get("title") or star.get("name", "Untitled")
        formatted.append(f"{i}. {title}")
    return "\n".join(formatted)


def extract_shard_metadata(shards: List[Dict]) -> List[Dict]:
    """Extract minimal metadata for traceability."""
    return [{
        "shard_id": s.get("_id"),
        "created_at": s.get("_creationTime") or s.get("createdAt"),
        "content_type": s.get("contentType") or s.get("sourceType"),
        "word_count": len((s.get("content") or "").split())
    } for s in shards]


def extract_stardust_metadata(stardust: List[Dict]) -> List[Dict]:
    """Extract minimal metadata for traceability."""
    return [{
        "stardust_id": s.get("_id"),
        "title": s.get("title") or s.get("name"),
        "created_at": s.get("_creationTime") or s.get("createdAt")
    } for s in stardust]


def model_to_dict(output: Any) -> Dict:
    """Safely convert Pydantic model to dict."""
    if not output:
        return {}
    if hasattr(output, 'model_dump'):
        return output.model_dump()
    if isinstance(output, dict):
        return output
    return {}


def build_layer_context(
    layer_number: int,
    shards: List[Dict],
    stardust: List[Dict],
    layer_outputs: Dict[int, Any]
) -> str:
    """
    Build context string for any layer intelligently.
    
    Each layer gets what it needs, nothing more.
    Failed previous layers are gracefully excluded.
    """
    
    if layer_number == 1:
        # Layer 1: Just the raw content
        return format_shards_text(shards)
    
    elif layer_number == 2:
        # Layer 2: Layer 1 output + reference to sources
        context_parts = []
        
        if 1 in layer_outputs:
            context_parts.append(f"LAYER 1 OUTPUT:\n{json.dumps(model_to_dict(layer_outputs[1]), indent=2)}")
        
        context_parts.append(f"\nALL SHARDS (for reference):\n{format_shards_text(shards)}")
        context_parts.append(f"\nSTARDUST CONTEXT:\n{format_stardust_summary(stardust)}")
        
        return "\n".join(context_parts)
    
    elif layer_number == 3:
        # Layer 3: Layers 1+2 + metadata
        context_parts = []
        
        for layer_num in [1, 2]:
            if layer_num in layer_outputs:
                context_parts.append(f"LAYER {layer_num} OUTPUT:\n{json.dumps(model_to_dict(layer_outputs[layer_num]), indent=2)}")
        
        context_parts.append(f"\nSHARD METADATA:\n{json.dumps(extract_shard_metadata(shards), indent=2)}")
        context_parts.append(f"\nSTARDUST METADATA:\n{json.dumps(extract_stardust_metadata(stardust), indent=2)}")
        
        return "\n".join(context_parts)
    
    elif layer_number == 4:
        # Layer 4: Complete field from all previous layers
        complete_field = {
            f"layer_{num}": model_to_dict(layer_outputs[num])
            for num in [1, 2, 3]
            if num in layer_outputs
        }
        
        return f"COMPLETE COGNITIVE FIELD:\n{json.dumps(complete_field, indent=2)}"
    
    return ""

