"""
Resource-Managed Crystal Formation

This module demonstrates how to use the new async resource management
for memory-intensive crystal formation operations with proper cleanup,
timeout handling, and connection pooling.
"""

import asyncio
import logging
from typing import List, Dict, Optional, Tuple
from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.utility.async_resource_manager import (
    AsyncBatchProcessor, TimeoutManager, get_resource_tracker, get_system_stats
)
from .crystal_formation import complete_crystal_formation_pipeline

logger = logging.getLogger(__name__)

class ResourceManagedCrystalFormation:
    """
    Crystal formation with comprehensive resource management
    """
    
    def __init__(
        self,
        batch_size: int = 50,
        max_concurrent_batches: int = 3,
        operation_timeout: float = 300.0,  # 5 minutes
        memory_check_interval: int = 5
    ):
        self.batch_processor = AsyncBatchProcessor(
            batch_size=batch_size,
            max_concurrent_batches=max_concurrent_batches,
            memory_check_interval=memory_check_interval
        )
        self.operation_timeout = operation_timeout
        self.stats = {
            "total_shards_processed": 0,
            "total_crystals_created": 0,
            "memory_cleanups": 0,
            "timeouts": 0,
            "errors": 0
        }
    
    async def process_user_shards_with_resource_management(
        self,
        user_shard_batches: List[Tuple[str, List[CrystalShard]]],
        progress_callback: Optional[callable] = None
    ) -> Dict[str, List[Crystal]]:
        """
        Process multiple users' shards with comprehensive resource management
        
        Args:
            user_shard_batches: List of (user_id, shards) tuples
            progress_callback: Optional callback for progress updates
            
        Returns:
            Dictionary mapping user_id to created crystals
        """
        logger.info(f"Starting resource-managed crystal formation for {len(user_shard_batches)} users")
        
        # Log initial system stats
        initial_stats = await get_system_stats()
        logger.info(f"Initial system stats: {initial_stats}")
        
        results = {}
        
        try:
            # Process batches with resource management
            batch_results = await self.batch_processor.process_batches(
                items=user_shard_batches,
                processor=self._process_user_batch,
                timeout_per_batch=self.operation_timeout
            )
            
            # Aggregate results
            for batch_result in batch_results:
                if batch_result:
                    results.update(batch_result)
            
            # Log final stats
            final_stats = await get_system_stats()
            logger.info(f"Final system stats: {final_stats}")
            logger.info(f"Formation stats: {self.stats}")
            
            return results
            
        except Exception as e:
            logger.error(f"Error in resource-managed crystal formation: {e}")
            # Log system stats on error for debugging
            error_stats = await get_system_stats()
            logger.error(f"System stats at error: {error_stats}")
            raise
    
    async def _process_user_batch(
        self, 
        user_batch: List[Tuple[str, List[CrystalShard]]]
    ) -> Optional[Dict[str, List[Crystal]]]:
        """
        Process a batch of users with timeout and memory management
        """
        batch_results = {}
        
        for user_id, shards in user_batch:
            try:
                # Check memory pressure before processing each user
                resource_tracker = get_resource_tracker()
                if await resource_tracker.check_memory_pressure():
                    logger.warning(f"Memory pressure detected before processing user {user_id}")
                    # Small delay to allow GC
                    await asyncio.sleep(0.5)
                
                # Process user's shards with timeout
                crystals, formation_stats = await TimeoutManager.with_timeout(
                    complete_crystal_formation_pipeline(user_id, shards),
                    timeout_seconds=self.operation_timeout,
                    operation_name=f"crystal_formation_user_{user_id}",
                    cleanup_callback=lambda: self._cleanup_user_resources(user_id)
                )
                
                batch_results[user_id] = crystals
                
                # Update stats safely
                self.stats["total_shards_processed"] = self.stats.get("total_shards_processed", 0) + len(shards)
                self.stats["total_crystals_created"] = self.stats.get("total_crystals_created", 0) + len(crystals)
                
                logger.info(f"Successfully processed {len(shards)} shards for user {user_id}, created {len(crystals)} crystals")
                
            except asyncio.TimeoutError:
                logger.error(f"Timeout processing user {user_id} after {self.operation_timeout}s")
                self.stats["timeouts"] = self.stats.get("timeouts", 0) + 1
                batch_results[user_id] = []  # Empty result for timeout
                
            except Exception as e:
                logger.error(f"Error processing user {user_id}: {e}")
                self.stats["errors"] = self.stats.get("errors", 0) + 1
                batch_results[user_id] = []  # Empty result for error
        
        return batch_results
    
    async def _cleanup_user_resources(self, user_id: str):
        """
        Cleanup resources for a specific user's processing
        """
        logger.info(f"Cleaning up resources for user {user_id}")
        
        # Force garbage collection if memory pressure is high
        resource_tracker = get_resource_tracker()
        if await resource_tracker.check_memory_pressure():
            import gc
            gc.collect()
            logger.info(f"Forced garbage collection during cleanup for user {user_id}")
    
    async def process_large_dataset_with_monitoring(
        self,
        all_user_shards: Dict[str, List[CrystalShard]],
        max_memory_mb: float = 1000.0
    ) -> Dict[str, List[Crystal]]:
        """
        Process a large dataset with continuous memory monitoring
        """
        logger.info(f"Processing large dataset with {len(all_user_shards)} users")
        
        # Convert to batch format
        user_batches = [(user_id, shards) for user_id, shards in all_user_shards.items()]
        
        # Start memory monitoring
        resource_tracker = get_resource_tracker()
        monitoring_task = asyncio.create_task(
            self._monitor_memory_usage(max_memory_mb)
        )
        
        try:
            # Process with resource management
            results = await self.process_user_shards_with_resource_management(user_batches)
            
            return results
            
        finally:
            # Stop monitoring
            monitoring_task.cancel()
            try:
                await monitoring_task
            except asyncio.CancelledError:
                pass
    
    async def _monitor_memory_usage(self, max_memory_mb: float):
        """
        Continuously monitor memory usage and log warnings
        """
        while True:
            try:
                resource_tracker = get_resource_tracker()
                memory_stats = resource_tracker.get_memory_usage()
                
                if "rss_mb" in memory_stats:
                    current_mb = memory_stats["rss_mb"]
                    
                    if current_mb > max_memory_mb:
                        logger.warning(
                            f"Memory usage {current_mb:.1f}MB exceeds threshold {max_memory_mb}MB. "
                            f"Tracked resources: {memory_stats.get('tracked_resources', 0)}"
                        )
                    
                    # Log periodic memory stats
                    if hasattr(self, '_last_memory_log'):
                        if time.time() - self._last_memory_log > 60:  # Every minute
                            logger.info(f"Memory stats: {memory_stats}")
                            self._last_memory_log = time.time()
                    else:
                        import time
                        self._last_memory_log = time.time()
                
                await asyncio.sleep(10)  # Check every 10 seconds
                
            except Exception as e:
                logger.error(f"Error in memory monitoring: {e}")
                await asyncio.sleep(30)  # Longer delay on error

