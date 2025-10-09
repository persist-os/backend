"""
Background Job Executors - Auto-discovery and registration system.

This module provides:
1. Decorator-based executor registration (@register_executor)
2. Decorator-based hook registration (@register_hook)
3. Automatic discovery of all executors on import
4. Clean separation of concerns (one file per job type)

Adding a new job type is as simple as:
```python
# In executors/my_new_job.py
from app.background_jobs.executors import register_executor, register_hook
from app.background_jobs.types.job_types import JobType

@register_executor(JobType.MY_NEW_JOB)
async def execute_my_new_job(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    # Your logic here
    return {"success": True}

@register_hook(JobType.MY_NEW_JOB)
async def my_new_job_hook(user_id: str, result: Dict[str, Any]):
    # Post-execution logic here
    pass
```

No need to modify main.py or manually import anything!
"""

import logging
from typing import Dict, Callable, Any
from app.background_jobs.types.job_types import JobType

logger = logging.getLogger(__name__)

# Global registries
EXECUTORS: Dict[str, Callable] = {}
HOOKS: Dict[str, Callable] = {}


def register_executor(job_type: JobType):
    """
    Decorator to register an executor function for a job type.
    
    Usage:
        @register_executor(JobType.SHARD_EXTRACTION)
        async def execute_shard_extraction(user_id: str, payload: Dict) -> Dict:
            ...
    """
    def decorator(func: Callable):
        EXECUTORS[job_type.value] = func
        logger.debug(f"[EXECUTOR_REGISTRY] Registered executor: {job_type.value} -> {func.__name__}")
        return func
    return decorator


def register_hook(job_type: JobType):
    """
    Decorator to register a post-execution hook for a job type.
    
    Usage:
        @register_hook(JobType.SHARD_EXTRACTION)
        async def shard_extraction_hook(user_id: str, result: Dict):
            ...
    """
    def decorator(func: Callable):
        HOOKS[job_type.value] = func
        logger.debug(f"[HOOK_REGISTRY] Registered hook: {job_type.value} -> {func.__name__}")
        return func
    return decorator


def get_executor(job_type: str) -> Callable:
    """Get executor function for a job type."""
    return EXECUTORS.get(job_type)


def get_hook(job_type: str) -> Callable:
    """Get hook function for a job type."""
    return HOOKS.get(job_type)


# Auto-import all executor modules to trigger registration
# This happens automatically when executors package is imported
def _auto_discover_executors():
    """Automatically import all executor modules in this directory."""
    import os
    import importlib
    from pathlib import Path
    
    current_dir = Path(__file__).parent
    
    # Find all Python files in this directory (except __init__.py)
    for file_path in current_dir.glob("*.py"):
        if file_path.name != "__init__.py":
            module_name = file_path.stem
            try:
                # Import the module to trigger decorator registration
                importlib.import_module(f"app.background_jobs.executors.{module_name}")
                logger.debug(f"[EXECUTOR_REGISTRY] Loaded executor module: {module_name}")
            except Exception as e:
                logger.error(f"[EXECUTOR_REGISTRY] Failed to load {module_name}: {e}")


# Trigger auto-discovery on import
_auto_discover_executors()

logger.info(
    f"[EXECUTOR_REGISTRY] ✅ Loaded {len(EXECUTORS)} executors and {len(HOOKS)} hooks"
)

