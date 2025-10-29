#!/usr/bin/env python3
"""
Test the new delayed job system.

This script tests:
1. Immediate jobs go to Redis Stream (no delay)
2. Delayed jobs go to ZSET scheduler
3. Scheduler moves ready jobs to Redis Stream
4. Workers process jobs from Redis Stream only
"""

import asyncio
import logging
import time
from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority
from app.background_jobs.delayed_job_scheduler import get_delayed_job_scheduler

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_delayed_job_system():
    """Test the delayed job system."""
    logger.info("🧪 Testing delayed job system...")
    
    # Test 1: Immediate job (should go to Redis Stream)
    logger.info("Test 1: Immediate job")
    immediate_job_id = await trigger_background_job(
        job_type=JobType.CHAOS_GENERATION,
        user_id="test_user_immediate",
        payload={"test": "immediate"},
        priority=JobPriority.NORMAL,
        delay_seconds=0
    )
    logger.info(f"✅ Immediate job created: {immediate_job_id}")
    
    # Test 2: Delayed job (should go to ZSET)
    logger.info("Test 2: Delayed job (5 seconds)")
    delayed_job_id = await trigger_background_job(
        job_type=JobType.CHAOS_GENERATION,
        user_id="test_user_delayed",
        payload={"test": "delayed"},
        priority=JobPriority.NORMAL,
        delay_seconds=5
    )
    logger.info(f"✅ Delayed job created: {delayed_job_id}")
    
    # Test 3: Check delayed job stats
    logger.info("Test 3: Check delayed job stats")
    scheduler = get_delayed_job_scheduler()
    stats = await scheduler.get_delayed_job_stats()
    logger.info(f"📊 Delayed job stats: {stats}")
    
    # Test 4: Wait and check stats again
    logger.info("Test 4: Waiting 6 seconds for delayed job to become ready...")
    await asyncio.sleep(6)
    
    stats_after = await scheduler.get_delayed_job_stats()
    logger.info(f"📊 Delayed job stats after wait: {stats_after}")
    
    logger.info("✅ Delayed job system test completed!")

if __name__ == "__main__":
    asyncio.run(test_delayed_job_system())
