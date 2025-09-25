from collections import defaultdict
from datetime import datetime

# Utility function to pre-filter shards for clustering
def pre_filter_shards_for_clustering(shards):
    viable_clusters = []
    
    # Filter 1: Minimum quality threshold (relaxed for better clustering)
    high_quality_shards = [
        s for s in shards 
        if (s.confidence_level in ['low', 'medium', 'high'] or s.confidence_level is None)
        and (s.emotional_weight in ['neutral', 'mild', 'strong'] or s.emotional_weight is None)
        and (s.exact_quote or s.what_it_reveals)  # Must have some content
    ]
    
    # Filter 2: Group by dimension + connects_to tags
    dimension_groups = defaultdict(list)
    for shard in high_quality_shards:
        dimension_groups[shard.dimension].append(shard)
    
    # Filter 3: Only keep groups with 2+ shards (reduced for broader clustering)
    return {k: v for k, v in dimension_groups.items() if len(v) >= 2}

def extract_shard_features(shard):
    return {
        # Categorical features (one-hot encoded)
        'dimension': shard.dimension,  # values, creativity, relationships, etc.
        'confidence_level': shard.confidence_level,  # low, medium, high
        'emotional_weight': shard.emotional_weight,  # neutral, mild, strong
        'linguistic_intensity': shard.linguistic_intensity,  # weak, moderate, strong
        'temporal_context': shard.temporal_context,  # always, when creating, etc.
        
        # Numerical features
        'recency_days': days_since_created(shard),
        'text_length': len(shard.exact_quote or ''),
        'connects_to_count': len(shard.connects_to or []),
        'contradicts_count': len(shard.contradicts or []),
        
        # Boolean features
        'has_quote': bool(shard.exact_quote),
        'has_situation_context': bool(shard.situation_context),
        'is_recent': shard.recency_weight == 'recent',
        'is_high_confidence': shard.confidence_level == 'high',
        'is_strong_emotion': shard.emotional_weight == 'strong',
    }
    
def days_since_created(shard):
    # Handle different field name conventions
    created_at = getattr(shard, 'created_at', None) or getattr(shard, 'createdAt', None)
    if created_at is None:
        return 0
    
    # Handle both timestamp and datetime objects
    if isinstance(created_at, (int, float)):
        from datetime import datetime
        
        # Handle different timestamp formats (seconds vs milliseconds vs microseconds)
        # If timestamp is very large, it's likely in milliseconds or microseconds
        if created_at > 1e12:  # Microseconds (e.g., JavaScript Date.now() * 1000)
            created_dt = datetime.fromtimestamp(created_at / 1e6)
        elif created_at > 1e10:  # Milliseconds (e.g., JavaScript Date.now())
            created_dt = datetime.fromtimestamp(created_at / 1e3)
        else:  # Seconds (normal Unix timestamp)
            created_dt = datetime.fromtimestamp(created_at)
    else:
        created_dt = created_at
    
    return (datetime.now() - created_dt).days