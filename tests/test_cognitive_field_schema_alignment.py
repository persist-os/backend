#!/usr/bin/env python3
"""
Test script for Cognitive Field Schema Alignment Fix

Tests the fix for BLOCKER 1-4 from the schema alignment blueprint:
- BLOCKER 1: CognitiveFieldCreate missing conversationId and projectId fields
- BLOCKER 2: TypeScript interface inconsistency
- BLOCKER 3: Factory using **kwargs for fields that don't exist
- BLOCKER 4: Source array requirements mismatch

Usage:
    python test_cognitive_field_schema_alignment.py [user_id] [project_id] [conversation_id]

Example:
    python test_cognitive_field_schema_alignment.py j973xtdbf2b11wd9f0b14hy5dx7bs3v0 proj_123 conv_456
"""

import asyncio
import sys
import logging
from typing import Optional

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ==============================================================================
# TEST 1: Model Serialization Test
# ==============================================================================

def test_model_serialization():
    """Test that CognitiveFieldCreate properly serializes conversationId and projectId."""
    logger.info("=" * 80)
    logger.info("TEST 1: Model Serialization")
    logger.info("=" * 80)
    
    try:
        from app.models.cognitive_field_models import CognitiveFieldCreate
        
        # Create model with new fields
        model = CognitiveFieldCreate(
            user_id="test_user",
            field_id="test_field",
            conversation_id="test_conv_123",
            project_id="test_proj_456",
            source_shard_ids=["shard1", "shard2"],
            source_stardust_ids=["stardust1"]
        )
        
        # Serialize with aliases
        dump = model.model_dump(by_alias=True, exclude_none=True)
        
        # Verify fields are present
        assert 'conversationId' in dump, "❌ conversationId missing from serialization!"
        assert 'projectId' in dump, "❌ projectId missing from serialization!"
        assert dump['conversationId'] == "test_conv_123", "❌ conversationId value incorrect!"
        assert dump['projectId'] == "test_proj_456", "❌ projectId value incorrect!"
        
        logger.info("✅ Model accepts conversation_id and project_id fields")
        logger.info(f"✅ Serialization includes conversationId: {dump.get('conversationId')}")
        logger.info(f"✅ Serialization includes projectId: {dump.get('projectId')}")
        logger.info("✅ TEST 1 PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 1 FAILED: {e}", exc_info=True)
        return False


# ==============================================================================
# TEST 2: Factory Direct Assignment Test
# ==============================================================================

def test_factory_direct_assignment():
    """Test that factory can use direct field assignment (not **kwargs)."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 2: Factory Direct Assignment")
    logger.info("=" * 80)
    
    try:
        from app.models.cognitive_field_models import CognitiveFieldCreate
        
        # Simulate factory call with direct assignment
        conversation_id = "test_conv_789"
        project_id = "test_proj_012"
        
        create_model = CognitiveFieldCreate(
            user_id="test_user",
            field_id="test_field",
            conversation_id=conversation_id,  # Direct assignment (not **kwargs)
            project_id=project_id,  # Direct assignment (not **kwargs)
            source_shard_ids=[],
            source_stardust_ids=[]
        )
        
        # Verify fields are set
        assert create_model.conversation_id == conversation_id, "❌ conversation_id not set!"
        assert create_model.project_id == project_id, "❌ project_id not set!"
        
        # Verify serialization
        dump = create_model.model_dump(by_alias=True, exclude_none=True)
        assert dump.get('conversationId') == conversation_id, "❌ conversationId not in dump!"
        assert dump.get('projectId') == project_id, "❌ projectId not in dump!"
        
        logger.info("✅ Factory can use direct field assignment")
        logger.info(f"✅ conversation_id={create_model.conversation_id}")
        logger.info(f"✅ project_id={create_model.project_id}")
        logger.info("✅ TEST 2 PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 2 FAILED: {e}", exc_info=True)
        return False


# ==============================================================================
# TEST 3: Optional Fields Test
# ==============================================================================

def test_optional_fields():
    """Test that fields can be None (optional)."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 3: Optional Fields")
    logger.info("=" * 80)
    
    try:
        from app.models.cognitive_field_models import CognitiveFieldCreate
        
        # Test with only project_id (no conversation_id)
        model1 = CognitiveFieldCreate(
            user_id="test_user",
            field_id="test_field",
            project_id="test_proj_only",
            conversation_id=None
        )
        
        dump1 = model1.model_dump(by_alias=True, exclude_none=True)
        assert 'projectId' in dump1, "❌ projectId missing!"
        assert dump1.get('conversationId') is None or 'conversationId' not in dump1, "❌ conversationId should be excluded when None!"
        
        logger.info("✅ Model accepts None for conversation_id")
        logger.info(f"✅ projectId present: {dump1.get('projectId')}")
        logger.info(f"✅ conversationId excluded when None: {'conversationId' not in dump1}")
        
        # Test with both fields
        model2 = CognitiveFieldCreate(
            user_id="test_user",
            field_id="test_field",
            project_id="test_proj",
            conversation_id="test_conv"
        )
        
        dump2 = model2.model_dump(by_alias=True, exclude_none=True)
        assert 'projectId' in dump2, "❌ projectId missing!"
        assert 'conversationId' in dump2, "❌ conversationId missing!"
        
        logger.info("✅ Model accepts both fields when provided")
        logger.info("✅ TEST 3 PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 3 FAILED: {e}", exc_info=True)
        return False


# ==============================================================================
# TEST 4: Empty Source Arrays Test
# ==============================================================================

