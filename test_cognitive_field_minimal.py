#!/usr/bin/env python3
"""
Test script for Cognitive Field Minimal Implementation

Usage:
    python test_cognitive_field_minimal.py <user_id>

This script tests the revolutionary minimal approach for cognitive field formation.
"""

import asyncio
import sys
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_minimal_cognitive_field(user_id: str):
    """Test the minimal cognitive field formation."""
    from app.agents.unified_intelligence.intelligence_agent import intelligence_agent
    
    logger.info(f"🚀 Testing minimal cognitive field formation for user: {user_id}")
    
    try:
        result = await intelligence_agent.process_content_minimal(
            user_id=user_id,
            content=""  # Will use existing shards
        )
        
        logger.info("\n" + "="*80)
        logger.info("TEST RESULTS")
        logger.info("="*80)
        logger.info(f"Success: {result.success}")
        logger.info(f"Processing Time: {result.processing_time:.2f}s")
        logger.info(f"Error: {result.error}")
        logger.info(f"Metadata: {result.metadata}")
        
        if result.success:
            logger.info(f"\n✅ COGNITIVE FIELD CREATED!")
            logger.info(f"Number of fields: {len(result.entities)}")
            for entity in result.entities:
                logger.info(f"  - Field ID: {entity['_id']}")
                logger.info(f"    Type: {entity['type']}")
            
            logger.info("\n🎯 Next Steps:")
            logger.info("1. Go to Convex Dashboard")
            logger.info("2. Open cognitiveFields table")
            logger.info("3. Find the field ID above")
            logger.info("4. Verify it has:")
            logger.info("   - field_nodes with cognitive patterns")
            logger.info("   - human_label (short name)")
            logger.info("   - interpretive_summary (plain English)")
            logger.info("   - trace_links pointing to source shards")
            logger.info("   - embeddings in semantic_metadata")
        else:
            logger.error(f"\n❌ COGNITIVE FIELD CREATION FAILED")
            logger.error(f"Error: {result.error}")
            logger.error("\n🔍 Troubleshooting:")
            logger.error("1. Check if user has shards in Convex")
            logger.error("2. Verify Convex HTTP URL is configured")
            logger.error("3. Check logs for detailed error messages")
        
        logger.info("="*80 + "\n")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Test failed with exception: {e}", exc_info=True)
        return None


async def test_background_job(user_id: str):
    """Test via background job executor."""
    from app.background_jobs.executors.cognitive_field_formation import execute_cognitive_field_formation
    
    logger.info(f"🚀 Testing background job for user: {user_id}")
    
    payload = {
        "content": "",
        "use_minimal": True
    }
    
    try:
        result = await execute_cognitive_field_formation(user_id, payload)
        
        logger.info("\n" + "="*80)
        logger.info("BACKGROUND JOB TEST RESULTS")
        logger.info("="*80)
        logger.info(f"Success: {result.get('success')}")
        logger.info(f"Fields Created: {result.get('fields_created')}")
        logger.info(f"Field IDs: {result.get('field_ids')}")
        logger.info(f"Error: {result.get('error')}")
        logger.info("="*80 + "\n")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Background job test failed: {e}", exc_info=True)
        return None


async def main():
    """Main test runner."""
    if len(sys.argv) < 2:
        print("Usage: python test_cognitive_field_minimal.py <user_id>")
        print("\nExample:")
        print("  python test_cognitive_field_minimal.py j973xtdbf2b11wd9f0b14hy5dx7bs3v0")
        sys.exit(1)
    
    user_id = sys.argv[1]
    
    logger.info("\n🎯 COGNITIVE FIELD MINIMAL IMPLEMENTATION TEST")
    logger.info("=" * 80)
    logger.info("This script tests the revolutionary minimal approach")
    logger.info("=" * 80 + "\n")
    
    # Test 1: Direct intelligence agent call
    logger.info("📋 TEST 1: Direct Intelligence Agent")
    logger.info("-" * 80)
    result1 = await test_minimal_cognitive_field(user_id)
    
    # Test 2: Background job executor
    logger.info("\n📋 TEST 2: Background Job Executor")
    logger.info("-" * 80)
    result2 = await test_background_job(user_id)
    
    # Summary
    logger.info("\n" + "="*80)
    logger.info("TEST SUMMARY")
    logger.info("="*80)
    
    if result1 and result1.success:
        logger.info("✅ Direct intelligence agent: PASSED")
    else:
        logger.info("❌ Direct intelligence agent: FAILED")
    
    if result2 and result2.get('success'):
        logger.info("✅ Background job executor: PASSED")
    else:
        logger.info("❌ Background job executor: FAILED")
    
    logger.info("="*80 + "\n")
    
    if (result1 and result1.success) or (result2 and result2.get('success')):
        logger.info("🎉 THE REVOLUTION IS WORKING! 🚀")
        logger.info("After 103949343 attempts, we finally saved to Convex!")
    else:
        logger.info("🔧 Still troubleshooting... Check logs for details.")


if __name__ == "__main__":
    asyncio.run(main())

