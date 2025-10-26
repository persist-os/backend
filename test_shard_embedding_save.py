#!/usr/bin/env python3
"""
Simple test to verify shard creation with embeddings using real backend and Convex.
No mocking - calls actual services to verify the complete flow.
"""

import asyncio
import logging
import sys
import os
from typing import Dict, Any

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def test_shard_creation_with_embeddings():
    """Test creating a single shard with embeddings using real services."""
    
    # Test user ID (you can change this to a real user ID)
    test_user_id = "test_user_12345"
    
    # Simple test content
    test_content = """
    This is a test conversation about productivity and time management.
    I've been struggling with focus lately and need to find better ways to organize my work.
    Maybe I should try the Pomodoro technique or use a task management app.
    """
    
    logger.info(f"🧪 Starting shard creation test for user: {test_user_id}")
    logger.info(f"📝 Test content: {test_content[:100]}...")
    
    try:
        # Import the shard processing function
        from app.agents.persona_crystallization.shard_formation.shard_agent import process_content_to_shards
        
        logger.info("🔄 Processing content to shards...")
        
        # Process the content into shards
        shard_results = await process_content_to_shards(
            user_id=test_user_id,
            content=test_content,
            source_type="conversation",  # Using string instead of enum
            extraction_method="pattern_synthesis",  # Using string instead of enum
            source_ids=["test_source_123"],
            source="test_conversation",
            conversation_id="test_conv_123"
        )
        
        logger.info(f"✅ Shard processing complete. Results: {len(shard_results)} shards")
        
        if not shard_results:
            logger.error("❌ No shards were created!")
            return False
        
        # Check each shard result
        for i, (convex_id, shard) in enumerate(shard_results):
            logger.info(f"📊 Shard {i+1}:")
            logger.info(f"   - Convex ID: {convex_id}")
            logger.info(f"   - Title: {getattr(shard, 'title', 'No title')}")
            logger.info(f"   - Content: {getattr(shard, 'content', 'No content')[:100]}...")
            logger.info(f"   - Dimension: {getattr(shard, 'dimension', 'No dimension')}")
            
            # Now check if the embedding was actually stored
            logger.info(f"🔍 Checking if embedding exists for shard {convex_id}...")
            
            from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
            
            embedding_check = await get_embeddings_by_content_ids(
                user_id=test_user_id,
                content_type="shard",
                content_ids=[convex_id]
            )
            
            if embedding_check.success and embedding_check.data:
                embeddings = embedding_check.data
                logger.info(f"✅ Embedding found! Count: {len(embeddings)}")
                
                for embedding in embeddings:
                    logger.info(f"   - Embedding ID: {embedding.get('id', 'No ID')}")
                    logger.info(f"   - Title: {embedding.get('title', 'No title')}")
                    logger.info(f"   - Content preview: {embedding.get('content', 'No content')[:100]}...")
                    logger.info(f"   - Vector dimension: {len(embedding.get('embedding', []))}")
                    logger.info(f"   - Created at: {embedding.get('createdAt', 'No timestamp')}")
            else:
                logger.error(f"❌ No embedding found for shard {convex_id}")
                logger.error(f"   - Check response success: {embedding_check.success}")
                logger.error(f"   - Check response error: {embedding_check.error}")
                logger.error(f"   - Check response data: {embedding_check.data}")
                return False
        
        logger.info("🎉 All shards have embeddings! Test passed.")
        return True
        
    except Exception as e:
        logger.error(f"❌ Test failed with error: {str(e)}", exc_info=True)
        return False

async def test_direct_embedding_generation():
    """Test direct embedding generation to isolate the issue."""
    
    test_user_id = "test_user_12345"
    test_content_id = "test_content_12345"
    test_title = "Test Shard Title"
    test_content = "This is test content for embedding generation."
    
    logger.info(f"🧪 Testing direct embedding generation...")
    
    try:
        from app.agents.shared_services.embedding_service import generate_content_embedding
        
        logger.info("🔄 Generating embedding directly...")
        
        result = await generate_content_embedding(
            user_id=test_user_id,
            content_id=test_content_id,
            content_type="shard",
            title=test_title,
            content=test_content,
            store_in_db=True,
            metadata={"test": True}
        )
        
        logger.info(f"📊 Direct embedding result:")
        logger.info(f"   - Success: {result.success}")
        logger.info(f"   - Error: {result.error}")
        logger.info(f"   - Data: {result.data}")
        
        if result.success:
            logger.info("✅ Direct embedding generation successful!")
            
            # Check if it was actually stored
            from app.convex_toolkit.api.vector_search_convex import get_embeddings_by_content_ids
            
            check_result = await get_embeddings_by_content_ids(
                user_id=test_user_id,
                content_type="shard",
                content_ids=[test_content_id]
            )
            
            logger.info(f"🔍 Storage check result:")
            logger.info(f"   - Success: {check_result.success}")
            logger.info(f"   - Error: {check_result.error}")
            logger.info(f"   - Data count: {len(check_result.data) if check_result.data else 0}")
            
            if check_result.success and check_result.data:
                logger.info("✅ Embedding was successfully stored!")
                return True
            else:
                logger.error("❌ Embedding was not stored!")
                return False
        else:
            logger.error(f"❌ Direct embedding generation failed: {result.error}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Direct embedding test failed: {str(e)}", exc_info=True)
        return False

async def main():
    """Run both tests."""
    logger.info("🚀 Starting shard embedding tests...")
    
    # Test 1: Direct embedding generation
    logger.info("\n" + "="*60)
    logger.info("TEST 1: Direct Embedding Generation")
    logger.info("="*60)
    
    direct_test_passed = await test_direct_embedding_generation()
    
    # Test 2: Full shard creation with embeddings
    logger.info("\n" + "="*60)
    logger.info("TEST 2: Full Shard Creation with Embeddings")
    logger.info("="*60)
    
    shard_test_passed = await test_shard_creation_with_embeddings()
    
    # Summary
    logger.info("\n" + "="*60)
    logger.info("TEST SUMMARY")
    logger.info("="*60)
    logger.info(f"Direct embedding test: {'✅ PASSED' if direct_test_passed else '❌ FAILED'}")
    logger.info(f"Shard creation test: {'✅ PASSED' if shard_test_passed else '❌ FAILED'}")
    
    if direct_test_passed and shard_test_passed:
        logger.info("🎉 All tests passed! Embeddings are working correctly.")
    else:
        logger.error("💥 Some tests failed. Check the logs above for details.")
    
    return direct_test_passed and shard_test_passed

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
