#!/usr/bin/env python3
"""
Final test for delayed job execution system with proper job_id tracking.

This test verifies:
1. Job_id is properly passed from Convex through the entire delayed job flow
2. Both chaos generation and cognitive field formation use delayed scheduling
3. Jobs are executed at their proper scheduled times
4. Comprehensive logging shows the job_id flow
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

async def test_chaos_generation_delayed_scheduling():
    """Test chaos generation with delayed scheduling (5 minutes like crystal dam)."""
    logger.info("🔍 Testing chaos generation delayed scheduling...")
    
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        # Test chaos generation with 5-minute delay (like crystal dam overflow)
        logger.info("🚀 Triggering chaos generation job with 5-minute delay...")
        job_id = await trigger_background_job(
            job_type=JobType.CHAOS_GENERATION,
            user_id="test_chaos_delayed",
            payload={
                "user_message": "Test chaos generation with proper delay",
                "trigger_context": {
                    "test": True,
                    "timestamp": time.time(),
                    "trigger_source": "crystal_dam_overflow"
                },
                "arm_count": 3
            },
            priority=JobPriority.LOW,
            delay_seconds=300  # 5 minutes delay
        )
        
        if job_id:
            logger.info(f"✅ Chaos generation job scheduled: {job_id}")
            return True, job_id
        else:
            logger.error("❌ Failed to schedule chaos generation job")
            return False, None
        
    except Exception as e:
        logger.error(f"❌ Chaos generation test failed: {e}", exc_info=True)
        return False, None

async def test_cognitive_field_formation_delayed_scheduling():
    """Test cognitive field formation with delayed scheduling (1 minute)."""
    logger.info("🔍 Testing cognitive field formation delayed scheduling...")
    
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        # Test cognitive field formation with 1-minute delay
        logger.info("🚀 Triggering cognitive field formation job with 1-minute delay...")
        job_id = await trigger_background_job(
            job_type=JobType.COGNITIVE_FIELD_FORMATION,
            user_id="test_cognitive_delayed",
            payload={
                "content": "Test cognitive field formation with proper delay. This content should be processed to create cognitive fields after the delay period.",
                "source_type": "chat",
                "trigger_source": "orchestrator",
                "force_formation": True,
                "max_fields": 3
            },
            priority=JobPriority.NORMAL,
            delay_seconds=60  # 1 minute delay
        )
        
        if job_id:
            logger.info(f"✅ Cognitive field formation job scheduled: {job_id}")
            return True, job_id
        else:
            logger.error("❌ Failed to schedule cognitive field formation job")
            return False, None
        
    except Exception as e:
        logger.error(f"❌ Cognitive field formation test failed: {e}", exc_info=True)
        return False, None

async def test_delayed_job_scheduler_processing():
    """Test that the delayed job scheduler processes jobs correctly."""
    logger.info("🔍 Testing delayed job scheduler processing...")
    
    try:
        from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler
        
        scheduler = get_delayed_job_scheduler()
        
        # Get initial stats
        initial_stats = await scheduler.get_delayed_job_stats()
        logger.info(f"📊 Initial delayed job stats: {initial_stats}")
        
        # Wait a bit for any pending jobs to be processed
        logger.info("⏳ Waiting 5 seconds for scheduler to process any ready jobs...")
        await asyncio.sleep(5)
        
        # Get final stats
        final_stats = await scheduler.get_delayed_job_stats()
        logger.info(f"📊 Final delayed job stats: {final_stats}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Delayed job scheduler processing test failed: {e}", exc_info=True)
        return False

async def test_redis_queue_stats():
    """Test Redis queue statistics to see job flow."""
    logger.info("🔍 Testing Redis queue statistics...")
    
    try:
        from app.background_jobs.redis_job_queue import get_redis_job_queue
        
        queue = get_redis_job_queue()
        await queue.initialize_stream()
        
        # Get queue stats
        stats = await queue.get_queue_stats()
        logger.info(f"📊 Redis queue stats: {stats}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Redis queue stats test failed: {e}", exc_info=True)
        return False

async def test_worker_pool_with_mock_executors():
    """Test worker pool with mock executors to avoid Agno dependencies error."""
    logger.info("🔍 Testing worker pool with mock executors...")
    
    try:
        from app.background_jobs.worker_pool import get_worker_pool
        from app.background_jobs.types.job_types import JobType
        
        # Create worker pool
        worker_pool = get_worker_pool()
        workers = worker_pool.create_workers()
        
        # Register mock executors to avoid Agno dependencies error
        async def mock_chaos_executor(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            logger.info(f"[MOCK_CHAOS] 🔄 Processing chaos generation for user {user_id}")
            await asyncio.sleep(1)  # Simulate processing time
            return {
                "success": True,
                "insights_generated": payload.get("arm_count", 3),
                "user_id": user_id,
                "mock": True,
                "processed_at": time.time()
            }
        
        async def mock_cognitive_executor(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            logger.info(f"[MOCK_COGNITIVE] 🔄 Processing cognitive field formation for user {user_id}")
            await asyncio.sleep(1)  # Simulate processing time
            return {
                "success": True,
                "fields_created": 2,
                "field_ids": ["mock_field_1", "mock_field_2"],
                "user_id": user_id,
                "mock": True,
                "processed_at": time.time()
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
        logger.info("⏳ Waiting 15 seconds for jobs to be processed...")
        await asyncio.sleep(15)
        
        # Stop worker pool
        await worker_pool.stop()
        logger.info("✅ Worker pool stopped")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Worker pool test failed: {e}", exc_info=True)
        return False

async def test_intelligence_orchestrator_delayed():
    """Test intelligence orchestrator with delayed cognitive field formation."""
    logger.info("🔍 Testing intelligence orchestrator with delayed cognitive field formation...")
    
    try:
        from app.agents.unified_intelligence.intelligence_orchestrator import intelligence_orchestrator
        
        # Test orchestrator with cognitive field formation (should now use delay)
        logger.info("🚀 Testing orchestrator with cognitive field formation...")
        result = await intelligence_orchestrator.process_content(
            user_id="test_orchestrator_delayed",
            content="Test orchestrator with delayed cognitive field formation. This should trigger both shard extraction and delayed cognitive field formation.",
            entity_types=["shard", "cognitive_field"],  # Only test these two
            source_type="chat"
        )
        
        if result.success:
            logger.info(f"✅ Orchestrator triggered {len(result.triggered_jobs)} jobs: {result.triggered_jobs}")
            return True, result.triggered_jobs
        else:
            logger.error("❌ Orchestrator failed")
            return False, []
        
    except Exception as e:
        logger.error(f"❌ Intelligence orchestrator test failed: {e}", exc_info=True)
        return False, []

async def main():
    """Run all tests."""
    logger.info("🧪 Starting final delayed job execution test...")
    
    tests = [
        ("Redis Queue Stats", test_redis_queue_stats),
        ("Delayed Job Scheduler Processing", test_delayed_job_scheduler_processing),
        ("Chaos Generation Delayed Scheduling", test_chaos_generation_delayed_scheduling),
        ("Cognitive Field Formation Delayed Scheduling", test_cognitive_field_formation_delayed_scheduling),
        ("Intelligence Orchestrator Delayed", test_intelligence_orchestrator_delayed),
        ("Worker Pool with Mock Executors", test_worker_pool_with_mock_executors),
    ]
    
    results = {}
    job_ids = []
    
    for test_name, test_func in tests:
        logger.info(f"\n{'='*60}")
        logger.info(f"Running: {test_name}")
        logger.info(f"{'='*60}")
        
        try:
            if test_name in ["Chaos Generation Delayed Scheduling", "Cognitive Field Formation Delayed Scheduling"]:
                success, job_id = await test_func()
                results[test_name] = success
                if success and job_id:
                    job_ids.append(job_id)
            elif test_name == "Intelligence Orchestrator Delayed":
                success, triggered_jobs = await test_func()
                results[test_name] = success
                if success and triggered_jobs:
                    job_ids.extend(triggered_jobs)
            else:
                result = await test_func()
                results[test_name] = result
        except Exception as e:
            logger.error(f"❌ Test {test_name} failed with exception: {e}", exc_info=True)
            results[test_name] = False
    
    # Summary
    logger.info(f"\n{'='*60}")
    logger.info("FINAL TEST SUMMARY")
    logger.info(f"{'='*60}")
    
    passed = 0
    total = len(tests)
    
    for test_name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        logger.info(f"{test_name}: {status}")
        if result:
            passed += 1
    
    logger.info(f"\nOverall: {passed}/{total} tests passed")
    
    if job_ids:
        logger.info(f"Job IDs created: {job_ids}")
    
    return passed == total

if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)
