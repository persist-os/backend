# Stardust Detection System

**Intelligent, metadata-driven project detection from shard patterns.**

## Overview

The Stardust Detection System identifies potential projects ("stardust") from user shards using intelligent analysis of AI-extracted metadata. Zero additional LLM costs.

## Components

### 1. Stardust Intelligence Engine (`stardust_intelligence.py`)
Core intelligence layer for batch detection.

**Features:**
- Multi-signal composite scoring (8 metadata dimensions)
- Temporal momentum analysis (detecting acceleration)
- Graph relationship analysis
- Crystal-informed domain detection
- Quality-weighted keyword extraction

**Usage:**

```python
from app.agents.persona_crystallization.stardust.stardust_intelligence import stardust_intelligence

# Detect stardust from shard clusters
stardust_candidates = await stardust_intelligence.detect_intelligent_stardust(
    shard_clusters=clusters,  # Dict[str, List[CrystalShard]]
    user_id="user_123",
    user_crystals=crystals  # Optional: for personality-informed detection
)
```

### 2. Stardust Detector (`stardust_detector.py`)
Main interface for batch detection during crystal formation.

**Usage:**
```python
from app.agents.stardust_system.stardust_detector import stardust_detector

# Option A: Intelligent detection (default, recommended)
stardust = await stardust_detector.detect_stardust_from_clusters(
    shard_clusters=clusters,
    user_id="user_123",
    user_crystals=crystals,  # Optional
    use_intelligent_detection=True  # Default
)

# Option B: Legacy keyword-based detection (fallback)
stardust = await stardust_detector.detect_stardust_from_clusters(
    shard_clusters=clusters,
    user_id="user_123",
    use_intelligent_detection=False  # Use old system
)
```

### 3. Stardust Stream Detector (`stardust_stream_detector.py`)
Real-time detection on individual shards as they're created.

**Usage:**
```python
from app.agents.stardust_system.stardust_stream_detector import stardust_stream_detector

# Detect from newly created shards
embryonic_stardust = await stardust_stream_detector.detect_from_shards(
    shards=[shard1, shard2, ...],
    user_id="user_123"
)
```

## How It Works

### Multi-Signal Scoring

Each shard cluster is scored across 8 dimensions:

1. **Specificity (20%)**: How concrete are the plans?
   - `very_specific` → 1.0 (detailed project plans)
   - `specific` → 0.6 (clear but not detailed)
   - `vague` → 0.2 (abstract ideas)

2. **Emotional Weight (15%)**: How much do they care?
   - `strong` → 1.0 (passionate)
   - `mild` → 0.5 (interested)
   - `neutral` → 0.2 (just informational)

3. **Linguistic Intensity (10%)**: Strength of language?
   - `strong` → 1.0 (committed)
   - `moderate` → 0.6 (planning)
   - `weak` → 0.3 (maybe thinking about it)

4. **Confidence Level (10%)**: How confident is the AI?
   - `high` → 1.0 (reliable extraction)
   - `medium` → 0.6 (decent extraction)
   - `low` → 0.3 (uncertain)

5. **Temporal Momentum (15%)**: Is interest accelerating?
   - Compares first half vs second half time intervals
   - Shorter intervals = more frequent mentions = growing interest

6. **Graph Density (15%)**: How connected are the shards?
   - Uses `connects_to`, `reinforces`, `contradicts` fields
   - Dense relationships = coherent topic cluster

7. **Keyword Coherence (10%)**: Are same concepts repeated?
   - High repetition of top keywords = focused topic

8. **Source Diversity (5%)**: Multiple sources?
   - Cross-validation from different notes/conversations

**Composite Score:**
```
score = (specificity * 0.20) + (emotional * 0.15) + (intensity * 0.10) + 
        (confidence * 0.10) + (momentum * 0.15) + (graph * 0.15) +
        (coherence * 0.10) + (diversity * 0.05)
```

**Threshold:** Score ≥ 0.5 → Detect as stardust

### Metadata-Driven vs Keyword-Based

**OLD (Keyword-based):**
```python
has_action = "build" in text or "create" in text or "make" in text
has_time = "week" in text or "month" in text or "soon" in text
has_domain = "guitar" in text or "app" in text or "business" in text

if has_action and has_time and has_domain:
    return True  # Brittle!
```

**NEW (Metadata-driven):**
```python
score = 0.0

# Use AI-extracted metadata
if shard.specificity == "very_specific":
    score += 0.4  # Concrete plans
if shard.emotional_weight == "strong":
    score += 0.2  # Passion
if shard.confidence_level == "high":
    score += 0.15  # Reliable

# Keywords are optional hints, not requirements
if has_action_hint and has_time_hint:
    score += 0.15  # Bonus

return score >= 0.6  # Nuanced!
```

## Output Format

```python
{
    "stardustId": "stardust_abc123def456",
    "name": "Guitar Practice Project",
    "description": "Building a practice tracking system...",
    "confidence": 0.78,  # Metadata-based
    "sourceShardIds": ["shard_1", "shard_2", ...],
    "keywords": ["guitar", "practice", "track", ...],
    "dimension": "creativity",
    "suggestedProjectName": "Guitar Practice Project",
    "suggestedProjectDescription": "...",
    "suggestedDomain": "creative",
    "suggestedComplexity": 7,  # 0-10 scale
    "suggestedTimeHorizon": "project",  # sprint|project|journey|lifestyle
    "relatedNoteIds": [...],
    "relatedConversationIds": [...],
    "shardCount": 5,
    "evidenceStrength": "moderate",  # weak|moderate|strong
    "compositeScore": 0.78  # NEW: Transparency
}
```

