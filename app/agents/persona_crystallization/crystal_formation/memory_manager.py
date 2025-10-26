"""
Memory management system for resource-intensive operations.

This module provides comprehensive memory management for embedding operations
and other memory-intensive tasks in the crystal formation process.

Features:
- Memory usage tracking and monitoring
- Automatic garbage collection triggers
- Resource pool management
- Memory pressure detection and throttling
- Memory leak detection and alerts
- Cleanup verification and forced collection

Usage Example:
    # Setup memory management with callbacks
    from .memory_manager import setup_memory_callbacks, get_resource_manager
    
    def leak_alert(op_id, growth_mb):
        logger.warning(f"[MEMORY MANAGER] Leak detected in {op_id}: {growth_mb}MB")
    
    def pressure_alert(context, percent):
        logger.warning(f"[MEMORY MANAGER] Memory pressure: {percent}% - {context}")
    
    setup_memory_callbacks(leak_alert, pressure_alert)
    
    # Use embedding manager for memory-safe embedding generation
    from .memory_manager import get_embedding_manager
    
    async def safe_embeddings():
        manager = get_embedding_manager()
        embeddings = await manager.generate_embeddings_with_management(
            contents=["text1", "text2", "text3"],
            user_id="user123",
            operation_id="my_operation"
        )
        return embeddings
    
    # Manual memory management
    resource_manager = get_resource_manager()
    
    async def managed_operation():
        async def my_operation():
            # Your memory-intensive code here
            return "result"
        
        def cleanup():
            # Your cleanup code here
            pass
        
        result = await resource_manager.execute_with_memory_management(
            operation_id="my_op",
            operation=my_operation,
            cleanup_func=cleanup
        )
        return result
    
    # Get memory statistics
    summary = resource_manager.get_operation_summary()
    logger.info(f"[MEMORY MANAGER] Memory: {summary['current_memory_mb']}MB, Pressure: {summary['pressure_level']}")
    
    # Force cleanup when needed
    resource_manager.force_cleanup()
"""

import asyncio
import gc
import logging
import psutil
import time
import threading
import weakref
from typing import Dict, Optional, Callable, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class MemoryStats:
    """Memory usage statistics for tracking."""
    timestamp: float
    process_memory_mb: float
    available_memory_mb: float
    memory_percent: float
    gc_count: int


class MemoryPressureMonitor:
    """Monitor system memory pressure and trigger appropriate responses."""
    
    def __init__(self, warning_threshold: float = 80.0, critical_threshold: float = 90.0):
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self._last_check = 0
        self._check_interval = 1.0  # seconds
    
    def get_memory_pressure(self) -> tuple[str, float]:
        """
        Get current memory pressure level.
        
        Returns:
            Tuple of (level, percentage) where level is 'low', 'warning', or 'critical'
        """
        current_time = time.time()
        if current_time - self._last_check < self._check_interval:
            # Use cached result for frequent calls
            memory = psutil.virtual_memory()
            percent_used = memory.percent
        else:
            memory = psutil.virtual_memory()
            percent_used = memory.percent
            self._last_check = current_time
        
        if percent_used >= self.critical_threshold:
            return 'critical', percent_used
        elif percent_used >= self.warning_threshold:
            return 'warning', percent_used
        else:
            return 'low', percent_used


class ResourcePool:
    """Manage a pool of resources with memory-aware allocation."""
    
    def __init__(self, max_concurrent: int = 3, memory_limit_mb: float = 500.0):
        self.max_concurrent = max_concurrent
        self.memory_limit_mb = memory_limit_mb
        self._active_operations = weakref.WeakSet()
        self._lock = threading.Lock()
        self._semaphore = asyncio.Semaphore(max_concurrent)
    
    async def acquire(self, operation_id: str) -> bool:
        """
        Acquire a resource slot if memory allows.
        
        Returns:
            True if resource acquired, False if memory pressure too high
        """
        # Check memory pressure before acquiring
        memory = psutil.virtual_memory()
        if memory.percent > 85.0:  # High memory pressure
            return False
        
        await self._semaphore.acquire()
        
        with self._lock:
            self._active_operations.add(operation_id)
        
        return True
    
    def release(self, operation_id: str):
        """Release a resource slot."""
        with self._lock:
            self._active_operations.discard(operation_id)
        
        self._semaphore.release()
    
    def get_active_count(self) -> int:
        """Get number of active operations."""
        with self._lock:
            return len(self._active_operations)


