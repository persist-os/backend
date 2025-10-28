#!/usr/bin/env python3
"""
Test Cognitive Field Formation with Chaos Integration

This script tests the cognitive field formation process with chaos generation.
"""

import asyncio
import logging
import sys
import os

# Add the app directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_cognitive_field_formation():
    """Test cognitive field formation with chaos integration."""
    
    # Test user ID
    test_user_id = "test_user_123"
    
    # Test content
    test_content = """
    I've been thinking about my approach to problem-solving lately. 
    I notice I tend to jump into solutions quickly without fully understanding the problem.
    This has led to some mistakes, but also some unexpected breakthroughs.
    I'm learning to balance speed with thoroughness.
    """
    
    logger.info(f"Testing cognitive field formation for user: {test_user_id}")
    logger.info(f"Test content: {test_content[:100]}...")
    
    try:
        # Test cognitive field formation
        results = await process_intelligence(
            user_id=test_user_id,
            content=test_content,
            entity_types=["cognitive_field"],
            source_type="test",
            force_formation=True
        )
        
        logger.info(f"Results: {results}")
        
        # Check if cognitive fields were created
        cognitive_fields = results.get("cognitive_field", [])
        if cognitive_fields:
            logger.info(f"✅ Successfully created {len(cognitive_fields)} cognitive fields")
            for i, field in enumerate(cognitive_fields):
                logger.info(f"  Field {i+1}: {field.get('_id', 'No ID')}")
        else:
            logger.warning("❌ No cognitive fields were created")
        
        # Test shard extraction as well
        logger.info("\nTesting shard extraction...")
        shard_results = await process_intelligence(
            user_id=test_user_id,
            content=test_content,
            entity_types=["shard"],
            source_type="test"
        )
        
        shards = shard_results.get("shard", [])
        if shards:
            logger.info(f"✅ Successfully created {len(shards)} shards")
        else:
            logger.warning("❌ No shards were created")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Test failed: {e}", exc_info=True)
        return False

async def main():
    """Main test function."""
    logger.info("🧪 Starting Cognitive Field Formation Test")
    
    success = await test_cognitive_field_formation()
    
    if success:
        logger.info("✅ Test completed successfully!")
    else:
        logger.error("❌ Test failed!")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
