#!/usr/bin/env python3
"""
Test delayed job execution system without triggering Agno dependencies error.

This test focuses on:
1. Delayed job scheduling (ZSET)
2. Scheduler moving jobs to Redis Stream
3. Worker pool processing jobs
4. Avoiding Agno agent creation to prevent dependencies error
"""

import asyncio
import logging
import time
from typing import Dict, Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Silence noisy third-party libraries
logging.getLogger('httpcore').setLevel(logging.WARNING)
logging.getLogger('httpcore.http11').setLevel(logging.WARNING)
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('google_genai').setLevel(logging.WARNING)
logging.getLogger('google_genai.models').setLevel(logging.WARNING)
logging.getLogger('google.auth').setLevel(logging.WARNING)

async def test_delayed_job_scheduler():
    """Test the delayed job scheduler functionality."""
    logger.info("🔍 Testing delayed job scheduler...")
    
    try:
        from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        scheduler = get_delayed_job_scheduler()
        
        # Test scheduling a delayed job
        logger.info("🚀 Scheduling delayed chaos generation job (5 seconds delay)...")
        job_id = await scheduler.schedule_delayed_job(
            job_type=JobType.CHAOS_GENERATION,
            user_id="test_delayed_user",
            payload={
                "user_message": "Test delayed job",
                "trigger_context": {"test": True},
                "arm_count": 2
            },
            delay_seconds=5,  # 5 seconds delay
            priority=JobPriority.LOW
        )
        
        if job_id:
            logger.info(f"✅ Delayed job scheduled: {job_id}")
        else:
            logger.error("❌ Failed to schedule delayed job")
            return False
        
        # Check delayed job stats
        stats = await scheduler.get_delayed_job_stats()
        logger.info(f"📊 Delayed job stats: {stats}")
        
        # Wait for job to become ready
        logger.info("⏳ Waiting 6 seconds for job to become ready...")
        await asyncio.sleep(6)
        
        # Check stats again
        stats_after = await scheduler.get_delayed_job_stats()
        logger.info(f"📊 Delayed job stats after wait: {stats_after}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Delayed job scheduler test failed: {e}", exc_info=True)
        return False

async def test_redis_queue_with_delayed_jobs():
    """Test Redis queue processing with delayed jobs."""
    logger.info("🔍 Testing Redis queue with delayed jobs...")
    
    try:
        from app.background_jobs.redis_job_queue import get_redis_job_queue
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        queue = get_redis_job_queue()
        await queue.initialize_stream()
        
        # Get initial stats
        initial_stats = await queue.get_queue_stats()
        logger.info(f"📊 Initial queue stats: {initial_stats}")
        
        # Enqueue immediate job
        logger.info("🚀 Enqueuing immediate cognitive field formation job...")
        immediate_job_id = await queue.enqueue_job(
            job_type=JobType.COGNITIVE_FIELD_FORMATION,
            user_id="test_immediate_user",
            payload={
                "content": "Test immediate job content",
                "source_type": "test",
                "force_formation": True,
                "max_fields": 2
            },
            priority=JobPriority.NORMAL,
            delay_seconds=0
        )
        
        if immediate_job_id:
            logger.info(f"✅ Immediate job enqueued: {immediate_job_id}")
        else:
            logger.error("❌ Failed to enqueue immediate job")
            return False
        
        # Enqueue delayed job
        logger.info("🚀 Enqueuing delayed chaos generation job (3 seconds delay)...")
        delayed_job_id = await queue.enqueue_job(
            job_type=JobType.CHAOS_GENERATION,
            user_id="test_delayed_user_2",
            payload={
                "user_message": "Test delayed job 2",
                "trigger_context": {"test": True},
                "arm_count": 2
            },
            priority=JobPriority.LOW,
            delay_seconds=3
        )
        
        if delayed_job_id:
            logger.info(f"✅ Delayed job enqueued: {delayed_job_id}")
        else:
            logger.error("❌ Failed to enqueue delayed job")
            return False
        
        # Check final stats
        final_stats = await queue.get_queue_stats()
        logger.info(f"📊 Final queue stats: {final_stats}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Redis queue test failed: {e}", exc_info=True)
        return False

