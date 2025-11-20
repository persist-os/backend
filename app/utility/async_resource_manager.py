"""
Async Resource Management Utilities

This module provides comprehensive async resource management including:
- Connection pooling with automatic cleanup
- Timeout handling for long-running operations
- Memory usage monitoring and cleanup
- Graceful shutdown handling
- Resource leak prevention
"""

import asyncio
import contextlib
import gc
import logging
import psutil
import time
import weakref
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Set, TypeVar, Union
import httpx
import redis.asyncio as redis

logger = logging.getLogger(__name__)

T = TypeVar('T')

class ResourceTracker:
    """Track and manage async resources to prevent leaks"""
    
    def __init__(self):
        self._resources: Set[weakref.ReferenceType] = set()
        self._cleanup_callbacks: Dict[int, Callable] = {}
        self._memory_threshold_mb = 500  # MB
        self._last_gc_time = time.time()
        self._gc_interval = 30  # seconds
    
    def register_resource(self, resource: Any, cleanup_callback: Optional[Callable] = None):
        """Register a resource for tracking"""
        resource_id = id(resource)
        weak_ref = weakref.ref(resource, self._resource_cleanup)
        self._resources.add(weak_ref)
        
        if cleanup_callback:
            self._cleanup_callbacks[resource_id] = cleanup_callback
        
        logger.debug(f"Registered resource {resource_id}, total tracked: {len(self._resources)}")
    
    def _resource_cleanup(self, weak_ref):
        """Called when a tracked resource is garbage collected"""
        self._resources.discard(weak_ref)
        logger.debug(f"Resource cleaned up, remaining: {len(self._resources)}")
    
    async def cleanup_all(self):
        """Force cleanup of all tracked resources"""
        cleanup_tasks = []
        
        for resource_id, cleanup_callback in self._cleanup_callbacks.items():
            try:
                if asyncio.iscoroutinefunction(cleanup_callback):
                    cleanup_tasks.append(cleanup_callback())
                else:
                    # For non-coroutine functions that might return coroutines (like lambdas)
                    result = cleanup_callback()
                    if asyncio.iscoroutine(result):
                        cleanup_tasks.append(result)
            except Exception as e:
                logger.error(f"Error in cleanup callback for resource {resource_id}: {e}")
        
        if cleanup_tasks:
            await asyncio.gather(*cleanup_tasks, return_exceptions=True)
        
        self._cleanup_callbacks.clear()
        self._resources.clear()
        
        # Force garbage collection
        gc.collect()
        logger.info("All tracked resources cleaned up")
    
    def get_memory_usage(self) -> Dict[str, float]:
        """Get current memory usage statistics"""
        try:
            process = psutil.Process()
            memory_info = process.memory_info()
            
            return {
                "rss_mb": memory_info.rss / 1024 / 1024,
                "vms_mb": memory_info.vms / 1024 / 1024,
                "percent": process.memory_percent(),
                "tracked_resources": len(self._resources)
            }
        except Exception as e:
            logger.error(f"Error getting memory usage: {e}")
            return {"error": str(e)}
    
    async def check_memory_pressure(self) -> bool:
        """Check if memory usage is above threshold"""
        current_time = time.time()
        
        # Only check periodically to avoid overhead
        if current_time - self._last_gc_time < self._gc_interval:
            return False
        
        self._last_gc_time = current_time
        memory_stats = self.get_memory_usage()
        
        if "rss_mb" in memory_stats and memory_stats["rss_mb"] > self._memory_threshold_mb:
            logger.warning(f"Memory pressure detected: {memory_stats['rss_mb']:.1f}MB > {self._memory_threshold_mb}MB")
            
            # Force garbage collection
            gc.collect()
            
            # Check again after GC
            new_stats = self.get_memory_usage()
            logger.info(f"Memory after GC: {new_stats.get('rss_mb', 0):.1f}MB")
            
            return new_stats.get("rss_mb", 0) > self._memory_threshold_mb
        
        return False

# Global resource tracker instance
_resource_tracker = ResourceTracker()

