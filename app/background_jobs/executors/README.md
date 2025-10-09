# Background Job Executors - Auto-Discovery System

## 🎯 Philosophy

**Adding a new background job should be as simple as creating a single file.**

No manual registration. No editing main.py. No importing in 5 different places.

## 🚀 How to Add a New Job Type

### Step 1: Add Job Type Enum

```python
# In app/background_jobs/types/job_types.py
class JobType(str, Enum):
    # ...existing types...
    MY_NEW_JOB = "my_new_job"  # Add your new type
```

### Step 2: Create Executor File

Create `executors/my_new_job.py`:

```python
"""
My New Job Executor

Brief description of what this job does.
"""

import logging
from typing import Dict, Any

from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)


@register_executor(JobType.MY_NEW_JOB)
async def execute_my_new_job(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Execute your job logic here.
    
    Args:
        user_id: User ID
        payload: Job-specific data
    
    Returns:
        Result dict with job execution results
    """
    logger.info(f"[EXECUTOR:MY_NEW_JOB] Starting for user {user_id}")
    
    # Your job logic here
    result = do_something(payload)
    
    logger.info(f"[EXECUTOR:MY_NEW_JOB] Completed for user {user_id}")
    
    return {
        "success": True,
        "data": result
    }


@register_hook(JobType.MY_NEW_JOB)  # Optional: Only if you need post-execution logic
async def my_new_job_hook(user_id: str, result: Dict[str, Any]):
    """
    Post-execution hook (optional).
    
    Runs after executor completes successfully.
    Good for triggering downstream jobs.
    """
    logger.info(f"[HOOK:MY_NEW_JOB] Post-processing for user {user_id}")
    
    # Trigger another job if needed
    from app.background_jobs.job_trigger import trigger_background_job
    
    if result.get("should_trigger_next_job"):
        await trigger_background_job(
            job_type=JobType.ANOTHER_JOB,
            user_id=user_id,
            payload={"data": result}
        )
```

### Step 3: Done! 🎉

That's it. The system automatically:
1. Discovers your new executor file on startup
2. Registers the executor and hook via decorators
3. Makes it available to all workers

No need to touch `main.py`, no need to manually import anything.

## 🔥 Triggering Jobs

Use the generic trigger function (eliminates code duplication):

```python
from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority

# Trigger your job
job_id = await trigger_background_job(
    job_type=JobType.MY_NEW_JOB,
    user_id=user_id,
    payload={"key": "value"},
    priority=JobPriority.NORMAL,  # LOW, NORMAL, HIGH, URGENT
    delay_seconds=0  # Optional delay before execution
)
```

## 📁 File Structure

```
background_jobs/
├── executors/
│   ├── __init__.py              # Auto-discovery & registration system
│   ├── README.md                # This file
│   ├── shard_extraction.py      # Executor + hook for shard extraction
│   ├── crystal_formation.py     # Executor + hook for crystal formation
│   ├── stardust_stream_detection.py  # Executor for stardust detection
│   └── my_new_job.py            # Your new executor (just add a file!)
├── job_trigger.py               # Generic trigger (one function for all jobs)
├── types/
│   └── job_types.py             # Job type enums
└── ...
```

## ⚡ Benefits

### Before:
- **executors.py**: 606+ lines, growing linearly
- **job_triggers.py**: Massive code duplication (same pattern repeated 7+ times)
- **main.py**: Manual imports and registration for every new job
- **Adding new job**: Edit 4+ files, copy-paste 100+ lines

### After:
- **Executors**: Clean separation (50-100 lines per file)
- **Triggers**: ONE generic function (no duplication)
- **main.py**: Auto-discovery (never edit again!)
- **Adding new job**: Create 1 file, done ✨

## 🎨 Design Patterns

### Decorator-Based Registration
```python
@register_executor(JobType.MY_JOB)
async def execute_my_job(...):
    pass
```
- Self-documenting code
- No manual registration needed
- Type-safe (enum-based)

### Auto-Discovery
- All `.py` files in `executors/` are automatically imported
- Decorators trigger registration on import
- Zero boilerplate

### Generic Trigger
- Single function for all job types
- Atomic pattern (Convex → Redis)
- Consistent error handling
- Clean, DRY code

## 🧪 Testing

To test your new executor:

```python
# In tests/test_my_new_job.py
from app.background_jobs.executors.my_new_job import execute_my_new_job

async def test_my_new_job():
    result = await execute_my_new_job(
        user_id="test_user",
        payload={"test": "data"}
    )
    assert result["success"] is True
```

## 📊 Example: Real Code Reduction

### Old System (job_triggers.py):
```python
# 70 lines per trigger × 7 triggers = 490+ lines of duplicated code
async def trigger_job_1(...): ...  # 70 lines
async def trigger_job_2(...): ...  # 70 lines
async def trigger_job_3(...): ...  # 70 lines
# ... etc
```

### New System (job_trigger.py):
```python
# ONE function for everything = 65 lines total
async def trigger_background_job(...): ...
```

**Result: 87% code reduction** (490 → 65 lines)

## 🤝 Contributing

When adding a new background job:

1. Add enum to `types/job_types.py`
2. Create executor file in `executors/`
3. Use `@register_executor` and optionally `@register_hook`
4. Trigger using `trigger_background_job()`

That's it! The system handles the rest.