# Example usage function
async def example_resource_managed_formation():
    """
    Example of how to use resource-managed crystal formation
    """
    # Create sample data
    sample_shards = {
        f"user_{i}": [
            CrystalShard(
                id=f"shard_{i}_{j}",
                user_id=f"user_{i}",
                content=f"Sample content {i}-{j}",
                metadata={"source": "example"}
            )
            for j in range(10)  # 10 shards per user
        ]
        for i in range(100)  # 100 users
    }
    
    # Initialize resource-managed formation
    formation_manager = ResourceManagedCrystalFormation(
        batch_size=20,  # Process 20 users per batch
        max_concurrent_batches=2,  # Max 2 concurrent batches
        operation_timeout=180.0,  # 3 minute timeout per batch
        memory_check_interval=5  # Check memory every 5 batches
    )
    
    try:
        # Process with monitoring
        results = await formation_manager.process_large_dataset_with_monitoring(
            sample_shards,
            max_memory_mb=800.0  # 800MB memory threshold
        )
        
        logger.info(f"Formation completed. Results for {len(results)} users.")
        logger.info(f"Final stats: {formation_manager.stats}")
        
        return results
        
    except Exception as e:
        logger.error(f"Formation failed: {e}")
        raise

if __name__ == "__main__":
    # Run example
    asyncio.run(example_resource_managed_formation())