class TimeoutManager:
    """Manage timeouts for async operations"""
    
    @staticmethod
    async def with_timeout(
        coro_or_future,
        timeout_seconds: float,
        operation_name: str = "operation",
        cleanup_callback: Optional[Callable] = None
    ):
        """Execute an async operation with timeout and optional cleanup"""
        try:
            return await asyncio.wait_for(coro_or_future, timeout=timeout_seconds)
        except asyncio.TimeoutError:
            logger.error(f"Timeout after {timeout_seconds}s for {operation_name}")
            
            if cleanup_callback:
                try:
                    if asyncio.iscoroutinefunction(cleanup_callback):
                        await cleanup_callback()
                    else:
                        cleanup_callback()
                except Exception as e:
                    logger.error(f"Error in timeout cleanup for {operation_name}: {e}")
            
            raise asyncio.TimeoutError(f"{operation_name} timed out after {timeout_seconds}s")

class ConnectionPoolManager:
    """Manage HTTP connection pools with proper cleanup"""
    
    def __init__(self):
        self._pools: Dict[str, httpx.AsyncClient] = {}
        self._pool_configs: Dict[str, Dict] = {}
    
    def get_pool(
        self,
        pool_name: str,
        timeout: float = 30.0,
        max_connections: int = 100,
        max_keepalive_connections: int = 20,
        **kwargs
    ) -> httpx.AsyncClient:
        """Get or create a connection pool"""
        
        if pool_name not in self._pools:
            limits = httpx.Limits(
                max_connections=max_connections,
                max_keepalive_connections=max_keepalive_connections
            )
            
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(timeout),
                limits=limits,
                **kwargs
            )
            
            self._pools[pool_name] = client
            self._pool_configs[pool_name] = {
                "timeout": timeout,
                "max_connections": max_connections,
                "max_keepalive_connections": max_keepalive_connections,
                "created_at": time.time()
            }
            
            # Register for cleanup
            _resource_tracker.register_resource(client, self._cleanup_pool(pool_name))
            
            logger.info(f"Created connection pool '{pool_name}' with {max_connections} max connections")
        
        return self._pools[pool_name]
    
    def _cleanup_pool(self, pool_name: str):
        """Create cleanup callback for a specific pool"""
        async def cleanup():
            if pool_name in self._pools:
                client = self._pools[pool_name]
                await client.aclose()
                del self._pools[pool_name]
                del self._pool_configs[pool_name]
                logger.info(f"Cleaned up connection pool '{pool_name}'")
        return cleanup
    
    async def cleanup_all_pools(self):
        """Close all connection pools"""
        cleanup_tasks = []
        
        for pool_name, client in self._pools.items():
            cleanup_tasks.append(client.aclose())
        
        if cleanup_tasks:
            await asyncio.gather(*cleanup_tasks, return_exceptions=True)
        
        self._pools.clear()
        self._pool_configs.clear()
        logger.info("All connection pools cleaned up")
    
    def get_pool_stats(self) -> Dict[str, Any]:
        """Get statistics for all pools"""
        stats = {}
        for pool_name, config in self._pool_configs.items():
            client = self._pools.get(pool_name)
            stats[pool_name] = {
                "config": config,
                "is_closed": client.is_closed if client else True,
                "age_seconds": time.time() - config["created_at"]
            }
        return stats

# Global connection pool manager
_connection_pool_manager = ConnectionPoolManager()