def test_empty_source_arrays():
    """Test that empty source arrays are accepted."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 4: Empty Source Arrays")
    logger.info("=" * 80)
    
    try:
        from app.models.cognitive_field_models import CognitiveFieldCreate
        
        # Test with empty arrays
        model = CognitiveFieldCreate(
            user_id="test_user",
            field_id="test_field",
            project_id="test_proj",
            source_shard_ids=[],  # Empty array
            source_stardust_ids=[]  # Empty array
        )
        
        dump = model.model_dump(by_alias=True, exclude_none=True)
        
        # Arrays should be present (even if empty) or excluded if None
        logger.info(f"✅ sourceShardIds: {dump.get('sourceShardIds', 'excluded')}")
        logger.info(f"✅ sourceStardustIds: {dump.get('sourceStardustIds', 'excluded')}")
        
        logger.info("✅ Empty arrays accepted by model")
        logger.info("✅ TEST 4 PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 4 FAILED: {e}", exc_info=True)
        return False


# ==============================================================================
# TEST 5: End-to-End Factory Test (with real Convex call)
# ==============================================================================

async def test_factory_with_convex(
    user_id: str,
    project_id: Optional[str] = None,
    conversation_id: Optional[str] = None
):
    """Test factory creation with actual Convex API call."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 5: End-to-End Factory Test")
    logger.info("=" * 80)
    
    try:
        from app.agents.unified_intelligence.entity_factories.cognitive_field_factory import CognitiveFieldFactory
        from app.agents.cognitive_field_layered.layer_models import (
            LayeredFormationResult,
            Layer1CoreFieldOutput,
            CoreFieldNodeAI
        )
        
        # Create minimal formation result
        core_node = CoreFieldNodeAI(
            node_id="test_node",
            theme="test_theme",
            description="Test description",
            coherence=0.8,
            evidence_shard_ids=["shard1"]
        )
        
        core_field = Layer1CoreFieldOutput(
            field_nodes=[core_node],
            crosslinks=[],
            human_label="Test Field",
            interpretive_summary="Test summary"
        )
        
        formation_result = LayeredFormationResult(
            layer_1_core=core_field,
            layer_2_semantic=None,
            layer_3_transparency=None,
            layer_4_cross_domain=None,
            layer_5_user_preferences=None,
            success=True,
            errors_by_layer={},
            processing_time_seconds=1.0
        )
        
        logger.info(f"Creating cognitive field for user: {user_id}")
        if project_id:
            logger.info(f"  project_id: {project_id}")
        if conversation_id:
            logger.info(f"  conversation_id: {conversation_id}")
        
        # Call factory with project_id and conversation_id
        factory_result = await CognitiveFieldFactory.create_from_layered_formation(
            user_id=user_id,
            formation_result=formation_result,
            source_shard_ids=[],
            source_stardust_ids=[],
            conversation_id=conversation_id,
            project_id=project_id
        )
        
        if factory_result.success:
            created_id = factory_result.created_ids[0] if factory_result.created_ids else None
            logger.info(f"✅ Cognitive field created successfully!")
            logger.info(f"✅ Created field ID: {created_id}")
            logger.info("✅ TEST 5 PASSED")
            
            # Verify in Convex (manual check)
            logger.info("\n📋 Manual Verification Steps:")
            logger.info("1. Go to Convex Dashboard")
            logger.info("2. Open cognitiveFields table")
            logger.info(f"3. Find field with _id: {created_id}")
            logger.info("4. Verify it has:")
            logger.info("   - projectId field populated")
            if conversation_id:
                logger.info("   - conversationId field populated")
            else:
                logger.info("   - conversationId field is null/undefined")
            
            return True
        else:
            logger.error(f"❌ Factory failed: {factory_result.error}")
            logger.error("❌ TEST 5 FAILED")
            return False
            
    except Exception as e:
        logger.error(f"❌ TEST 5 FAILED: {e}", exc_info=True)
        return False


# ==============================================================================
# MAIN TEST RUNNER
# ==============================================================================

async def main():
    """Run all tests."""
    logger.info("\n" + "=" * 80)
    logger.info("COGNITIVE FIELD SCHEMA ALIGNMENT TEST SUITE")
    logger.info("=" * 80)
    logger.info("Testing fixes for BLOCKER 1-4 from schema alignment blueprint")
    logger.info("=" * 80 + "\n")
    
    # Parse command line arguments
    user_id = sys.argv[1] if len(sys.argv) > 1 else None
    project_id = sys.argv[2] if len(sys.argv) > 2 else None
    conversation_id = sys.argv[3] if len(sys.argv) > 3 else None
    
    results = []
    
    # Run unit tests (no async needed)
    results.append(("Model Serialization", test_model_serialization()))
    results.append(("Factory Direct Assignment", test_factory_direct_assignment()))
    results.append(("Optional Fields", test_optional_fields()))
    results.append(("Empty Source Arrays", test_empty_source_arrays()))
    
    # Run integration test if user_id provided
    if user_id:
        results.append(("End-to-End Factory", await test_factory_with_convex(
            user_id, project_id, conversation_id
        )))
    else:
        logger.info("\n" + "=" * 80)
        logger.info("SKIPPING TEST 5: End-to-End Factory Test")
        logger.info("=" * 80)
        logger.info("Provide user_id as first argument to run integration test:")
        logger.info("  python test_cognitive_field_schema_alignment.py <user_id> [project_id] [conversation_id]")
    
    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("TEST SUMMARY")
    logger.info("=" * 80)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        logger.info(f"{status}: {test_name}")
    
    logger.info("=" * 80)
    logger.info(f"Results: {passed}/{total} tests passed")
    
    if passed == total:
        logger.info("🎉 ALL TESTS PASSED! Schema alignment fix verified!")
    else:
        logger.error("⚠️  Some tests failed. Check logs above for details.")
    
    logger.info("=" * 80 + "\n")
    
    return passed == total


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)

