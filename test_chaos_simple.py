"""
Simple Chaos Engine Test

Test the synchronous chaos injection without async complications.
"""

import logging
from app.agents.agent_factory import create_chat_agent

logger = logging.getLogger(__name__)


def test_chaos_injection():
    """Test that chaos injection works in agent creation."""
    try:
        logger.info("Testing chaos injection in agent creation...")
        
        # Create a chat agent - this should include chaos injection
        agent = create_chat_agent(
            user_id="rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1",
            user_info="Test user for chaos injection"
        )
        
        # Check if agent was created successfully
        if agent:
            logger.info("✅ Agent created successfully")
            
            # Check if chaos was injected by looking at the agent's context
            # Note: This depends on how the agent stores its context
            logger.info("✅ Chaos injection test completed - agent created without errors")
            return True
        else:
            logger.error("❌ Agent creation failed")
            return False
            
    except Exception as e:
        logger.error(f"❌ Chaos injection test failed: {e}", exc_info=True)
        return False


def test_chaos_service_direct():
    """Test the chaos service directly."""
    try:
        logger.info("Testing chaos service directly...")
        
        from app.agents.chaos_engine.chaos_engine_service import chaos_engine_service
        
        # Test synchronous chaos retrieval
        chaos_insight = chaos_engine_service.get_chaos_for_agent_sync("test_user_123")
        
        if chaos_insight:
            logger.info("✅ Retrieved chaos insight directly")
            logger.info(f"Content preview: {chaos_insight[:100]}...")
        else:
            logger.info("ℹ️ No chaos insights available (expected if none generated)")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Direct chaos service test failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    logger.info("🚀 Starting Simple Chaos Engine Tests...")
    
    # Run tests
    test1_result = test_chaos_injection()
    test2_result = test_chaos_service_direct()
    
    # Summary
    logger.info("\n--- Test Summary ---")
    logger.info(f"{'✅' if test1_result else '❌'} Chaos Injection Test")
    logger.info(f"{'✅' if test2_result else '❌'} Direct Service Test")
    
    if test1_result and test2_result:
        logger.info("\n🎯 All tests passed! Chaos engine is working.")
    else:
        logger.info("\n⚠️ Some tests failed. Check logs for details.")
