# Token Dam Service

The Token Dam Service manages message accumulation and triggers processing when token limits are reached in the Persona Crystallization System.

## Overview

The service implements a "dam" pattern where conversation messages accumulate until a token threshold is reached, then triggers batch processing for efficiency. This prevents excessive processing of small message fragments and ensures meaningful context windows for persona trace extraction.

## Key Features

- **Token-based triggering**: Accumulates messages until 500 tokens (configurable for testing)
- **Concurrent conversation support**: Independent dams for multiple conversations
- **State persistence**: Integrates with Convex for state storage
- **Error handling**: Robust error recovery and monitoring
- **Memory management**: Automatic cleanup of stale states

## Usage

### Basic Usage

```python
from app.agents.persona_crystallization.services.token_dam_service import get_token_dam_service

# Get the service instance
service = get_token_dam_service()

# Accumulate a message
message = {
    "content": "User message content here",
    "role": "user", 
    "timestamp": time.time()
}

dam_state = await service.accumulate_message(
    conversation_id="conv_123",
    message=message,
    user_id="user_456"
)

# Check if dam should trigger
should_trigger = await service.evaluate_dam_trigger("conv_123")

if should_trigger:
    # Trigger processing
    result = await service.trigger_dam_processing(
        conversation_id="conv_123",
        user_id="user_456",
        summaries=[]  # Optional conversation summaries
    )
```

### Monitoring

```python
# Get dam status
status = await service.get_dam_status("conv_123")
print(f"Progress: {status['progress_percentage']:.1f}%")

# Get service metrics
metrics = service.get_service_metrics()
print(f"Total processed: {metrics['total_messages_processed']} messages")
```

### Cleanup

```python
# Clean up stale conversations (older than 24 hours)
cleaned = await service.cleanup_stale_states(max_age_hours=24)
```

## Key Components

### DamState

Tracks accumulation state for a conversation:

- `accumulated_tokens`: Current token count
- `accumulated_messages`: List of messages
- `status`: Current dam status (EMPTY, ACCUMULATING, THRESHOLD_REACHED, PROCESSING)
- `token_limit`: Trigger threshold (default 500)

### DamStatus Enum

- `EMPTY`: No messages accumulated
- `ACCUMULATING`: Messages being accumulated
- `THRESHOLD_REACHED`: Ready for processing
- `PROCESSING`: Currently processing
- `ERROR`: Error state

## Integration Points

### Dependencies Used

- **Task 1B**: `token_estimation_utils.py` for accurate token counting
- **Task 2A**: `summary_integration_utils.py` for context building
- **Task 4B**: Convex operations for state persistence

### Token Estimation

Uses `estimate_tokens_with_fallback()` from Task 1B utilities with exact tokenization via tiktoken when available, falling back to word-count estimation.

### Context Building

Uses `build_sliding_window_context()` from Task 2A utilities to create intelligent context windows that balance summaries and recent messages.

### State Persistence

Integrates with Convex backend for persistent state storage, following established patterns in the codebase.

## Configuration

Environment variables:

- `PERSONA_TRACE_TOKEN_LIMIT`: Token threshold for triggering (default: 500)

Service configuration (in `__init__`):

- `max_message_retention`: Maximum messages to keep in memory (default: 1000)
- `checkpoint_interval`: Time between checkpoints (default: 5 minutes)
- `error_threshold`: Max consecutive errors (default: 5)

## Error Handling

The service includes comprehensive error handling:

- **Recoverable errors**: Retry with exponential backoff
- **Non-recoverable errors**: Fail fast with detailed error messages
- **State corruption protection**: Atomic operations with rollback capability
- **Memory protection**: Automatic cleanup and memory management

## Thread Safety

All operations are thread-safe using:

- `threading.RLock()` for state management
- Atomic operations for critical sections
- Singleton pattern for service instance

## Monitoring and Metrics

The service provides detailed metrics:

- Total messages/tokens processed
- Trigger frequency and timing
- Error rates and health status
- Memory usage and performance

## Performance Characteristics

- **Memory efficient**: Messages cleaned up after processing
- **Concurrent**: Independent processing per conversation
- **Scalable**: Handles many concurrent conversations
- **Responsive**: Fast accumulation with batch processing
