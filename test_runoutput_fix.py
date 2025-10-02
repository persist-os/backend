#!/usr/bin/env python3
"""
Test script to verify RunOutput handling bug fix in crystal formation system.

This test verifies that the crystal formation system can properly extract
Crystal data from agent RunOutput objects without trying to access attributes
like .name, .crystal_type, etc. directly on the RunOutput.
"""

import sys
import os
sys.path.append('.')

from app.agents.persona_crystallization.crystal_formation.crystal_processor import (
    extract_crystal_data_from_agent_response,
    extract_crystals_list_from_agent_response
)
from app.models.crystal_models import Crystal

def test_runoutput_extraction():
    """Test that crystal data can be extracted from various RunOutput formats."""
    
    print("🔍 Testing RunOutput crystal extraction...")
    
    # Mock classes to simulate agent response structures
    class MockRunOutput:
        def __init__(self, content):
            self.content = content
            self.metadata = {"run_id": "test_123"}

    class MockCrystalListResponse:
        def __init__(self, crystals):
            self.crystals = crystals

    # Create test crystal with proper data types
    test_crystal = Crystal(
        user_id='test_user',
        crystal_id='test_id',
        name='Test Analytical Crystal',
        crystal_type='trait',
        dimension='analytical_thinking',
        description='A crystal representing analytical thinking patterns',
        core_insight='This person approaches problems methodically',
        detailed_analysis='Evidence shows consistent logical reasoning across situations',
        shardIds=['shard_001', 'shard_002'],
        confidence_score='high',
        evidence_strength='strong',
        consistency_rating='high',
        observation_count=5,
        time_span_days=30,
        created_at=1234567890,
        updated_at=1234567890,
        last_evolution=1234567890,
        tags=['analytical', 'methodical', 'logical'],
        behavioral_implications=['Prefers data-driven decisions', 'Takes time to analyze'],
        supporting_quotes=['I need to think about this', 'Let me analyze the data']
    )
    
    # Test 1: CrystalListResponse wrapper (most common format)
    print("\n📋 Test 1: CrystalListResponse wrapper")
    mock_response = MockCrystalListResponse([test_crystal])
    mock_run_output = MockRunOutput(mock_response)
    
    try:
        extracted = extract_crystal_data_from_agent_response(mock_run_output)
        print(f"   ✅ Successfully extracted crystal: '{extracted.name}'")
        print(f"   ✅ Crystal type: {extracted.crystal_type}")
        print(f"   ✅ Dimension: {extracted.dimension}")
        print(f"   ✅ Shard count: {len(extracted.shardIds)}")
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        return False
    
    # Test 2: Direct Crystal object in content
    print("\n📋 Test 2: Direct Crystal object")
    mock_run_output2 = MockRunOutput(test_crystal)
    
    try:
        extracted2 = extract_crystal_data_from_agent_response(mock_run_output2)
        print(f"   ✅ Successfully extracted crystal: '{extracted2.name}'")
        print(f"   ✅ Core insight: {extracted2.core_insight}")
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        return False
    
    # Test 3: Crystal as dictionary
    print("\n📋 Test 3: Crystal as dictionary")
    crystal_dict = test_crystal.dict()
    mock_run_output3 = MockRunOutput(crystal_dict)
    
    try:
        extracted3 = extract_crystal_data_from_agent_response(mock_run_output3)
        print(f"   ✅ Successfully extracted crystal: '{extracted3.name}'")
        print(f"   ✅ Evidence strength: {extracted3.evidence_strength}")
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        return False
    
    # Test 4: List extraction (for multiple crystals)
    print("\n📋 Test 4: Multiple crystals list extraction")
    test_crystal2 = Crystal(
        user_id='test_user',
        crystal_id='test_id_2',
        name='Test Creative Crystal',
        crystal_type='trait',
        dimension='creativity',
        description='A crystal representing creative thinking',
        core_insight='This person generates novel solutions',
        detailed_analysis='Shows innovative problem-solving approaches',
        shardIds=['shard_003', 'shard_004'],
        confidence_score='medium',
        evidence_strength='moderate',
        consistency_rating='medium',
        observation_count=3,
        time_span_days=15,
        created_at=1234567890,
        updated_at=1234567890,
        last_evolution=1234567890
    )
    
    mock_multi_response = MockCrystalListResponse([test_crystal, test_crystal2])
    mock_multi_output = MockRunOutput(mock_multi_response)
    
    try:
        extracted_list = extract_crystals_list_from_agent_response(mock_multi_output)
        print(f"   ✅ Successfully extracted {len(extracted_list)} crystals")
        for i, crystal in enumerate(extracted_list):
            print(f"      Crystal {i+1}: '{crystal.name}' ({crystal.crystal_type})")
    except Exception as e:
        print(f"   ❌ Failed: {e}")
        return False
    
    print("\n🎉 All RunOutput extraction tests passed!")
    print("✅ The bug has been fixed - crystal formation should now work correctly")
    return True

def test_error_handling():
    """Test error handling for invalid RunOutput formats."""
    
    print("\n🛡️  Testing error handling...")
    
    class MockRunOutput:
        def __init__(self, content):
            self.content = content
    
    # Test with None content
    try:
        extract_crystal_data_from_agent_response(MockRunOutput(None))
        print("   ❌ Should have failed with None content")
        return False
    except ValueError as e:
        print(f"   ✅ Properly handled None content: {e}")
    
    # Test with empty crystals list
    class MockEmptyResponse:
        def __init__(self):
            self.crystals = []
    
    try:
        extract_crystal_data_from_agent_response(MockRunOutput(MockEmptyResponse()))
        print("   ❌ Should have failed with empty crystals list")
        return False
    except ValueError as e:
        print(f"   ✅ Properly handled empty crystals: {e}")
    
    print("   ✅ Error handling works correctly")
    return True

if __name__ == "__main__":
    print("🔧 Testing RunOutput Bug Fix for Crystal Formation")
    print("=" * 60)
    
    success = True
    success &= test_runoutput_extraction()
    success &= test_error_handling()
    
    print("\n" + "=" * 60)
    if success:
        print("🎉 ALL TESTS PASSED!")
        print("✅ RunOutput handling bug has been comprehensively fixed")
        print("✅ Crystal formation should now work without attribute errors")
        sys.exit(0)
    else:
        print("❌ SOME TESTS FAILED!")
        print("🔧 Additional fixes may be needed")
        sys.exit(1)