async def test_worker_pool_with_mock_executors():
    """Test worker pool with mock executors to avoid Agno dependencies error."""
    logger.info("🔍 Testing worker pool with mock executors...")
    
    try:
        from app.background_jobs.worker_pool import get_worker_pool
        from app.background_jobs.types.job_types import JobType
        from app.background_jobs.redis_job_queue import get_redis_job_queue
        
        # Create worker pool
        worker_pool = get_worker_pool()
        workers = worker_pool.create_workers()
        
        # Register mock executors to avoid Agno dependencies error
        async def mock_chaos_executor(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            logger.info(f"[MOCK_CHAOS] Processing chaos generation for user {user_id}")
            await asyncio.sleep(1)  # Simulate processing time
            return {
                "success": True,
                "insights_generated": payload.get("arm_count", 2),
                "user_id": user_id,
                "mock": True
            }
        
        async def mock_cognitive_executor(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            logger.info(f"[MOCK_COGNITIVE] Processing cognitive field formation for user {user_id}")
            await asyncio.sleep(1)  # Simulate processing time
            return {
                "success": True,
                "fields_created": 2,
                "field_ids": ["mock_field_1", "mock_field_2"],
                "user_id": user_id,
                "mock": True
            }
        
        # Register mock executors on all workers
        for worker in workers:
            worker.register_executor(JobType.CHAOS_GENERATION.value, mock_chaos_executor)
            worker.register_executor(JobType.COGNITIVE_FIELD_FORMATION.value, mock_cognitive_executor)
        
        logger.info(f"📊 Registered mock executors on {len(workers)} workers")
        
        # Start worker pool
        await worker_pool.start()
        logger.info("✅ Worker pool started with mock executors")
        
        # Wait for jobs to be processed
        logger.info("⏳ Waiting 10 seconds for jobs to be processed...")
        await asyncio.sleep(10)
        
        # Stop worker pool
        await worker_pool.stop()
        logger.info("✅ Worker pool stopped")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Worker pool test failed: {e}", exc_info=True)
        return False

async def test_job_trigger_with_delays():
    """Test job triggering with different delay configurations."""
    logger.info("🔍 Testing job triggering with delays...")
    
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        # Test immediate job
        logger.info("🚀 Triggering immediate cognitive field formation job...")
        immediate_job_id = await trigger_background_job(
            job_type=JobType.COGNITIVE_FIELD_FORMATION,
            user_id="test_trigger_immediate",
            payload={
                "content": "Test immediate trigger job",
                "source_type": "test",
                "force_formation": True,
                "max_fields": 2
            },
            priority=JobPriority.NORMAL,
            delay_seconds=0
        )
        
        if immediate_job_id:
            logger.info(f"✅ Immediate job triggered: {immediate_job_id}")
        else:
            logger.error("❌ Failed to trigger immediate job")
            return False
        
        # Test delayed job
        logger.info("🚀 Triggering delayed chaos generation job (2 seconds delay)...")
        delayed_job_id = await trigger_background_job(
            job_type=JobType.CHAOS_GENERATION,
            user_id="test_trigger_delayed",
            payload={
                "user_message": "Test delayed trigger job",
                "trigger_context": {"test": True},
                "arm_count": 2
            },
            priority=JobPriority.LOW,
            delay_seconds=2
        )
        
        if delayed_job_id:
            logger.info(f"✅ Delayed job triggered: {delayed_job_id}")
        else:
            logger.error("❌ Failed to trigger delayed job")
            return False
        
        return True, immediate_job_id, delayed_job_id
        
    except Exception as e:
        logger.error(f"❌ Job triggering test failed: {e}", exc_info=True)
        return False, None, None

async def test_scheduler_processing():
    """Test that the scheduler properly processes delayed jobs."""
    logger.info("🔍 Testing scheduler processing...")
    
    try:
        from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        scheduler = get_delayed_job_scheduler()
        
        # Schedule a job that should be ready immediately
        logger.info("🚀 Scheduling job ready immediately...")
        job_id = await scheduler.schedule_delayed_job(
            job_type=JobType.CHAOS_GENERATION,
            user_id="test_scheduler_user",
            payload={
                "user_message": "Test scheduler job",
                "trigger_context": {"test": True},
                "arm_count": 2
            },
            delay_seconds=0,  # Ready immediately
            priority=JobPriority.LOW
        )
        
        if not job_id:
            logger.error("❌ Failed to schedule job")
            return False
        
        # Manually process ready jobs (simulate scheduler tick)
        logger.info("🔄 Manually processing ready jobs...")
        await scheduler._process_ready_jobs()
        
        # Check stats after processing
        stats = await scheduler.get_delayed_job_stats()
        logger.info(f"📊 Stats after processing: {stats}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Scheduler processing test failed: {e}", exc_info=True)
        return False

async def main():
    """Run all tests."""
    logger.info("🧪 Starting delayed job execution test...")
    
    tests = [
        ("Delayed Job Scheduler", test_delayed_job_scheduler),
        ("Redis Queue with Delayed Jobs", test_redis_queue_with_delayed_jobs),
        ("Worker Pool with Mock Executors", test_worker_pool_with_mock_executors),
        ("Job Trigger with Delays", test_job_trigger_with_delays),
        ("Scheduler Processing", test_scheduler_processing),
    ]
    
    results = {}
    
    for test_name, test_func in tests:
        logger.info(f"\n{'='*50}")
        logger.info(f"Running: {test_name}")
        logger.info(f"{'='*50}")
        
        try:
            if test_name == "Job Trigger with Delays":
                result, immediate_job_id, delayed_job_id = await test_func()
                results[test_name] = result
                if result:
                    results["immediate_job_id"] = immediate_job_id
                    results["delayed_job_id"] = delayed_job_id
            else:
                result = await test_func()
                results[test_name] = result
        except Exception as e:
            logger.error(f"❌ Test {test_name} failed with exception: {e}", exc_info=True)
            results[test_name] = False
    
    # Summary
    logger.info(f"\n{'='*50}")
    logger.info("TEST SUMMARY")
    logger.info(f"{'='*50}")
    
    passed = 0
    total = len(tests)
    
    for test_name, result in results.items():
        if test_name in ["immediate_job_id", "delayed_job_id"]:
            continue
        status = "✅ PASS" if result else "❌ FAIL"
        logger.info(f"{test_name}: {status}")
        if result:
            passed += 1
    
    logger.info(f"\nOverall: {passed}/{total} tests passed")
    
    if results.get("immediate_job_id"):
        logger.info(f"Immediate job ID: {results['immediate_job_id']}")
    if results.get("delayed_job_id"):
        logger.info(f"Delayed job ID: {results['delayed_job_id']}")
    
    return passed == total

if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)
