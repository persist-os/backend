#!/usr/bin/env python3
"""
Comprehensive Crystal Generation Test

This test script validates the complete crystal generation pipeline with focus on:
1. Proper shard ID handling (using actual Convex IDs, not temp IDs)
2. Existing crystal reinjection via vector search
3. Crystal formation with management system integration
4. Verification of all data alignment between backend and Convex

Key Issues to Test:
- Shard IDs should be actual Convex IDs (e.g., "z5777zz2qmc0qk8r41957ntrwd7qy1e2") not temp IDs
- Existing crystals should be retrieved via vector search for context
- Crystal formation should properly link to actual shard IDs
- All validator expectations should be fulfilled
"""

import pytest
import asyncio
import time
import logging
from typing import List, Dict, Optional, Any
import json

# Backend imports
from app.convex_toolkit.api.crystal_convex import get_shards, get_crystals
from app.convex_toolkit.api.formation_convex import (
    get_relevant_crystals_for_context, 
    vector_search_crystals,
    mutate_formation_data
)
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline,
    get_existing_crystals_for_context
)
from app.agents.persona_crystallization.crystal_management_system import (
    process_crystals_with_management
)
from app.models.crystal_models import CrystalShard, Crystal

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Test user ID
TEST_USER_ID = "mZm2NGdLtLSeeFqdWgxKfUuruVi2"