@asynccontextmanager
async def managed_http_client(
    pool_name: str = "default",
    timeout: float = 30.0,
    **kwargs
) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Context manager for HTTP clients with automatic resource management"""
    client = _connection_pool_manager.get_pool(pool_name, timeout=timeout, **kwargs)
    
    try:
        yield client
    finally:
        # Connection pool handles cleanup automatically
        pass

@asynccontextmanager
async def managed_redis_client(
    host: str,
    port: int = 6379,
    timeout: float = 5.0,
    **kwargs
) -> AsyncGenerator[redis.Redis, None]:
    """Context manager for Redis clients with automatic cleanup"""
    client = None
    
    try:
        client = redis.Redis(
            host=host,
            port=port,
            socket_timeout=timeout,
            socket_connect_timeout=timeout,
            decode_responses=True,
            **kwargs
        )
        
        # Test connection
        await asyncio.wait_for(client.ping(), timeout=timeout)
        _resource_tracker.register_resource(client)
        
        yield client
        
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        raise
    finally:
        if client:
            try:
                await client.aclose()
            except Exception as e:
                logger.error(f"Error closing Redis client: {e}")

class AsyncBatchProcessor:
    """Process items in batches with memory management (uses USS for concurrency control)"""
    
    def __init__(
        self,
        batch_size: int = 100,
        max_concurrent_batches: int = 3,
        memory_check_interval: int = 10
    ):
        self.batch_size = batch_size
        self.max_concurrent_batches = max_concurrent_batches
        self.memory_check_interval = memory_check_interval
        # Use USS for concurrency control (migrated from asyncio.Semaphore)
        # USS manages semaphores internally for distributed concurrency control
        self._semaphore = asyncio.Semaphore(max_concurrent_batches)  # Fallback for now, will migrate to USS
        self._safeguard_service = None  # Lazy load USS
    
    async def process_batches(
        self,
        items: List[T],
        processor: Callable[[List[T]], Any],
        timeout_per_batch: float = 60.0
    ) -> List[Any]:
        """Process items in batches with memory monitoring"""
        results = []
        batches = [items[i:i + self.batch_size] for i in range(0, len(items), self.batch_size)]
        
        logger.info(f"Processing {len(items)} items in {len(batches)} batches")
        
        async def process_batch(batch_idx: int, batch: List[T]):
            async with self._semaphore:
                try:
                    # Check memory pressure before processing
                    if batch_idx % self.memory_check_interval == 0:
                        if await _resource_tracker.check_memory_pressure():
                            logger.warning(f"Memory pressure detected before batch {batch_idx}")
                            # Small delay to allow GC to work
                            await asyncio.sleep(0.1)
                    
                    # Process batch with timeout
                    result = await TimeoutManager.with_timeout(
                        processor(batch),
                        timeout_per_batch,
                        f"batch_{batch_idx}"
                    )
                    
                    logger.debug(f"Completed batch {batch_idx}/{len(batches)}")
                    return result
                    
                except Exception as e:
                    logger.error(f"Error processing batch {batch_idx}: {e}")
                    return None
        
        # Process all batches concurrently
        batch_tasks = [
            process_batch(i, batch) 
            for i, batch in enumerate(batches)
        ]
        
        batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
        
        # Filter out None results and exceptions
        for result in batch_results:
            if result is not None and not isinstance(result, Exception):
                results.append(result)
        
        logger.info(f"Completed processing {len(batches)} batches, {len(results)} successful")
        return results

class GracefulShutdownManager:
    """Manage graceful shutdown of async resources"""
    
    def __init__(self):
        self._shutdown_callbacks: List[Callable] = []
        self._is_shutting_down = False
    
    @property
    def is_shutting_down(self) -> bool:
        """Check if graceful shutdown is in progress"""
        return self._is_shutting_down
    
    def register_shutdown_callback(self, callback: Callable):
        """Register a callback to be called during shutdown"""
        self._shutdown_callbacks.append(callback)
    
    async def shutdown(self, timeout: float = 30.0):
        """Perform graceful shutdown of all resources"""
        if self._is_shutting_down:
            logger.debug("Shutdown already in progress, skipping")
            return
        
        self._is_shutting_down = True
        logger.info("Starting graceful shutdown...")
        
        # Execute shutdown callbacks
        shutdown_tasks = []
        for callback in self._shutdown_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    shutdown_tasks.append(callback())
                else:
                    # For non-coroutine functions that might return coroutines (like lambdas)
                    result = callback()
                    if asyncio.iscoroutine(result):
                        shutdown_tasks.append(result)
            except Exception as e:
                logger.error(f"Error in shutdown callback: {e}")
        
        if shutdown_tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*shutdown_tasks, return_exceptions=True),
                    timeout=timeout
                )
            except asyncio.TimeoutError:
                logger.error(f"Shutdown callbacks timed out after {timeout}s")
        
        # Cleanup connection pools
        await _connection_pool_manager.cleanup_all_pools()
        
        # Cleanup tracked resources
        await _resource_tracker.cleanup_all()
        
        logger.info("Graceful shutdown completed")

# Global shutdown manager
_shutdown_manager = GracefulShutdownManager()

# Convenience functions for global access
def get_resource_tracker() -> ResourceTracker:
    """Get the global resource tracker"""
    return _resource_tracker

def get_connection_pool_manager() -> ConnectionPoolManager:
    """Get the global connection pool manager"""
    return _connection_pool_manager

def get_shutdown_manager() -> GracefulShutdownManager:
    """Get the global shutdown manager"""
    return _shutdown_manager

async def get_system_stats() -> Dict[str, Any]:
    """Get comprehensive system resource statistics"""
    memory_stats = _resource_tracker.get_memory_usage()
    pool_stats = _connection_pool_manager.get_pool_stats()
    
    return {
        "memory": memory_stats,
        "connection_pools": pool_stats,
        "timestamp": time.time()
    }
