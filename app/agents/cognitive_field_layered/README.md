# Cognitive Field Layered Architecture

**Status:** ✅ Complete and integrated
**Date:** 2025-10-31

## Overview

Four-layer optimized cognitive field formation system that replaces single-LLM calls with targeted, parameter-optimized calls for each cognitive task.

## Architecture

```
Layer 1: Core Field Formation (Deterministic)
├─ Model: gemini-2.0-flash-exp
├─ Temperature: 0.2 (low - consistency over creativity)
├─ Output: 3-5 field nodes, crosslinks, human label
└─ Purpose: Extract fundamental patterns from shards

Layer 2: Semantic Enrichment (Balanced)
├─ Model: gemini-2.5-pro (upgrade for reasoning)
├─ Temperature: 0.5 (balanced)
├─ Output: Abstract dimensions, meta-inference
└─ Purpose: Interpretive depth - WHY patterns exist

Layer 3: Transparency & Traceability (Factual)
├─ Model: gemini-2.0-flash-exp
├─ Temperature: 0.1 (very low - factual accuracy)
├─ Output: Trace links, formation metadata
└─ Purpose: Complete audit trail to sources

Layer 4: Cross-Domain Discovery (Creative)
├─ Model: gemini-2.5-pro
├─ Temperature: 0.8 (high - encourage novelty)
├─ Output: Cross-domain patterns, temporal drift
└─ Purpose: Novel insights and emergent themes
```

## Key Features

### 1. **Graceful Degradation**
- Each layer is independent
- Failed layers don't cascade
- Layers 2-4 work with whatever previous layers succeeded
- Minimum requirement: Layer 1 must succeed

### 2. **Quality Gates**
- Check data readiness before expensive LLM calls
- Minimum thresholds:
  - 10 shards
  - 3 stardust
  - 7 days temporal span
  - 3 content types
  - 70% substantial content

### 3. **Clean Architecture**
- **150 lines**: Executor (orchestration only)
- **100 lines**: Quality gates (threshold checks)
- **120 lines**: Formation utils (formatting helpers)
- **215 lines**: Layer models (Pydantic validation)
- **274 lines**: Layer configs (LLM parameters)

Total: ~850 lines of clean, focused code

## Usage

### Backend Integration

The system is wired into the existing cognitive field formation executor:

```python
# Trigger layered formation
from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType

await trigger_background_job(
    job_type=JobType.COGNITIVE_FIELD_FORMATION,
    user_id="user_123",
    payload={
        "use_layered": True,  # Enable four-layer approach
        "source_type": "chat"
    }
)
```

### Direct Usage

```python
from app.agents.cognitive_field_layered import layer_executor
from app.convex_toolkit.api.shard_convex import get_shards_for_user
from app.convex_toolkit.api.stardust_convex import get_stardust_for_user

# Fetch data
shards = await get_shards_for_user(user_id, limit=100)
stardust = await get_stardust_for_user(user_id, limit=50)

# Execute formation
result = await layer_executor.execute_full_formation(
    user_id=user_id,
    shards=shards,
    stardust=stardust
)

# Check results
if result.success:
    print(f"✅ Created cognitive field in {result.processing_time_seconds:.1f}s")
    print(f"Layers completed: {len([l for l in [result.layer_1_core, result.layer_2_semantic, result.layer_3_transparency, result.layer_4_cross_domain] if l])}/4")
```

## File Structure

```
cognitive_field_layered/
├── __init__.py                 # Module exports
├── README.md                   # This file
├── layer_configs.py            # LLM configurations per layer
├── layer_models.py             # Pydantic response models
├── layer_executor.py           # Sequential orchestration
├── quality_gates.py            # Data readiness checks
└── formation_utils.py          # Formatting helpers
```

## Prompt Structure

Each layer has dedicated prompts following the established pattern:

```
app/prompts/
├── cognitive_field_minimal/      # Layer 1
│   ├── description.txt
│   └── instructions.txt
├── cognitive_field_semantic/     # Layer 2
│   ├── description.txt
│   └── instructions.txt
├── cognitive_field_transparency/ # Layer 3
│   ├── description.txt
│   └── instructions.txt
└── cognitive_field_cross_domain/ # Layer 4
    ├── description.txt
    └── instructions.txt
```

## Cost Estimates

Per formation (4 layers):
- Layer 1 (Flash): ~$0.000015
- Layer 2 (Pro): ~$0.00025
- Layer 3 (Flash): ~$0.00003
- Layer 4 (Pro): ~$0.0003

**Total: ~$0.0006 per formation**

For 100 users forming fields monthly: **~$0.06/month**

## Success Metrics

### Quality Targets
- Layer 1: Coherence scores > 0.6
- Layer 2: Formation confidence > 0.7
- Layer 3: 100% traceability
- Layer 4: Novelty scores > 0.6

### Performance Targets
- Formation time: < 30 seconds total
- Success rate: > 90% complete formations
- Cost per formation: < $0.001

## Migration Path

The layered approach is opt-in:

1. **Phase 1** (Current): Available via `use_layered=True` flag
2. **Phase 2**: Monitor quality and performance vs minimal approach
3. **Phase 3**: Gradually increase adoption based on metrics
4. **Phase 4**: Make default if metrics support it

## Testing

Test with real user data:

```python
# Via admin panel (IntelligenceTestPanel.tsx)
POST /api/admin/intelligence/create-shard
{
  "userId": "test_user",
  "approach": "layered"  # Enable layered formation
}
```

## Key Innovations

1. **Separation of Concerns**: Each layer optimized for its cognitive task
2. **Progressive Quality**: Early exit if quality thresholds not met
3. **Parameter Optimization**: Using all available LLM levers
4. **Evidence-Based**: Every insight traceable to sources
5. **Evolution-Ready**: Built for incremental updates, not regeneration
6. **Resilient**: Graceful degradation on layer failures

## Next Steps

- [ ] Monitor formation quality vs minimal approach
- [ ] Collect user feedback on field accuracy
- [ ] Optimize LLM parameters based on real-world results
- [ ] Add Layer 4 cross-field linking when multiple fields exist
- [ ] Implement field evolution (updating existing fields with new data)