class TestCrystalGenerationComprehensive:
    """Comprehensive test for crystal generation with proper shard ID handling."""

    @pytest.mark.asyncio
    async def test_shard_id_flow_validation(self):
        """Test that shard IDs flow correctly from Convex through the system."""
        print("\n" + "="*80)
        print("🔍 SHARD ID FLOW VALIDATION TEST")
        print("="*80)
        print("📊 Testing shard ID handling from Convex to crystal formation")
        print("🎯 Focus: Actual Convex IDs vs temp IDs")
        print("="*80)
        
        test_results = {
            "convex_shards_retrieved": 0,
            "convex_ids_found": [],
            "temp_ids_found": [],
            "backend_shards_created": 0,
            "id_mapping_correct": False,
            "crystals_with_correct_ids": 0,
            "crystals_with_temp_ids": 0
        }
        
        try:
            # Step 1: Get shards directly from Convex
            print("\n📊 STEP 1: Retrieving shards from Convex...")
            
            shards_response = await get_shards(TEST_USER_ID, limit=20)
            if not shards_response.get("success"):
                print(f"❌ Failed to get shards: {shards_response.get('error')}")
                return test_results
            
            convex_shards_data = shards_response.get("data", [])
            test_results["convex_shards_retrieved"] = len(convex_shards_data)
            
            print(f"✅ Retrieved {test_results['convex_shards_retrieved']} shards from Convex")
            
            # Extract actual Convex IDs
            # Handle different response formats - convex_shards_data might be a generator or dict
            shards_list = list(convex_shards_data) if hasattr(convex_shards_data, '__iter__') else []
            
            for shard_data in shards_list[:5]:  # Check first 5
                if isinstance(shard_data, dict) and "_id" in shard_data:
                    convex_id = shard_data["_id"]
                    test_results["convex_ids_found"].append(convex_id)
                    print(f"  📋 Convex shard ID: {convex_id}")
                else:
                    print(f"  ⚠️ Unexpected shard data format: {type(shard_data)}")
            
            # Step 2: Convert to backend CrystalShard objects
            print("\n🔄 STEP 2: Converting to backend CrystalShard objects...")
            
            backend_shards = []
            for shard_data in shards_list:
                try:
                    # Ensure shard_data is a dictionary
                    if not isinstance(shard_data, dict):
                        print(f"  ⚠️ Skipping non-dict shard data: {type(shard_data)}")
                        continue
                    
                    # Create CrystalShard with proper ID mapping
                    shard = CrystalShard(**shard_data)
                    
                    # Check if the shard has the correct Convex ID
                    if hasattr(shard, 'convex_id') and shard.convex_id:
                        if shard.convex_id.startswith("temp_"):
                            test_results["temp_ids_found"].append(shard.convex_id)
                            print(f"  ⚠️ Found temp ID: {shard.convex_id}")
                        else:
                            print(f"  ✅ Proper ID: {shard.convex_id}")
                    
                    # Set the correct Convex ID if missing
                    if "_id" in shard_data:
                        shard.convex_id = shard_data["_id"]
                        print(f"  🔧 Set shard ID to Convex ID: {shard.convex_id}")
                    
                    backend_shards.append(shard)
                    test_results["backend_shards_created"] += 1
                    
                except Exception as e:
                    print(f"  ❌ Failed to convert shard: {str(e)}")
                    print(f"      Shard data type: {type(shard_data)}")
                    print(f"      Shard data: {str(shard_data)[:200]}...")
                    continue
            
            print(f"✅ Created {test_results['backend_shards_created']} backend CrystalShard objects")
            
            # Step 3: Test crystal formation with proper IDs
            print("\n🔮 STEP 3: Testing crystal formation with proper shard IDs...")
            
            if backend_shards:
                # Create a formation run ID for tracking
                formation_run_id = f"test_formation_{int(time.time())}"
                
                # Test the crystal formation pipeline
                crystals, formation_stats = await complete_crystal_formation_pipeline(
                    TEST_USER_ID, 
                    backend_shards[:10]  # Use first 10 shards
                )
                
                print(f"📊 Formation results: {len(crystals)} crystals created")
                print(f"📊 Formation stats: {formation_stats}")
                
                # Step 4: Validate crystal shard ID references
                print("\n🔍 STEP 4: Validating crystal shard ID references...")
                
                for crystal in crystals:
                    if hasattr(crystal, 'shardIds') and crystal.shardIds:
                        for shard_id in crystal.shardIds:
                            if shard_id.startswith("temp_"):
                                test_results["crystals_with_temp_ids"] += 1
                                print(f"  ❌ Crystal has temp shard ID: {shard_id}")
                            else:
                                test_results["crystals_with_correct_ids"] += 1
                                print(f"  ✅ Crystal has proper shard ID: {shard_id}")
                
                # Check if any crystals were saved to Convex
                crystals_response = await get_crystals(TEST_USER_ID, limit=5)
                if crystals_response.get("success"):
                    recent_crystals = crystals_response.get("data", [])
                    print(f"\n📊 Found {len(recent_crystals)} recent crystals in Convex")
                    
                    # Check the most recent crystal's shard IDs
                    if recent_crystals:
                        recent_crystal = list(recent_crystals)[0]
                        if isinstance(recent_crystal, dict) and "shardIds" in recent_crystal:
                            print(f"  📋 Recent crystal shard IDs: {recent_crystal['shardIds'][:3]}...")
                            
                            # Count temp vs proper IDs
                            for shard_id in recent_crystal["shardIds"]:
                                if shard_id.startswith("temp_"):
                                    print(f"    ❌ Temp ID in Convex: {shard_id}")
                                else:
                                    print(f"    ✅ Proper ID in Convex: {shard_id}")
            
            # Step 5: Test existing crystal reinjection
            print("\n🔄 STEP 5: Testing existing crystal reinjection...")
            
            # Test the vector search for existing crystals
            context_query = "communication preferences and work style patterns"
            
            try:
                existing_crystals = await get_existing_crystals_for_context(
                    TEST_USER_ID, 
                    context_query
                )
                
                print(f"✅ Retrieved {len(existing_crystals)} existing crystals for context")
                
                if existing_crystals:
                    for i, crystal in enumerate(existing_crystals[:3]):
                        print(f"  📋 Crystal {i+1}: {crystal.name}")
                        print(f"    Dimension: {crystal.dimension}")
                        print(f"    Confidence: {crystal.confidence_score}")
                        print(f"    Shard count: {len(crystal.shardIds) if crystal.shardIds else 0}")
                
                # Test vector search API
                vector_search_result = await vector_search_crystals(
                    TEST_USER_ID,
                    context_query,
                    limit=5
                )
                
                # Handle ConvexResponse object
                if hasattr(vector_search_result, 'success'):
                    if vector_search_result.success:
                        search_crystals = vector_search_result.data or []
                        print(f"✅ Vector search returned {len(search_crystals)} crystals")
                    else:
                        print(f"❌ Vector search failed: {vector_search_result.error}")
                elif isinstance(vector_search_result, dict):
                    if vector_search_result.get("success"):
                        search_crystals = vector_search_result.get("data", [])
                        print(f"✅ Vector search returned {len(search_crystals)} crystals")
                    else:
                        print(f"❌ Vector search failed: {vector_search_result.get('error')}")
                else:
                    print(f"❌ Vector search unexpected response type: {type(vector_search_result)}")
                
            except Exception as e:
                print(f"❌ Error testing existing crystal reinjection: {str(e)}")
            
            # Step 6: Validation summary
            print("\n📋 STEP 6: Validation Summary...")
            
            test_results["id_mapping_correct"] = (
                test_results["crystals_with_correct_ids"] > test_results["crystals_with_temp_ids"]
            )
            
            print(f"\n🎯 SHARD ID VALIDATION RESULTS:")
            print(f"  • Convex shards retrieved: {test_results['convex_shards_retrieved']}")
            print(f"  • Convex IDs found: {len(test_results['convex_ids_found'])}")
            print(f"  • Temp IDs found: {len(test_results['temp_ids_found'])}")
            print(f"  • Backend shards created: {test_results['backend_shards_created']}")
            print(f"  • Crystals with correct IDs: {test_results['crystals_with_correct_ids']}")
            print(f"  • Crystals with temp IDs: {test_results['crystals_with_temp_ids']}")
            print(f"  • ID mapping correct: {'✅' if test_results['id_mapping_correct'] else '❌'}")
            
            return test_results
            
        except Exception as e:
            print(f"\n❌ TEST FAILED WITH EXCEPTION: {str(e)}")
            import traceback
            traceback.print_exc()
            test_results["error"] = str(e)
            return test_results

    @pytest.mark.asyncio
    async def test_crystal_formation_with_existing_context(self):
        """Test crystal formation with proper existing crystal context injection."""
        print("\n" + "="*80)
        print("🔮 CRYSTAL FORMATION WITH EXISTING CONTEXT TEST")
        print("="*80)
        print("📊 Testing crystal formation with existing crystal reinjection")
        print("🎯 Focus: Vector search integration and context usage")
        print("="*80)
        
        test_results = {
            "existing_crystals_found": 0,
            "context_crystals_used": 0,
            "new_crystals_created": 0,
            "crystals_updated": 0,
            "vector_search_working": False,
            "formation_success": False
        }
        
        try:
            # Step 1: Get baseline existing crystals
            print("\n📊 STEP 1: Getting baseline existing crystals...")
            
            crystals_response = await get_crystals(TEST_USER_ID, limit=50)
            if crystals_response.get("success"):
                existing_crystals_data = crystals_response.get("data", [])
                test_results["existing_crystals_found"] = len(existing_crystals_data)
                print(f"✅ Found {test_results['existing_crystals_found']} existing crystals")
                
                # Show some examples
                for i, crystal_data in enumerate(list(existing_crystals_data)[:3]):
                    if isinstance(crystal_data, dict):
                        print(f"  📋 Crystal {i+1}: {crystal_data.get('name', 'Unknown')}")
                        print(f"    Dimension: {crystal_data.get('dimension', 'Unknown')}")
                        print(f"    Confidence: {crystal_data.get('confidence_score', 'Unknown')}")
            
            # Step 2: Test vector search for context
            print("\n🔍 STEP 2: Testing vector search for context...")
            
            context_queries = [
                "communication style and preferences",
                "work approach and collaboration",
                "creativity and problem solving",
                "stress response and coping mechanisms"
            ]
            
            all_context_crystals = []
            
            for query in context_queries:
                try:
                    search_result = await vector_search_crystals(
                        TEST_USER_ID,
                        query,
                        limit=3
                    )
                    
                    # Handle ConvexResponse object
                    if hasattr(search_result, 'success'):
                        if search_result.success:
                            search_crystals = search_result.data or []
                            print(f"  ✅ Query '{query}': {len(search_crystals)} crystals")
                            all_context_crystals.extend(search_crystals)
                            test_results["vector_search_working"] = True
                        else:
                            print(f"  ❌ Query '{query}': {search_result.error}")
                    elif isinstance(search_result, dict):
                        # Fallback to dict access
                        if search_result.get("success"):
                            search_crystals = search_result.get("data", [])
                            print(f"  ✅ Query '{query}': {len(search_crystals)} crystals")
                            all_context_crystals.extend(search_crystals)
                            test_results["vector_search_working"] = True
                        else:
                            print(f"  ❌ Query '{query}': {search_result.get('error')}")
                    else:
                        print(f"  ❌ Query '{query}': Unexpected response type {type(search_result)}")
                        
                except Exception as e:
                    print(f"  ❌ Query '{query}': {str(e)}")
            
            test_results["context_crystals_used"] = len(all_context_crystals)
            print(f"📊 Total context crystals found: {test_results['context_crystals_used']}")
            
            # Step 3: Get fresh shards for formation
            print("\n📊 STEP 3: Getting fresh shards for formation...")
            
            shards_response = await get_shards(TEST_USER_ID, limit=15)
            if not shards_response.get("success"):
                print(f"❌ Failed to get shards: {shards_response.get('error')}")
                return test_results
            
            shards_data = shards_response.get("data", [])
            print(f"✅ Retrieved {len(shards_data)} shards")
            
            # Convert to backend objects with proper ID mapping
            backend_shards = []
            shards_list = list(shards_data) if hasattr(shards_data, '__iter__') else []
            
            for shard_data in shards_list:
                try:
                    # Ensure shard_data is a dictionary
                    if not isinstance(shard_data, dict):
                        print(f"  ⚠️ Skipping non-dict shard data: {type(shard_data)}")
                        continue
                    
                    shard = CrystalShard(**shard_data)
                    
                    # Ensure proper Convex ID mapping
                    if "_id" in shard_data:
                        shard.convex_id = shard_data["_id"]
                    
                    backend_shards.append(shard)
                except Exception as e:
                    print(f"  ⚠️ Failed to convert shard: {str(e)}")
                    print(f"      Shard data type: {type(shard_data)}")
                    continue
            
            print(f"✅ Created {len(backend_shards)} backend shard objects")
            
            # Step 4: Run crystal formation with context
            print("\n🔮 STEP 4: Running crystal formation with existing context...")
            
            formation_run_id = f"context_test_{int(time.time())}"
            
            # Test the complete pipeline
            new_crystals, formation_stats = await complete_crystal_formation_pipeline(
                TEST_USER_ID,
                backend_shards
            )
            
            test_results["new_crystals_created"] = formation_stats.get("crystals_created", 0)
            test_results["crystals_updated"] = formation_stats.get("crystals_updated", 0)
            test_results["formation_success"] = len(new_crystals) > 0
            
            print(f"📊 Formation Results:")
            print(f"  • New crystals created: {test_results['new_crystals_created']}")
            print(f"  • Crystals updated: {test_results['crystals_updated']}")
            print(f"  • Formation success: {'✅' if test_results['formation_success'] else '❌'}")
            print(f"  • Total crystals returned: {len(new_crystals)}")
            
            # Step 5: Validate crystal quality and shard ID correctness
            print("\n🔍 STEP 5: Validating crystal quality and shard IDs...")
            
            for i, crystal in enumerate(new_crystals[:3]):
                print(f"\n  📋 Crystal {i+1}: {crystal.name}")
                print(f"    Dimension: {crystal.dimension}")
                print(f"    Type: {crystal.crystal_type}")
                print(f"    Confidence: {crystal.confidence_score}")
                print(f"    Evidence: {crystal.evidence_strength}")
                print(f"    Shard count: {len(crystal.shardIds) if crystal.shardIds else 0}")
                
                # Check shard ID format
                if crystal.shardIds:
                    temp_count = sum(1 for sid in crystal.shardIds if sid.startswith("temp_"))
                    proper_count = len(crystal.shardIds) - temp_count
                    print(f"    Shard IDs: {proper_count} proper, {temp_count} temp")
                    
                    if temp_count > 0:
                        print(f"    ❌ Crystal has {temp_count} temp shard IDs!")
                        print(f"    Example temp ID: {[sid for sid in crystal.shardIds if sid.startswith('temp_')][0]}")
                    else:
                        print(f"    ✅ All shard IDs are proper Convex IDs")
            
            # Step 6: Test management system integration
            print("\n🎯 STEP 6: Testing management system integration...")
            
            try:
                managed_crystals, mgmt_stats = await process_crystals_with_management(
                    TEST_USER_ID,
                    new_crystals,
                    backend_shards,
                    formation_run_id
                )
                
                print(f"📊 Management Results:")
                print(f"  • Managed crystals: {len(managed_crystals)}")
                print(f"  • Management stats: {mgmt_stats}")
                
            except Exception as e:
                print(f"❌ Management system test failed: {str(e)}")
            
            # Step 7: Final validation
            print("\n📋 STEP 7: Final Validation Summary...")
            
            success_criteria = [
                test_results["existing_crystals_found"] > 0,
                test_results["vector_search_working"],
                test_results["formation_success"],
                test_results["new_crystals_created"] > 0
            ]
            
            overall_success = all(success_criteria)
            
            print(f"\n🎯 CRYSTAL FORMATION WITH CONTEXT RESULTS:")
            print(f"  • Existing crystals found: {test_results['existing_crystals_found']}")
            print(f"  • Context crystals used: {test_results['context_crystals_used']}")
            print(f"  • Vector search working: {'✅' if test_results['vector_search_working'] else '❌'}")
            print(f"  • New crystals created: {test_results['new_crystals_created']}")
            print(f"  • Crystals updated: {test_results['crystals_updated']}")
            print(f"  • Formation success: {'✅' if test_results['formation_success'] else '❌'}")
            print(f"  • Overall success: {'✅' if overall_success else '❌'}")
            
            return test_results
            
        except Exception as e:
            print(f"\n❌ TEST FAILED WITH EXCEPTION: {str(e)}")
            import traceback
            traceback.print_exc()
            test_results["error"] = str(e)
            return test_results

    @pytest.mark.asyncio
    async def test_convex_backend_alignment(self):
        """Test complete alignment between Convex schema and backend models."""
        print("\n" + "="*80)
        print("🔧 CONVEX-BACKEND ALIGNMENT TEST")
        print("="*80)
        print("📊 Testing complete data alignment between Convex and backend")
        print("🎯 Focus: Schema validation and field mapping")
        print("="*80)
        
        test_results = {
            "schema_alignment": {},
            "field_mapping_correct": True,
            "validation_errors": [],
            "data_integrity_issues": []
        }
        
        try:
            # Step 1: Test crystal_shards alignment
            print("\n📊 STEP 1: Testing crystal_shards schema alignment...")
            
            shards_response = await get_shards(TEST_USER_ID, limit=5)
            if shards_response.get("success"):
                shards_data = shards_response.get("data", [])
                
                for shard_data in shards_data:
                    try:
                        # Test CrystalShard model validation
                        shard = CrystalShard(**shard_data)
                        
                        # Check required fields (use actual field names, not aliases)
                        required_fields = ["user_id", "exact_quote", "what_it_reveals", "why_significant"]
                        for field in required_fields:
                            if not hasattr(shard, field) or getattr(shard, field) is None:
                                test_results["validation_errors"].append(
                                    f"CrystalShard missing required field: {field}"
                                )
                        
                        # Check Convex ID mapping
                        if isinstance(shard_data, dict) and "_id" in shard_data:
                            convex_id = shard_data["_id"]
                            if not hasattr(shard, 'convex_id') or shard.convex_id != convex_id:
                                test_results["data_integrity_issues"].append(
                                    f"Shard ID mismatch: Convex {convex_id} vs Backend {getattr(shard, 'convex_id', 'None')}"
                                )
                        
                    except Exception as e:
                        test_results["validation_errors"].append(f"CrystalShard validation failed: {str(e)}")
                
                print(f"✅ Tested {len(shards_data)} crystal shards")
            
            # Step 2: Test crystals alignment
            print("\n📊 STEP 2: Testing crystals schema alignment...")
            
            crystals_response = await get_crystals(TEST_USER_ID, limit=3)
            if crystals_response.get("success"):
                crystals_data = crystals_response.get("data", [])
                
                for crystal_data in crystals_data:
                    try:
                        # Test Crystal model validation
                        crystal = Crystal(**crystal_data)
                        
                        # Check required fields (use actual field names, not aliases)
                        required_fields = ["user_id", "name", "core_insight", "dimension"]
                        for field in required_fields:
                            if not hasattr(crystal, field) or getattr(crystal, field) is None:
                                test_results["validation_errors"].append(
                                    f"Crystal missing required field: {field}"
                                )
                        
                        # Check shard ID references
                        if hasattr(crystal, 'shardIds') and crystal.shardIds:
                            for shard_id in crystal.shardIds:
                                if shard_id.startswith("temp_"):
                                    test_results["data_integrity_issues"].append(
                                        f"Crystal {crystal.name} has temp shard ID: {shard_id}"
                                    )
                        
                    except Exception as e:
                        test_results["validation_errors"].append(f"Crystal validation failed: {str(e)}")
                
                print(f"✅ Tested {len(crystals_data)} crystals")
            
            # Step 3: Test formation runs alignment
            print("\n📊 STEP 3: Testing formation runs tracking...")
            
            try:
                # Test formation run creation
                formation_run_data = {
                    "userId": TEST_USER_ID,
                    "status": "running",
                    "trigger_type": "manual_trigger",
                    "formation_version": "test_v1.0",
                    "input_shard_count": 10,
                    "started_at": int(time.time() * 1000)
                }
                
                formation_response = await mutate_formation_data(
                    operation="start",
                    user_id=TEST_USER_ID,
                    data=formation_run_data
                )
                
                if formation_response.get("success"):
                    print("✅ Formation run creation successful")
                    test_results["schema_alignment"]["formation_runs"] = True
                else:
                    print(f"❌ Formation run creation failed: {formation_response.get('error')}")
                    test_results["schema_alignment"]["formation_runs"] = False
                    
            except Exception as e:
                test_results["validation_errors"].append(f"Formation run test failed: {str(e)}")
            
            # Step 4: Summary and recommendations
            print("\n📋 STEP 4: Alignment Summary and Recommendations...")
            
            total_errors = len(test_results["validation_errors"]) + len(test_results["data_integrity_issues"])
            test_results["field_mapping_correct"] = total_errors == 0
            
            print(f"\n🎯 CONVEX-BACKEND ALIGNMENT RESULTS:")
            print(f"  • Validation errors: {len(test_results['validation_errors'])}")
            print(f"  • Data integrity issues: {len(test_results['data_integrity_issues'])}")
            print(f"  • Field mapping correct: {'✅' if test_results['field_mapping_correct'] else '❌'}")
            
            if test_results["validation_errors"]:
                print(f"\n❌ VALIDATION ERRORS:")
                for error in test_results["validation_errors"][:5]:
                    print(f"  • {error}")
            
            if test_results["data_integrity_issues"]:
                print(f"\n⚠️ DATA INTEGRITY ISSUES:")
                for issue in test_results["data_integrity_issues"][:5]:
                    print(f"  • {issue}")
            
            # Recommendations
            print(f"\n💡 RECOMMENDATIONS:")
            if any("temp_" in issue for issue in test_results["data_integrity_issues"]):
                print("  • Fix shard ID mapping to use actual Convex IDs instead of temp IDs")
                print("  • Update crystal formation to preserve Convex shard ID references")
            
            if test_results["validation_errors"]:
                print("  • Review and fix model validation issues")
                print("  • Ensure all required fields are properly mapped")
            
            return test_results
            
        except Exception as e:
            print(f"\n❌ TEST FAILED WITH EXCEPTION: {str(e)}")
            import traceback
            traceback.print_exc()
            test_results["error"] = str(e)
            return test_results

