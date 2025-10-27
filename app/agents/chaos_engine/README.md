# Chaos Engine Integration with Crystal Dam Overflow

## Overview

The Chaos Engine is now integrated with the Crystal Dam system to automatically generate serendipitous insights 5 minutes after dam overflow events.

## How It Works

### 1. Crystal Dam Overflow Trigger

When the crystal dam reaches its thresholds (token/word/item limits), it:

- Processes the accumulated content through shard extraction
- **NEW**: Schedules chaos generation 5 minutes later

### 2. Chaos Generation Scheduling

After successful shard extraction, the system:

- Extracts meaningful context from the overflowed content
- Creates a trigger context with metadata
- Schedules a `CHAOS_GENERATION` background job with 5-minute delay
- Uses low priority to avoid interfering with critical operations

### 3. Chaos Generation Execution

5 minutes later, the background job:

- Generates 3 serendipitous insights using random chaos arms
- Stores insights in Redis with 1-hour TTL
- Logs completion status

## Implementation Details

### New Job Type

```python
JobType.CHAOS_GENERATION = "chaos_generation"
```

### Background Job Executor

- **File**: `backend/app/background_jobs/executors/chaos_generation.py`
- **Timeout**: 5 minutes
- **Priority**: Low (non-critical)
- **Delay**: 300 seconds (5 minutes)

### Crystal Dam Integration

- **Method**: `_trigger_chaos_generation_delayed()`
- **Trigger**: After successful shard extraction job enqueue
- **Context**: Extracts user message from overflowed content
- **Error Handling**: Non-blocking (won't fail main processing)

## Configuration

### Job Timeouts

```python
JobType.CHAOS_GENERATION.value: 300,  # 5 minutes
```

### Chaos Generation Settings

- **Arm Count**: 3 insights per generation
- **TTL**: 1 hour in Redis
- **Priority**: Low priority background job
- **Delay**: 5 minutes after dam overflow

## Usage Flow

1. **User adds content** → Crystal dam accumulates
2. **Dam reaches threshold** → Triggers shard extraction
3. **Shard extraction enqueued** → Chaos generation scheduled (5min delay)
4. **5 minutes later** → Chaos generation executes
5. **Insights generated** → Stored in Redis for agent consumption
6. **Agent responses** → Can inject chaos insights for serendipitous enhancement

## Testing

Run the integration test:

```bash
cd backend
python test_chaos_integration.py
```

This tests:

- Direct chaos generation job triggering
- Chaos status checking
- Crystal dam overflow simulation

## Monitoring

### Logs to Watch

- `[CRYSTAL_DAM] ✅ Chaos generation scheduled` - Job scheduled successfully
- `[EXECUTOR:CHAOS] Generating chaos` - Job execution started
- `[EXECUTOR:CHAOS] ✅ Successfully generated chaos` - Job completed

### Redis Keys

- `chaos:{user_id}:{arm_id}:{timestamp}` - Individual insights
- `chaos_set:{user_id}` - Set of available insights for user

### Background Jobs Table

- Job type: `chaos_generation`
- Status: `queued` → `running` → `completed`
- Delay: 300 seconds

## Benefits

1. **Serendipitous Enhancement**: Agents get unexpected insights 5 minutes after content processing
2. **Non-Blocking**: Chaos generation doesn't interfere with critical dam processing
3. **Contextual**: Uses actual user content as context for insight generation
4. **Scalable**: Uses background job system for reliable execution
5. **Configurable**: Easy to adjust delay, arm count, and other parameters

## Future Enhancements

- **Adaptive Timing**: Adjust delay based on user activity patterns
- **Content Analysis**: Use more sophisticated content analysis for better context
- **User Preferences**: Allow users to configure chaos generation settings
- **Analytics**: Track chaos insight usage and effectiveness
