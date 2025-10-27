"""
Chaos Engine Test

Comprehensive end-to-end test to verify chaos engine functionality.
Tests generation, storage, and retrieval with real Redis.
"""

import asyncio
import logging
from app.agents.chaos_engine import chaos_engine_service, chaos_generation_service
from app.agents.chaos_engine.models import ChaosGenerationRequest
from app.agents.agent_factory import create_chat_agent

logger = logging.getLogger(__name__)


async def test_chaos_generation():
    """Test chaos generation functionality."""
    try:
        logger.info("Testing chaos generation...")
        
        # Test chaos generation with real user ID
        request = ChaosGenerationRequest(
            user_id="rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1",
            user_message="artificial intelligence and creativity",
            trigger_context={"trigger_type": "test", "source": "manual_test"},
            arm_count=3  # Generate 3 insights
        )
        
        insights = await chaos_generation_service.generate_chaos_for_user(request)
        
        if insights:
            logger.info(f"✅ Generated {len(insights)} chaos insights")
            for i, insight in enumerate(insights, 1):
                logger.info(f"  {i}. {insight.arm_name}: {insight.content[:100]}...")
            return True
        else:
            logger.warning("❌ No chaos insights generated")
            return False
        
    except Exception as e:
        logger.error(f"❌ Chaos generation test failed: {e}", exc_info=True)
        return False


async def test_chaos_storage():
    """Test that chaos insights are stored in Redis."""
    try:
        logger.info("Testing chaos storage in Redis...")
        
        from app.agents.chaos_engine.redis_storage import chaos_redis_storage
        
        # Check how many insights are stored
        available_count = await chaos_redis_storage.get_available_chaos_count("rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1")
        
        logger.info(f"✅ Found {available_count} chaos insights in Redis")
        
        if available_count > 0:
            # Get a sample insight to verify storage
            sample_insight = await chaos_redis_storage.get_random_chaos_insight("rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1")
            if sample_insight:
                logger.info(f"✅ Sample insight retrieved: {sample_insight.arm_name}")
                logger.info(f"   Content: {sample_insight.content[:100]}...")
                return True
            else:
                logger.warning("❌ Could not retrieve sample insight")
                return False
        else:
            logger.warning("❌ No insights found in Redis")
            return False
        
    except Exception as e:
        logger.error(f"❌ Chaos storage test failed: {e}", exc_info=True)
        return False


async def test_chaos_retrieval():
    """Test chaos retrieval functionality."""
    try:
        logger.info("Testing chaos retrieval...")
        
        # Test async chaos retrieval
        chaos_insight = await chaos_engine_service.get_chaos_for_agent("rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1")
        
        if chaos_insight:
            logger.info("✅ Retrieved chaos insight (async)")
            logger.info(f"  Content: {chaos_insight[:200]}...")
        else:
            logger.info("ℹ️ No chaos insights available (expected if none generated)")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Chaos retrieval test failed: {e}", exc_info=True)
        return False


def test_chaos_injection_sync():
    """Test synchronous chaos injection in agent creation."""
    try:
        logger.info("Testing synchronous chaos injection...")
        
        # Test synchronous chaos retrieval
        chaos_insight = chaos_engine_service.get_chaos_for_agent_sync("rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1")
        
        if chaos_insight:
            logger.info("✅ Retrieved chaos insight (sync)")
            logger.info(f"  Content: {chaos_insight[:200]}...")
        else:
            logger.info("ℹ️ No chaos insights available for sync retrieval")
        
        # Test agent creation with chaos injection
        logger.info("Testing agent creation with chaos injection...")
        agent = create_chat_agent(
            user_id="rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1",
            user_info="Test user for chaos injection"
        )
        
        if agent:
            logger.info("✅ Agent created successfully with potential chaos injection")
            return True
        else:
            logger.error("❌ Agent creation failed")
            return False
        
    except Exception as e:
        logger.error(f"❌ Sync chaos injection test failed: {e}", exc_info=True)
        return False


async def test_chaos_status():
    """Test chaos status functionality."""
    try:
        logger.info("Testing chaos status...")
        
        # Test chaos status
        status = await chaos_engine_service.get_chaos_status("rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1")
        
        logger.info(f"✅ Chaos status: {status}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Chaos status test failed: {e}", exc_info=True)
        return False


async def test_redis_direct():
    """Test direct Redis access to verify chaos storage."""
    try:
        logger.info("Testing direct Redis access...")
        
        from app.rate_limiter.redis_client import get_redis_client
        
        redis_client = await get_redis_client()
        if not redis_client:
            logger.error("❌ Could not get Redis client")
            return False
        
        # Check for chaos keys
        chaos_keys = await redis_client.keys("chaos_insight:rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1:*")
        logger.info(f"✅ Found {len(chaos_keys)} chaos keys in Redis")
        
        if chaos_keys:
            # Get a sample key
            sample_key = chaos_keys[0]
            sample_data = await redis_client.get(sample_key)
            
            if sample_data:
                import json
                insight_data = json.loads(sample_data)
                logger.info(f"✅ Sample Redis data: {insight_data.get('arm_name', 'Unknown')}")
                logger.info(f"   Content: {insight_data.get('content', '')[:100]}...")
                return True
            else:
                logger.warning("❌ Could not retrieve sample data from Redis")
                return False
        else:
            logger.warning("❌ No chaos keys found in Redis")
            return False
        
    except Exception as e:
        logger.error(f"❌ Direct Redis test failed: {e}", exc_info=True)
        return False


async def run_all_tests():
    """Run all chaos engine tests."""
    logger.info("🚀 Starting Comprehensive Chaos Engine Tests...")
    logger.info("Using real user ID: rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1")
    
    tests = [
        ("Chaos Generation", test_chaos_generation),
        ("Chaos Storage", test_chaos_storage),
        ("Direct Redis Access", test_redis_direct),
        ("Chaos Retrieval (Async)", test_chaos_retrieval),
        ("Chaos Injection (Sync)", test_chaos_injection_sync),
        ("Chaos Status", test_chaos_status)
    ]
    
    results = []
    
    for test_name, test_func in tests:
        logger.info(f"\n--- {test_name} Test ---")
        try:
            if asyncio.iscoroutinefunction(test_func):
                result = await test_func()
            else:
                result = test_func()
            results.append((test_name, result))
            logger.info(f"{'✅' if result else '❌'} {test_name}: {'PASSED' if result else 'FAILED'}")
        except Exception as e:
            logger.error(f"❌ {test_name}: ERROR - {e}")
            results.append((test_name, False))
    
    # Summary
    logger.info("\n--- Test Summary ---")
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        logger.info(f"{'✅' if result else '❌'} {test_name}")
    
    logger.info(f"\n🎯 Results: {passed}/{total} tests passed")
    
    if passed == total:
        logger.info("🎉 All tests passed! Chaos engine is working perfectly!")
    else:
        logger.info("⚠️ Some tests failed. Check logs for details.")
    
    return passed == total


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run tests
    asyncio.run(run_all_tests())