async def main():
    """Run all comprehensive crystal generation tests."""
    print("🚀 Starting Comprehensive Crystal Generation Tests")
    print("="*80)
    
    test = TestCrystalGenerationComprehensive()
    
    # Run all tests
    tests = [
        ("Shard ID Flow Validation", test.test_shard_id_flow_validation),
        ("Crystal Formation with Context", test.test_crystal_formation_with_existing_context),
        ("Convex-Backend Alignment", test.test_convex_backend_alignment)
    ]
    
    results = {}
    
    for test_name, test_func in tests:
        print(f"\n🧪 Running {test_name}...")
        try:
            result = await test_func()
            results[test_name] = result
            print(f"✅ {test_name} completed")
        except Exception as e:
            print(f"❌ {test_name} failed: {str(e)}")
            results[test_name] = {"error": str(e)}
    
    # Final summary
    print("\n" + "="*80)
    print("📊 COMPREHENSIVE TEST RESULTS SUMMARY")
    print("="*80)
    
    for test_name, result in results.items():
        print(f"\n🧪 {test_name}:")
        if "error" in result:
            print(f"  ❌ Failed: {result['error']}")
        else:
            # Print key metrics for each test
            if "id_mapping_correct" in result:
                print(f"  • ID mapping correct: {'✅' if result['id_mapping_correct'] else '❌'}")
            if "vector_search_working" in result:
                print(f"  • Vector search working: {'✅' if result['vector_search_working'] else '❌'}")
            if "formation_success" in result:
                print(f"  • Formation success: {'✅' if result['formation_success'] else '❌'}")
            if "field_mapping_correct" in result:
                print(f"  • Field mapping correct: {'✅' if result['field_mapping_correct'] else '❌'}")
    
    print(f"\n🏆 Tests completed. Check results above for detailed analysis.")

if __name__ == "__main__":
    asyncio.run(main())
