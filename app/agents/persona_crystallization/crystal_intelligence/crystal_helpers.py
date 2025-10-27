"""
Essential crystal helper functions for the Crystal model.

These functions are kept minimal and focused on the core functionality
needed by the Crystal model after the unified intelligence system migration.
"""

import re
from typing import List, Dict, Any, Optional
from app.models.crystal_models import Crystal


def extract_crystal_keywords(crystal: Crystal) -> List[str]:
    """
    Extract keywords from crystal for consolidation matching.
    
    Args:
        crystal: Crystal instance to extract keywords from
        
    Returns:
        List of keyword strings
    """
    # Combine name, description, and dimension for keyword extraction
    text = f"{crystal.name} {crystal.description} {crystal.dimension}".lower()
    
    # Simple keyword extraction - remove common words and extract meaningful terms
    common_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'can', 'this', 'that', 'these', 'those', 'i', 'you', 'he', 'she', 'it', 'we', 'they', 'me', 'him', 'her', 'us', 'them'}
    
    # Extract words (alphanumeric sequences)
    words = re.findall(r'\b[a-zA-Z]+\b', text)
    
    # Filter out common words and short words
    keywords = [word for word in words if word not in common_words and len(word) > 2]
    
    # Remove duplicates and return
    return list(set(keywords))


def merge_crystal_evidence(primary: Crystal, other: Crystal, llm_guidance: Optional[Dict[str, Any]] = None) -> Crystal:
    """
    Merge evidence from another crystal into the primary crystal.
    
    Args:
        primary: Primary crystal to merge into
        other: Other crystal to merge from
        llm_guidance: Optional LLM guidance for merging
        
    Returns:
        Merged crystal
    """
    # Create a copy of the primary crystal
    merged = primary.model_copy()
    
    # Merge shard IDs (combine and deduplicate)
    merged.shard_ids = list(set(primary.shard_ids + other.shard_ids))
    
    # Merge source IDs
    merged.source_ids = list(set(primary.source_ids + other.source_ids))
    
    # Update source count
    merged.source_count = len(merged.source_ids)
    
    # Boost confidence based on agreement (simple average for now)
    merged.confidence = min(1.0, (primary.confidence + other.confidence) / 2.0 + 0.1)
    
    # Update description if LLM provides guidance
    if llm_guidance and 'description' in llm_guidance:
        merged.description = llm_guidance['description']
    
    # Update timestamp
    import time
    merged.updated_at = time.time()
    
    return merged


def crystal_to_dict(crystal: Crystal) -> Dict[str, Any]:
    """
    Convert crystal to dict for Convex storage.
    
    Args:
        crystal: Crystal instance to convert
        
    Returns:
        Dictionary representation of the crystal
    """
    return crystal.model_dump(by_alias=True, exclude_none=True)


def create_crystal_from_dict(data: Dict[str, Any]) -> Crystal:
    """
    Create Crystal from Convex data dict.
    
    Args:
        data: Dictionary data from Convex
        
    Returns:
        Crystal instance
    """
    return Crystal.model_validate(data)
