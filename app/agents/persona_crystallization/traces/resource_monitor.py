"""
Resource Monitoring Utilities for Persona Crystallization System.

This module provides utilities for monitoring memory usage, processing times,
and other system resources during intensive operations.
"""

import time
import gc
import psutil
from typing import Dict, Any, Optional


class ResourceMonitor:
    """
    Monitor system resources during processing operations.
    
    Provides memory tracking, timeout management, and performance metrics
    following established patterns from the codebase.
    """
    
    def __init__(
        self,
        memory_limit_mb: float = 350.0,
        max_processing_time: float = 300.0,
        max_batch_time: float = 60.0
    ):
        """
        Initialize resource monitor with limits.
        
        Args:
            memory_limit_mb: Memory usage limit in MB
            max_processing_time: Maximum total processing time in seconds
            max_batch_time: Maximum time per batch in seconds
        """
        self.memory_limit_mb = memory_limit_mb
        self.max_processing_time = max_processing_time
        self.max_batch_time = max_batch_time
        self.start_time = time.time()
        self.initial_memory_mb = self.get_memory_usage_mb()
    
    def get_memory_usage_mb(self) -> float:
        """Get current memory usage in MB"""
        try:
            process = psutil.Process()
            memory_info = process.memory_info()
            return memory_info.rss / (1024 * 1024)  # Convert bytes to MB
        except Exception:
            return 0.0
    
    def check_memory_limit(self, operation_name: str = "operation") -> Optional[str]:
        """
        Check if memory usage exceeds limit.
        
        Args:
            operation_name: Name of operation for error messaging
            
        Returns:
            Error message if limit exceeded, None otherwise
        """
        current_memory_mb = self.get_memory_usage_mb()
        if current_memory_mb > self.memory_limit_mb:
            return f"Memory limit exceeded during {operation_name}: {current_memory_mb:.2f}MB > {self.memory_limit_mb}MB"
        return None
    
    def check_time_limit(self, operation_name: str = "operation") -> Optional[str]:
        """
        Check if processing time exceeds limit.
        
        Args:
            operation_name: Name of operation for error messaging
            
        Returns:
            Error message if limit exceeded, None otherwise
        """
        elapsed_time = time.time() - self.start_time
        if elapsed_time > self.max_processing_time:
            return f"Time limit exceeded during {operation_name}: {elapsed_time:.2f}s > {self.max_processing_time}s"
        return None
    
    def force_garbage_collection_if_needed(self, threshold_ratio: float = 0.8) -> Optional[Dict[str, float]]:
        """
        Force garbage collection if memory usage is high.
        
        Args:
            threshold_ratio: Memory usage ratio to trigger GC (0.0-1.0)
            
        Returns:
            Dict with GC metrics if collection was performed, None otherwise
        """
        current_memory_mb = self.get_memory_usage_mb()
        threshold_mb = self.memory_limit_mb * threshold_ratio
        
        if current_memory_mb > threshold_mb:
            pre_gc_memory = current_memory_mb
            gc.collect()
            post_gc_memory = self.get_memory_usage_mb()
            memory_freed = pre_gc_memory - post_gc_memory
            
            if memory_freed > 1.0:  # Only log if significant memory was freed
                print(f"[ResourceMonitor] Garbage collection freed {memory_freed:.2f}MB (now: {post_gc_memory:.2f}MB)")
            
            return {
                "pre_gc_memory_mb": pre_gc_memory,
                "post_gc_memory_mb": post_gc_memory,
                "memory_freed_mb": memory_freed
            }
        
        return None
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """
        Get current performance metrics.
        
        Returns:
            Dict with performance metrics
        """
        elapsed_time = time.time() - self.start_time
        current_memory_mb = self.get_memory_usage_mb()
        memory_delta = current_memory_mb - self.initial_memory_mb
        
        return {
            "elapsed_time_seconds": round(elapsed_time, 2),
            "initial_memory_mb": round(self.initial_memory_mb, 2),
            "current_memory_mb": round(current_memory_mb, 2),
            "memory_delta_mb": round(memory_delta, 2),
            "memory_usage_ratio": round(current_memory_mb / self.memory_limit_mb, 2),
            "time_usage_ratio": round(elapsed_time / self.max_processing_time, 2)
        }
    
    def log_batch_performance(self, batch_number: int, batch_size: int, batch_start_time: float) -> Dict[str, Any]:
        """
        Log performance metrics for a completed batch.
        
        Args:
            batch_number: Batch number for logging
            batch_size: Number of items in batch
            batch_start_time: When batch processing started
            
        Returns:
            Dict with batch performance metrics
        """
        batch_elapsed = time.time() - batch_start_time
        current_memory_mb = self.get_memory_usage_mb()
        total_elapsed = time.time() - self.start_time
        
        metrics = {
            "batch_number": batch_number,
            "batch_size": batch_size,
            "batch_time_seconds": round(batch_elapsed, 2),
            "total_time_seconds": round(total_elapsed, 2),
            "current_memory_mb": round(current_memory_mb, 2),
            "items_per_second": round(batch_size / max(batch_elapsed, 0.1), 2)
        }
        
        print(f"[ResourceMonitor] Batch {batch_number} completed in {batch_elapsed:.2f}s, processed {batch_size} items")
        
        return metrics
    
    def calculate_adaptive_delay(self, batch_elapsed_time: float) -> float:
        """
        Calculate adaptive delay between batches based on processing time.
        
        Args:
            batch_elapsed_time: Time taken for the batch
            
        Returns:
            Recommended delay in seconds
        """
        if batch_elapsed_time > 30:  # If batch took more than 30 seconds
            return 2.0  # Longer delay
        elif batch_elapsed_time > 10:  # If batch took more than 10 seconds
            return 1.0  # Medium delay
        else:
            return 0.1  # Standard delay