class ResourceManager:
    """
    Comprehensive memory management for embedding operations.
    
    Features:
    - Memory usage tracking
    - Automatic garbage collection
    - Resource pool management
    - Memory pressure detection
    - Leak detection and alerts
    """
    
    def __init__(self, 
                 gc_threshold_mb: float = 100.0,
                 force_gc_threshold_mb: float = 200.0,
                 max_concurrent_ops: int = 3,
                 memory_limit_mb: float = 500.0):
        self.gc_threshold_mb = gc_threshold_mb
        self.force_gc_threshold_mb = force_gc_threshold_mb
        self.pressure_monitor = MemoryPressureMonitor()
        self.resource_pool = ResourcePool(max_concurrent_ops, memory_limit_mb)
        
        # Memory tracking
        self._operation_stats: Dict[str, MemoryStats] = {}
        self._baseline_memory: Optional[float] = None
        self._leak_detection_enabled = True
        self._leak_threshold_mb = 50.0
        
        # Callbacks for alerts
        self._leak_callback: Optional[Callable[[str, float], None]] = None
        self._pressure_callback: Optional[Callable[[str, float], None]] = None
    
    def set_leak_callback(self, callback: Callable[[str, float], None]):
        """Set callback for memory leak alerts."""
        self._leak_callback = callback
    
    def set_pressure_callback(self, callback: Callable[[str, float], None]):
        """Set callback for memory pressure alerts."""
        self._pressure_callback = callback
    
    def get_memory_stats(self) -> MemoryStats:
        """Get current memory statistics."""
        process = psutil.Process()
        memory_info = process.memory_info()
        system_memory = psutil.virtual_memory()
        
        return MemoryStats(
            timestamp=time.time(),
            process_memory_mb=memory_info.rss / 1024 / 1024,
            available_memory_mb=system_memory.available / 1024 / 1024,
            memory_percent=system_memory.percent,
            gc_count=sum(gc.get_count())
        )
    
    def _trigger_gc_if_needed(self, current_memory_mb: float, force: bool = False):
        """Trigger garbage collection based on memory thresholds."""
        if force or current_memory_mb > self.gc_threshold_mb:
            # Standard GC
            collected = gc.collect()
            
            if force or current_memory_mb > self.force_gc_threshold_mb:
                # Force collection of all generations
                for generation in range(3):
                    gc.collect(generation)
            
            return collected
        return 0
    
    def _check_memory_leak(self, operation_id: str, start_stats: MemoryStats, end_stats: MemoryStats):
        """Check for potential memory leaks."""
        if not self._leak_detection_enabled:
            return
        
        memory_growth = end_stats.process_memory_mb - start_stats.process_memory_mb
        
        if memory_growth > self._leak_threshold_mb:
            leak_msg = f"Potential memory leak in {operation_id}: {memory_growth:.1f}MB growth"
            logger.warning(f"[MEMORY MANAGER] Memory leak alert: {leak_msg}")
            
            if self._leak_callback:
                self._leak_callback(operation_id, memory_growth)
    
    async def execute_with_memory_management(self, 
                                           operation_id: str, 
                                           operation: Callable[[], Any],
                                           cleanup_func: Optional[Callable[[], None]] = None) -> Any:
        """
        Execute an operation with comprehensive memory management.
        
        Args:
            operation_id: Unique identifier for the operation
            operation: The operation to execute
            cleanup_func: Optional cleanup function to run after operation
            
        Returns:
            Result of the operation
        """
        # Check memory pressure before starting
        pressure_level, pressure_percent = self.pressure_monitor.get_memory_pressure()
        if pressure_level == 'critical':
            if self._pressure_callback:
                self._pressure_callback(f"Critical memory pressure before {operation_id}", pressure_percent)
            
            # Force garbage collection before proceeding
            self._trigger_gc_if_needed(0, force=True)
            
            # Recheck after GC
            pressure_level, pressure_percent = self.pressure_monitor.get_memory_pressure()
            if pressure_level == 'critical':
                raise MemoryError(f"Cannot proceed with {operation_id}: Critical memory pressure ({pressure_percent:.1f}%)")
        
        # Acquire resource slot
        if not await self.resource_pool.acquire(operation_id):
            raise MemoryError(f"Cannot acquire resource for {operation_id}: Memory pressure too high")
        
        start_stats = self.get_memory_stats()
        self._operation_stats[operation_id] = start_stats
        
        try:
            # Set baseline if not set
            if self._baseline_memory is None:
                self._baseline_memory = start_stats.process_memory_mb
            
            # Execute the operation
            if asyncio.iscoroutinefunction(operation):
                result = await operation()
            else:
                result = operation()
            
            return result
            
        except Exception as e:
            logger.error(f"[MEMORY MANAGER] Operation {operation_id} failed: {e}")
            raise
            
        finally:
            # Always run cleanup
            try:
                if cleanup_func:
                    cleanup_func()
                
                # Get end stats
                end_stats = self.get_memory_stats()
                
                # Check for memory leaks
                self._check_memory_leak(operation_id, start_stats, end_stats)
                
                # Trigger GC if needed
                memory_growth = end_stats.process_memory_mb - start_stats.process_memory_mb
                self._trigger_gc_if_needed(memory_growth)
                
                # Check memory pressure after operation
                pressure_level, pressure_percent = self.pressure_monitor.get_memory_pressure()
                if pressure_level in ['warning', 'critical'] and self._pressure_callback:
                    self._pressure_callback(f"Memory pressure after {operation_id}", pressure_percent)
                
                # Clean up operation stats
                self._operation_stats.pop(operation_id, None)
                
            finally:
                # Always release resource
                self.resource_pool.release(operation_id)
    
    def force_cleanup(self):
        """Force comprehensive cleanup and garbage collection."""
        logger.info("[MEMORY MANAGER] Forcing comprehensive memory cleanup")
        
        # Clear operation stats
        self._operation_stats.clear()
        
        # Force garbage collection of all generations
        for generation in range(3):
            collected = gc.collect(generation)
            logger.debug(f"[MEMORY MANAGER] GC generation {generation}: collected {collected} objects")
        
        # Get final memory stats
        final_stats = self.get_memory_stats()
        logger.info(f"[MEMORY MANAGER] Memory after cleanup: {final_stats.process_memory_mb:.1f}MB ({final_stats.memory_percent:.1f}% system)")
    
    def get_operation_summary(self) -> Dict[str, Any]:
        """Get summary of current operations and memory state."""
        current_stats = self.get_memory_stats()
        pressure_level, pressure_percent = self.pressure_monitor.get_memory_pressure()
        
        return {
            'current_memory_mb': current_stats.process_memory_mb,
            'system_memory_percent': pressure_percent,
            'pressure_level': pressure_level,
            'active_operations': self.resource_pool.get_active_count(),
            'baseline_memory_mb': self._baseline_memory,
            'memory_growth_mb': current_stats.process_memory_mb - (self._baseline_memory or 0)
        }