## Crystal-Informed Detection

Optionally pass user's personality crystals to boost relevant domains:

```python
# User has crystals:
# - "Loves building technical side projects"
# - "Prefers creative problem-solving"

stardust = await stardust_intelligence.detect_intelligent_stardust(
    shard_clusters=clusters,
    user_id="user_123",
    user_crystals=[crystal1, crystal2]  # Personality context
)

# Result: "technical" and "creative" domains get boosted
# if crystal mentions match shard keywords
```

## Integration Points

### 1. Crystal Formation Pipeline
```python
# During crystal formation, detect stardust from same clusters
async def form_crystals_and_detect_stardust(user_id: str):
    # 1. Cluster shards
    clusters = await cluster_shards(user_id)
    
    # 2. Form crystals
    crystals = await form_crystals_from_clusters(clusters)
    
    # 3. Detect stardust (reuses same clusters!)
    stardust = await stardust_detector.detect_stardust_from_clusters(
        clusters, user_id, crystals
    )
    
    # 4. Save both
    await save_crystals(crystals)
    await save_stardust(stardust)
```

### 2. Real-Time Stream Detection
```python
# After shard creation, detect embryonic stardust
async def on_shard_created(shard: CrystalShard):
    # Detect weak project signals immediately
    embryonic = await stardust_stream_detector.detect_from_shards(
        [shard], shard.user_id
    )
    
    if embryonic:
        await save_embryonic_stardust(embryonic)
```

### 3. Background Job Integration
```python
# Schedule batch detection
async def detect_stardust_job(user_id: str):
    # Get unprocessed shards
    shards = await get_unprocessed_shards(user_id)
    
    # Cluster them
    clusters = await cluster_shards(shards)
    
    # Get user crystals for personality context
    crystals = await get_user_crystals(user_id)
    
    # Detect stardust
    stardust = await stardust_detector.detect_stardust_from_clusters(
        clusters, user_id, crystals
    )
    
    # Save to database
    await save_stardust(stardust)
```

## Performance

### Batch Detection (Intelligence Engine)
- **Processing Time:** ~80ms per cluster (5-10 shards)
- **Memory:** ~5MB per 1000 shards
- **LLM Calls:** 0 (uses existing metadata)
- **Cost:** $0.00

### Stream Detection
- **Processing Time:** ~5ms per shard
- **Memory:** ~1KB per shard
- **LLM Calls:** 0
- **Cost:** $0.00

## Tuning

### Adjusting Sensitivity

To detect more stardust (higher recall, more false positives):
```python
# In stardust_intelligence.py
self.min_composite_score = 0.4  # Lower threshold (default: 0.5)

# In stardust_stream_detector.py
self.project_signal_threshold = 0.5  # Lower threshold (default: 0.6)
```

To detect fewer stardust (higher precision, fewer false positives):
```python
# Increase thresholds
self.min_composite_score = 0.65
self.project_signal_threshold = 0.7
```

### Adjusting Signal Weights

Prioritize different signals:
```python
# In stardust_intelligence.py
self.signal_weights = {
    "specificity": 0.30,  # Boost specificity (more weight on concrete plans)
    "emotional_weight": 0.10,  # Reduce emotion weight
    # ... adjust others
}
```

## Debugging

### Enable Debug Logging
```python
import logging

logging.getLogger("app.agents.stardust_system").setLevel(logging.DEBUG)
```

### View Score Breakdown
```python
# Intelligence engine logs score breakdown
# Look for: "📊 Composite Score Breakdown: {...} → 0.78"

# Stream detector logs metadata scores
# Look for: "🎯 [STREAM] Project signal detected (score=0.72): specificity=..."
```

### Compare Old vs New
```python
# Detect with both methods
intelligent = await stardust_detector.detect_stardust_from_clusters(
    clusters, user_id, use_intelligent_detection=True
)

legacy = await stardust_detector.detect_stardust_from_clusters(
    clusters, user_id, use_intelligent_detection=False
)

# Compare results
print(f"Intelligent: {len(intelligent)} detected")
print(f"Legacy: {len(legacy)} detected")
```

## Best Practices

1. **Always pass user_crystals when available** - Personality context improves domain detection
2. **Use batch detection for accuracy** - More shards = better signals
3. **Use stream detection for responsiveness** - Catch embryonic projects early
4. **Monitor composite scores** - Track quality over time
5. **Tune thresholds based on user feedback** - Adjust sensitivity per user if needed

## Future Enhancements

### Phase 2: Machine Learning
Once we have labeled data:
- Train lightweight classifier on the 8 signals
- No LLM needed, just supervised learning
- Could achieve 85%+ precision

### Phase 3: Personalized Detection
- Learn per-user signal weights
- Adapt thresholds based on user behavior
- Improve over time automatically

### Phase 4: Advanced Graph Algorithms
- Community detection on shard graphs
- PageRank for finding "central" project shards
- Temporal graph analysis

## Migration Guide

If you're currently using the old stardust detector:

**No changes required!** The new system is backward compatible.

**Optional upgrade:**
```python
# Before
stardust = await stardust_detector.detect_stardust_from_clusters(
    clusters, user_id
)

# After (with personality context)
crystals = await get_user_crystals(user_id)
stardust = await stardust_detector.detect_stardust_from_clusters(
    clusters, user_id, user_crystals=crystals  # NEW
)
```

## Questions?

See `STARDUST_INTELLIGENCE_UPGRADE.md` for detailed technical documentation.

