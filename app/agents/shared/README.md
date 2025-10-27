# Shared Agent Utilities

This module provides reusable components and services that are shared across all agent types (chat, discovery, etc.) to ensure consistent behavior and context quality.

## Context Enrichment Service

The `ContextEnrichmentService` provides unified context enrichment for all agents by:

### Features

1. **User Info & Crystals**: Fetches user profile data and crystal intelligence data
2. **Vector Search**: Optionally searches for relevant content from user's history
3. **Consistent Formatting**: Provides standardized formatting for agent consumption
4. **Metadata Tracking**: Returns metrics about what was fetched and enriched

### Usage

#### Basic Enrichment (Discovery Agent)

```python
from app.agents.shared.context_enrichment_service import context_enrichment_service

# Enrich context with user info and vector search
enrichment_result = await context_enrichment_service.enrich_context(
    user_id=user_id,
    user_message=user_message,
    use_vector_search=True,
    vector_search_limit=5,
    include_user_info=True
)

# Access formatted user info
user_info = enrichment_result["user_info_formatted"]

# Access vector search results
vector_results = enrichment_result["vector_search_results"]

# Check enrichment metadata
metadata = enrichment_result["enrichment_metadata"]
print(f"Crystals: {metadata['crystal_count']}, Shards: {metadata['shard_count']}")
```

#### Building Agent Input

```python
from app.agents.shared.context_enrichment_service import context_enrichment_service
from app.agents.shared.context_formatter import context_formatter

# Format enriched context with intelligent truncation (NEW: centralized system)
# NO per-use truncation needed - service handles it all intelligently
enriched_context = context_formatter.format_enriched_context(
    enrichment_result,
    include_vector_context=True,
    include_shard_context=True
    # Defaults to 500k char budget (~125k tokens) - very generous!
)

# Or format individual sections (advanced use cases)
vector_context = context_formatter.format_vector_search_context(
    enrichment_result["vector_search_results"]
    # No limits needed - defaults to all items, 10k chars/item
)

shard_context = context_formatter.format_shard_context(
    enrichment_result["shard_results"]
    # No limits needed - defaults to all items, 8k chars/item
)

# Or use the complete builder (includes conversation history)
agent_input = context_enrichment_service.build_enriched_agent_input(
    user_message="What should I work on next?",
    enrichment_result=enrichment_result,
    conversation_history=conversation_history_str,
    additional_context=project_specific_context,
    include_vector_context=True,
    include_shard_context=True
)
```

### Integration Points

Currently used by:

- **Project Discovery Agent**: User info + crystals only (vector search disabled for speed)
- **Chat Agent**: Uses existing flow (can be migrated to use shared service in the future)

### Intelligent Truncation System

**NEW**: Centralized truncation that preserves maximum data while respecting Gemini 2.0 Flash limits.

#### Design Philosophy

- **Preserve almost everything**: Only truncate when truly necessary
- **Gemini 2.0 Flash context**: 1M tokens (~4M chars)
- **Default budget**: 500k chars (~125k tokens) for enrichment
- **Leaves room for**: Conversation history, user message, system prompts, response

#### Truncation Levels

1. **Individual Items**:
   - Vector search results: 10k chars/item (very generous)
   - Shard quotes: 8k chars/item (preserves full context)
   - Only truncates unreasonably long items

2. **Overall Budget**:
   - Total enriched context: 500k chars default
   - Only triggers for extreme cases (e.g., 50+ vector results with long content)
   - Logs warning if triggered

#### Migration from Old System

- **Old**: Per-use truncation (300 chars/item, 5 items max)
- **NEW**: Centralized truncation (10k chars/item, all items)
- **Result**: ~30x more context preserved!

```python
# OLD (deprecated - too aggressive)
vector_context = format_vector_search_context(
    results, 
    max_items=5,              # Only 5 items
    max_length_per_item=300   # Only 300 chars (~50 words)
)

# NEW (recommended - generous limits)
vector_context = context_formatter.format_vector_search_context(
    results
    # Defaults: all items, 10k chars/item
    # Only truncates if truly needed
)
```

### Performance Considerations

- Context enrichment is **async** but lightweight when vector search is disabled
- Vector search is **optional** and disabled by default for discovery (keeps it fast)
- Failed enrichment steps don't block the entire process - graceful degradation
- **NEW**: Generous truncation limits maximize context quality without impacting performance
- Discovery agent: ~same speed as before, just adds user info/crystals context
- Chat agent: Uses pre-processed context from request builder

### Metadata Structure

```python
{
    "enrichment_metadata": {
        "user_info_fetched": bool,          # Whether user info was fetched
        "vector_search_performed": bool,    # Whether vector search ran
        "crystal_count": int,               # Number of crystals found
        "shard_count": int,                 # Number of shards found
        "relevant_content_count": int       # Number of relevant items from search
    }
}
```

## Architecture

```
┌─────────────────────────────────────────────────────┐
│         Context Enrichment Service                   │
│  (Shared across all agent types)                     │
└─────────────────────────────────────────────────────┘
                    │
        ┌───────────┴───────────┐
        │                       │
        ▼                       ▼
┌──────────────┐      ┌──────────────────┐
│ Chat Agent   │      │ Discovery Agent  │
│              │      │                  │
│ - Uses pre-  │      │ - Uses service   │
│   processed  │      │   directly       │
│   context    │      │ - Gets same      │
│              │      │   enrichment     │
└──────────────┘      └──────────────────┘
```

## Future Enhancements

- Migrate chat agent to use shared service directly
- Add caching for frequently accessed user info
- Add configurable enrichment strategies per agent type
- Add metrics/monitoring for enrichment performance

