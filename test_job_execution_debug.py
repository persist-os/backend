#!/usr/bin/env python3
"""
Comprehensive test for chaos generation and cognitive field formation job execution.

This test verifies the complete flow:
1. Job creation and queuing
2. Executor registration
3. Worker pool execution
4. Redis queue processing
5. Actual job execution without mocking LLM calls

The test will help identify why jobs are being queued but not executed.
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

async def test_executor_registration():
    """Test that executors are properly registered."""
    logger.info("🔍 Testing executor registration...")
    
    try:
        from app.background_jobs.executors import EXECUTORS, HOOKS
        
        logger.info(f"📊 Found {len(EXECUTORS)} registered executors:")
        for job_type, executor_fn in EXECUTORS.items():
            logger.info(f"  - {job_type}: {executor_fn.__name__}")
        
        logger.info(f"📊 Found {len(HOOKS)} registered hooks:")
        for job_type, hook_fn in HOOKS.items():
            logger.info(f"  - {job_type}: {hook_fn.__name__}")
        
        # Check specific executors
        from app.background_jobs.types.job_types import JobType
        
        chaos_executor = EXECUTORS.get(JobType.CHAOS_GENERATION.value)
        cognitive_executor = EXECUTORS.get(JobType.COGNITIVE_FIELD_FORMATION.value)
        
        if chaos_executor:
            logger.info(f"✅ Chaos generation executor found: {chaos_executor.__name__}")
        else:
            logger.error("❌ Chaos generation executor NOT found!")
            return False
        
        if cognitive_executor:
            logger.info(f"✅ Cognitive field formation executor found: {cognitive_executor.__name__}")
        else:
            logger.error("❌ Cognitive field formation executor NOT found!")
            return False
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Executor registration test failed: {e}", exc_info=True)
        return False

async def test_redis_connection():
    """Test Redis connection and job queue functionality."""
    logger.info("🔍 Testing Redis connection...")
    
    try:
        from app.background_jobs.redis_job_queue import get_redis_job_queue
        
        queue = get_redis_job_queue()
        await queue.initialize_stream()
        
        # Get queue stats
        stats = await queue.get_queue_stats()
        logger.info(f"📊 Queue stats: {stats}")
        
        if stats.get("redis_available"):
            logger.info("✅ Redis connection successful")
            return True
        else:
            logger.error("❌ Redis not available")
            return False
            
    except Exception as e:
        logger.error(f"❌ Redis connection test failed: {e}", exc_info=True)
        return False

async def test_worker_pool_creation():
    """Test worker pool creation and configuration."""
    logger.info("🔍 Testing worker pool creation...")
    
    try:
        from app.background_jobs.worker_pool import get_worker_pool
        from app.background_jobs.executors import EXECUTORS, HOOKS
        
        worker_pool = get_worker_pool()
        workers = worker_pool.create_workers()
        
        logger.info(f"📊 Created {len(workers)} workers")
        
        # Check if executors are registered on workers
        for i, worker in enumerate(workers):
            logger.info(f"🔍 Worker {i} executors: {len(worker.executors)}")
            for job_type, executor_fn in worker.executors.items():
                logger.info(f"  - {job_type}: {executor_fn.__name__}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Worker pool creation test failed: {e}", exc_info=True)
        return False

async def test_job_triggering():
    """Test job triggering and queuing."""
    logger.info("🔍 Testing job triggering...")
    
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        # Test chaos generation job
        logger.info("🚀 Triggering chaos generation job...")
        chaos_job_id = await trigger_background_job(
            job_type=JobType.CHAOS_GENERATION,
            user_id="test_user_chaos",
            payload={
                "user_message": "Test message for chaos generation",
                "trigger_context": {"test": True, "timestamp": time.time()},
                "arm_count": 2
            },
            priority=JobPriority.NORMAL,
            delay_seconds=0
        )
        
        if chaos_job_id:
            logger.info(f"✅ Chaos generation job created: {chaos_job_id}")
        else:
            logger.error("❌ Failed to create chaos generation job")
            return False
        
        # Test cognitive field formation job
        logger.info("🚀 Triggering cognitive field formation job...")
        cognitive_job_id = await trigger_background_job(
            job_type=JobType.COGNITIVE_FIELD_FORMATION,
            user_id="test_user_cognitive",
            payload={
                "content": "I've been thinking about starting a new project to help people learn programming. The current online learning platforms are too rigid and don't adapt to individual learning styles.",
                "source_type": "chat",
                "force_formation": True,
                "max_fields": 3
            },
            priority=JobPriority.NORMAL,
            delay_seconds=0
        )
        
        if cognitive_job_id:
            logger.info(f"✅ Cognitive field formation job created: {cognitive_job_id}")
        else:
            logger.error("❌ Failed to create cognitive field formation job")
            return False
        
        return True, chaos_job_id, cognitive_job_id
        
    except Exception as e:
        logger.error(f"❌ Job triggering test failed: {e}", exc_info=True)
        return False, None, None

async def test_worker_execution():
    """Test actual worker execution of jobs."""
    logger.info("🔍 Testing worker execution...")
    
    try:
        from app.background_jobs.worker_pool import get_worker_pool
        from app.background_jobs.redis_job_queue import get_redis_job_queue
        
        # Start worker pool
        worker_pool = get_worker_pool()
        await worker_pool.start()
        
        logger.info("✅ Worker pool started")
        
        # Wait for jobs to be processed
        logger.info("⏳ Waiting for jobs to be processed...")
        await asyncio.sleep(10)  # Wait 10 seconds for processing
        
        # Check queue stats
        queue = get_redis_job_queue()
        stats = await queue.get_queue_stats()
        logger.info(f"📊 Queue stats after processing: {stats}")
        
        # Stop worker pool
        await worker_pool.stop()
        logger.info("✅ Worker pool stopped")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Worker execution test failed: {e}", exc_info=True)
        return False

async def test_direct_executor_execution():
    """Test executors directly without worker pool."""
    logger.info("🔍 Testing direct executor execution...")
    
    try:
        from app.background_jobs.executors import EXECUTORS
        from app.background_jobs.types.job_types import JobType
        
        # Test chaos generation executor directly
        chaos_executor = EXECUTORS.get(JobType.CHAOS_GENERATION.value)
        if chaos_executor:
            logger.info("🚀 Testing chaos generation executor directly...")
            result = await chaos_executor(
                user_id="test_direct_chaos",
                payload={
                    "user_message": "Direct test message for chaos generation",
                    "trigger_context": {"test": True, "direct": True},
                    "arm_count": 2
                }
            )
            logger.info(f"✅ Chaos generation result: {result}")
        
        # Test cognitive field formation executor directly
        cognitive_executor = EXECUTORS.get(JobType.COGNITIVE_FIELD_FORMATION.value)
        if cognitive_executor:
            logger.info("🚀 Testing cognitive field formation executor directly...")
            result = await cognitive_executor(
                user_id="test_direct_cognitive",
                payload={
                    "content": "Direct test content for cognitive field formation. This is about learning and education.",
                    "source_type": "chat",
                    "force_formation": True,
                    "max_fields": 2
                }
            )
            logger.info(f"✅ Cognitive field formation result: {result}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Direct executor execution test failed: {e}", exc_info=True)
        return False

async def test_convex_job_status():
    """Test Convex job status tracking."""
    logger.info("🔍 Testing Convex job status...")
    
    try:
        from app.convex_toolkit.api import background_jobs_convex
        
        # Get recent jobs
        response = await background_jobs_convex.get_recent_jobs(limit=10)
        logger.info(f"📊 Recent jobs: {response}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Convex job status test failed: {e}", exc_info=True)
        return False

async def main():
    """Run all tests."""
    logger.info("🧪 Starting comprehensive job execution debug test...")
    
    tests = [
        ("Executor Registration", test_executor_registration),
        ("Redis Connection", test_redis_connection),
        ("Worker Pool Creation", test_worker_pool_creation),
        ("Convex Job Status", test_convex_job_status),
        ("Direct Executor Execution", test_direct_executor_execution),
        ("Job Triggering", test_job_triggering),
        ("Worker Execution", test_worker_execution),
    ]
    
    results = {}
    
    for test_name, test_func in tests:
        logger.info(f"\n{'='*50}")
        logger.info(f"Running: {test_name}")
        logger.info(f"{'='*50}")
        
        try:
            if test_name == "Job Triggering":
                result, chaos_job_id, cognitive_job_id = await test_func()
                results[test_name] = result
                if result:
                    results["chaos_job_id"] = chaos_job_id
                    results["cognitive_job_id"] = cognitive_job_id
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
        if test_name in ["chaos_job_id", "cognitive_job_id"]:
            continue
        status = "✅ PASS" if result else "❌ FAIL"
        logger.info(f"{test_name}: {status}")
        if result:
            passed += 1
    
    logger.info(f"\nOverall: {passed}/{total} tests passed")
    
    if results.get("chaos_job_id"):
        logger.info(f"Chaos job ID: {results['chaos_job_id']}")
    if results.get("cognitive_job_id"):
        logger.info(f"Cognitive job ID: {results['cognitive_job_id']}")
    
    return passed == total

if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)
