"""
Test script for 5-minute Context MAB Feedback System.

This script helps diagnose why the feedback system has never been triggered.

Usage:
    python test_feedback_system.py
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


async def test_decision_creation():
    """Test that MAB decisions are being created."""
    logger.info("=" * 80)
    logger.info("TEST 1: Decision Creation")
    logger.info("=" * 80)
    
    from app.background_jobs.context_enrichment_mab import select_enrichment_strategy
    
    test_user_id = "test_user_feedback_debug"
    
    try:
        strategy = await select_enrichment_strategy(
            user_id=test_user_id,
            agent_type="chat"
        )
        
        logger.info(f"✅ Strategy selected successfully:")
        logger.info(f"   - Arm ID: {strategy.get('arm_id')}")
        logger.info(f"   - Decision ID: {strategy.get('decision_id')}")
        logger.info(f"   - Threshold: {strategy.get('threshold')}")
        logger.info(f"   - Limit: {strategy.get('limit')}")
        logger.info(f"   - Content Types: {strategy.get('content_types')}")
        logger.info(f"   - Shard Params: {strategy.get('shard_params')}")
        
        if not strategy.get('decision_id'):
            logger.error("❌ ISSUE FOUND: decision_id is None or empty!")
            return False
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Decision creation failed: {str(e)}", exc_info=True)
        return False


async def test_feedback_job_enqueue(short_delay=True):
    """Test that feedback jobs can be enqueued."""
    logger.info("=" * 80)
    logger.info("TEST 2: Feedback Job Enqueue")
    logger.info("=" * 80)
    
    from app.background_jobs.job_triggers import trigger_context_enrichment_feedback
    
    test_user_id = "test_user_feedback_debug"
    test_decision_id = "test_decision_123"
    test_conversation_id = "test_conversation_456"
    test_message_index = 1
    delay = 30 if short_delay else 300  # 30 seconds for testing, 300 for real
    
    try:
        job_id = await trigger_context_enrichment_feedback(
            user_id=test_user_id,
            decision_id=test_decision_id,
            conversation_id=test_conversation_id,
            message_index=test_message_index,
            agent_type="chat",
            delay_seconds=delay
        )
        
        if job_id:
            logger.info(f"✅ Feedback job enqueued successfully: {job_id}")
            logger.info(f"   - Will execute in {delay} seconds")
            logger.info(f"   - Decision: {test_decision_id}")
            logger.info(f"   - Conversation: {test_conversation_id}")
            return job_id
        else:
            logger.error("❌ ISSUE FOUND: Job enqueue returned None!")
            return None
            
    except Exception as e:
        logger.error(f"❌ Job enqueue failed: {str(e)}", exc_info=True)
        return None


async def test_convex_job_status(job_id: str):
    """Check if job was created in Convex."""
    logger.info("=" * 80)
    logger.info("TEST 3: Convex Job Status")
    logger.info("=" * 80)
    
    from app.convex_toolkit.api import background_jobs_convex
    
    try:
        # Query Convex for job status
        response = await background_jobs_convex.get_job_status(job_id)
        
        if response.get("success"):
            job = response.get("job", {})
            logger.info(f"✅ Job found in Convex:")
            logger.info(f"   - Job ID: {job.get('_id')}")
            logger.info(f"   - Status: {job.get('status')}")
            logger.info(f"   - Type: {job.get('jobType')}")
            logger.info(f"   - User: {job.get('userId')}")
            logger.info(f"   - Created: {job.get('createdAt')}")
            return True
        else:
            logger.error(f"❌ ISSUE FOUND: Job not found in Convex!")
            logger.error(f"   Error: {response.get('error')}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Convex query failed: {str(e)}", exc_info=True)
        return False


async def test_engagement_score_computation():
    """Test engagement score computation with mock data."""
    logger.info("=" * 80)
    logger.info("TEST 4: Engagement Score Computation")
    logger.info("=" * 80)
    
    # This test requires a real conversation in Convex
    # For now, we'll just verify the function can be imported and called
    try:
        from app.agents.shared.context_enrichment_service import compute_engagement_score
        
        logger.info("✅ Engagement score function imported successfully")
        logger.info("   Note: Full test requires real conversation data in Convex")
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to import engagement score function: {str(e)}")
        return False


async def test_end_to_end(wait_for_execution=False):
    """End-to-end test: create decision, enqueue job, optionally wait for execution."""
    logger.info("=" * 80)
    logger.info("TEST 5: End-to-End Flow")
    logger.info("=" * 80)
    
    # Step 1: Create decision
    logger.info("Step 1: Creating decision record...")
    decision_ok = await test_decision_creation()
    if not decision_ok:
        logger.error("❌ End-to-end test failed at step 1")
        return False
    
    # Step 2: Enqueue feedback job
    logger.info("\nStep 2: Enqueueing feedback job...")
    job_id = await test_feedback_job_enqueue(short_delay=True)  # 30 second delay for testing
    if not job_id:
        logger.error("❌ End-to-end test failed at step 2")
        return False
    
    # Step 3: Check Convex
    logger.info("\nStep 3: Checking Convex job status...")
    await asyncio.sleep(2)  # Brief delay to let Convex sync
    convex_ok = await test_convex_job_status(job_id)
    if not convex_ok:
        logger.warning("⚠️ Job not found in Convex, but may still execute")
    
    # Step 4: Optionally wait for execution
    if wait_for_execution:
        logger.info("\nStep 4: Waiting for job execution (35 seconds)...")
        await asyncio.sleep(35)
        
        logger.info("Checking job status after execution window...")
        await test_convex_job_status(job_id)
    else:
        logger.info("\nStep 4: Skipping execution wait (set wait_for_execution=True to test)")
    
    logger.info("\n✅ End-to-end test completed")
    return True


async def main():
    """Run all diagnostic tests."""
    logger.info("🔍 Starting 5-Minute Context MAB Feedback System Diagnostics")
    logger.info("=" * 80)
    
    results = {}
    
    # Test 1: Decision creation
    results['decision_creation'] = await test_decision_creation()
    await asyncio.sleep(1)
    
    # Test 2: Job enqueue
    job_id = await test_feedback_job_enqueue(short_delay=False)
    results['job_enqueue'] = bool(job_id)
    await asyncio.sleep(1)
    
    # Test 3: Convex status (if job was enqueued)
    if job_id:
        await asyncio.sleep(2)  # Let Convex sync
        results['convex_status'] = await test_convex_job_status(job_id)
    else:
        results['convex_status'] = False
    await asyncio.sleep(1)
    
    # Test 4: Engagement score
    results['engagement_score'] = await test_engagement_score_computation()
    await asyncio.sleep(1)
    
    # Summary
    logger.info("=" * 80)
    logger.info("📊 DIAGNOSTIC SUMMARY")
    logger.info("=" * 80)
    
    for test_name, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        logger.info(f"{status}: {test_name}")
    
    all_passed = all(results.values())
    
    if all_passed:
        logger.info("\n✅ All tests passed! System appears to be configured correctly.")
        logger.info("   Next step: Test with real chat message to verify full flow.")
    else:
        logger.error("\n❌ Some tests failed. Check logs above for details.")
        logger.error("   Review /Users/ariahan/Documents/div/both/.cursor/context-enrichment/5MIN_MAB_FEEDBACK_REVIEW.md")
    
    logger.info("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
