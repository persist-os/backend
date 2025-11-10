"""
Async Task Manager - Safe fire-and-forget task creation with error handling.

Provides utility functions for creating async tasks with proper error handling
to prevent silent failures in background operations.
"""
import asyncio
import logging
from typing import Coroutine, Any

logger = logging.getLogger(__name__)


def safe_create_task(coro: Coroutine[Any, Any, Any], task_name: str, logger_instance: logging.Logger = None) -> asyncio.Task:
    """
    Create async task with error handling (fire-and-forget pattern).
    
    Wraps a coroutine in error handling to prevent silent failures.
    All exceptions are logged but do not propagate to the caller.
    
    Args:
        coro: Coroutine to execute
        task_name: Name for logging (e.g., "embedding_generation", "event_logging")
        logger_instance: Optional logger instance (defaults to module logger)
        
    Returns:
        asyncio.Task: The created task
        
    Example:
        # ❌ UNSAFE (old way)
        asyncio.create_task(generate_content_embedding(...))
        
        # ✅ SAFE (new way)
        safe_create_task(
            generate_content_embedding(...),
            task_name="embedding_generation"
        )
    """
    log = logger_instance or logger
    
    async def wrapped():
        try:
            await coro
        except Exception as e:
            log.error(f"[{task_name}] Task failed: {e}", exc_info=True)
    
    return asyncio.create_task(wrapped())

