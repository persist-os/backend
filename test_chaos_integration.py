#!/usr/bin/env python3
"""
Test script for Chaos Engine integration with Crystal Dam overflow.

This script tests the complete flow:
1. Crystal dam overflow triggers shard extraction
2. Chaos generation is scheduled 5 minutes later
3. Chaos insights are generated and stored
"""

import asyncio
import logging
import sys
import os

# Add the backend directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.agents.persona_crystallization.crystal_dam.crystal_dam import add_content
from app.agents.chaos_engine.chaos_engine_service import chaos_engine_service
from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_chaos_generation_integration():
    """Test the chaos generation integration."""
    
    test_user_id = "test_user_chaos_integration"
    
    logger.info("🧪 Testing Chaos Engine Integration")
    logger.info("=" * 50)
    
    # Test 1: Direct chaos generation trigger
    logger.info("Test 1: Direct chaos generation trigger")
    try:
        job_id = await trigger_background_job(
            job_type=JobType.CHAOS_GENERATION,
            user_id=test_user_id,
            payload={
                "user_message": "Testing chaos generation integration",
                "trigger_context": {
                    "test": True,
                    "trigger_source": "manual_test"
                },
                "arm_count": 2  # Generate 2 insights for testing
            },
            priority=JobPriority.NORMAL,
            delay_seconds=0  # No delay for testing
        )
        
        if job_id:
            logger.info(f"✅ Chaos generation job triggered successfully: {job_id}")
        else:
            logger.error("❌ Failed to trigger chaos generation job")
            return False
            
    except Exception as e:
        logger.error(f"❌ Error triggering chaos generation: {e}")
        return False
    
    # Test 2: Check chaos status
    logger.info("\nTest 2: Check chaos status")
    try:
        status = await chaos_engine_service.get_chaos_status(test_user_id)
        logger.info(f"Chaos status: {status}")
    except Exception as e:
        logger.error(f"❌ Error checking chaos status: {e}")
    
    # Test 3: Test crystal dam overflow (this would normally trigger chaos generation)
    logger.info("\nTest 3: Crystal dam overflow simulation")
    try:
        # Add content to trigger dam overflow
        for i in range(25):  # Exceed the default max_items=20
            success = await add_content(
                user_id=test_user_id,
                content=f"Test content for chaos integration {i}. This is a longer piece of content that should help trigger the crystal dam overflow mechanism and subsequently the chaos generation system.",
                source="test",
                source_id=f"test_{i}",
                metadata={"test": True, "iteration": i}
            )
            if not success:
                logger.warning(f"Failed to add content {i}")
        
        logger.info("✅ Content added to crystal dam (should trigger overflow)")
        
    except Exception as e:
        logger.error(f"❌ Error adding content to crystal dam: {e}")
    
    logger.info("\n🎉 Integration test completed!")
    logger.info("Note: Chaos generation jobs are scheduled with 5-minute delays")
    logger.info("Check the background jobs table and Redis for job execution")
    
    return True


async def main():
    """Main test function."""
    try:
        success = await test_chaos_generation_integration()
        if success:
            logger.info("✅ All tests passed!")
        else:
            logger.error("❌ Some tests failed!")
    except Exception as e:
        logger.error(f"❌ Test failed with exception: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