class EmbeddingMemoryManager:
    """Specialized memory manager for embedding operations."""
    
    def __init__(self, resource_manager: ResourceManager):
        self.resource_manager = resource_manager
    
    async def generate_embeddings_with_management(self, contents: list[str], user_id: str = "unknown", operation_id: str = None) -> list:
        """
        Generate embeddings with comprehensive memory management.
        
        Args:
            contents: List of content strings to embed
            user_id: User identifier for embeddings
            operation_id: Optional operation identifier
            
        Returns:
            List of embedding vectors
        """
        from app.agents.shared_services.embedding_service import EmbeddingRequest, embedding_service
        
        if operation_id is None:
            operation_id = f"embedding_batch_{int(time.time())}"
        
        # Variables to track for cleanup
        embedding_tasks = None
        embedding_results = None
        embeddings = None
        
        def cleanup_embedding_vars():
            """Clean up embedding-related variables."""
            nonlocal embedding_tasks, embedding_results, embeddings
            
            # Clear variables with proper exception handling
            for var_name, var_ref in [
                ("embedding_tasks", embedding_tasks),
                ("embedding_results", embedding_results), 
                ("embeddings", embeddings)
            ]:
                try:
                    if var_ref is not None:
                        del var_ref
                except Exception:
                    pass
            
            # Reset references
            embedding_tasks = None
            embedding_results = None
            embeddings = None
            
            # Force garbage collection
            gc.collect()
        
        async def embedding_operation():
            """The actual embedding operation."""
            nonlocal embedding_tasks, embedding_results, embeddings
            
            # Generate embedding tasks using new service
            embedding_tasks = []
            for i, content in enumerate(contents):
                request = EmbeddingRequest(
                    text=content,
                    content_id=f"{operation_id}_item_{i}",
                    content_type="generic",
                    user_id=user_id,
                    title=f"Content {i}"
                )
                embedding_tasks.append(embedding_service.generate_embedding(request))
            
            try:
                # Execute embeddings in parallel
                embedding_results = await asyncio.gather(*embedding_tasks)
                
                # Clear tasks immediately after results
                embedding_tasks = None
                
                # Filter successful embeddings from EmbeddingResult objects
                embeddings = []
                for result in embedding_results:
                    if result is not None and result.success and result.embedding:
                        embeddings.append(result.embedding)
                
                # Validate all embeddings succeeded
                if len(embeddings) != len(contents):
                    failed_count = len(contents) - len(embeddings)
                    raise ValueError(f"Embedding generation failed: {len(embeddings)}/{len(contents)} successful, {failed_count} failed")
                
                return embeddings
                
            except Exception as e:
                # Clean up on error
                cleanup_embedding_vars()
                raise e
        
        # Execute with memory management
        try:
            result = await self.resource_manager.execute_with_memory_management(
                operation_id=operation_id,
                operation=embedding_operation,
                cleanup_func=cleanup_embedding_vars
            )
            return result
            
        except Exception as e:
            # Final cleanup on any error
            cleanup_embedding_vars()
            raise e


# Global resource manager instance
_resource_manager = ResourceManager()
_embedding_manager = EmbeddingMemoryManager(_resource_manager)


def get_resource_manager() -> ResourceManager:
    """Get the global resource manager instance."""
    return _resource_manager


def get_embedding_manager() -> EmbeddingMemoryManager:
    """Get the global embedding memory manager instance."""
    return _embedding_manager


def setup_memory_callbacks(leak_callback: Optional[Callable[[str, float], None]] = None,
                          pressure_callback: Optional[Callable[[str, float], None]] = None):
    """
    Setup global memory management callbacks.
    
    Args:
        leak_callback: Function to call when memory leaks are detected
        pressure_callback: Function to call when memory pressure is high
    """
    if leak_callback:
        _resource_manager.set_leak_callback(leak_callback)
    
    if pressure_callback:
        _resource_manager.set_pressure_callback(pressure_callback)
