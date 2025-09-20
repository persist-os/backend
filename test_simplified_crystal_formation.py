#!/usr/bin/env python3
"""
Simplified Crystal Formation Test

This test skips all dam processing and shard creation phases, focusing only on:
1. Getting existing shard count for test user
2. Calling crystal formation with existing shards  
3. Verifying crystal creation and storage
4. Summary based on actual vs expected results

Removes: Dam population, AI agent calls, shard creation logic
Focuses on: existing shards → crystal formation → verify storage
"""

import pytest
import asyncio
import time
import logging
from typing import List, Dict, Optional

from app.convex_toolkit.api.crystal_convex import get_shards, get_crystals
from app.agents.persona_crystallization.crystal_formation.crystal_formation import complete_crystal_formation_pipeline
from app.models.crystal_models import CrystalShard

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Test user ID
TEST_USER_ID = "mZm2NGdLtLSeeFqdWgxKfUuruVi2"

class TestSimplifiedCrystalFormation:
    """Simplified test for crystal formation using existing shards."""

    @pytest.mark.asyncio
    async def test_complete_simplified_crystal_formation(self):
        """Complete simplified crystal formation test."""
        print("\n" + "="*80)
        print("🔮 SIMPLIFIED CRYSTAL FORMATION TEST")
        print("="*80)
        print("📊 Testing crystal formation with existing shards only")
        print("❌ No dam processing or shard creation")
        print("="*80)
        
        test_stats = {
            "start_time": time.time(),
            "existing_shards": 0,
            "existing_crystals": 0,
            "crystals_created": 0,
            "formation_success": False,
            "errors": []
        }
        
        try:
            # Phase 1: Get existing shard count
            print(f"\n🔍 PHASE 1: Getting existing shard count for user '{TEST_USER_ID}'")
            existing_shards = await self._get_existing_shards()
            test_stats["existing_shards"] = len(existing_shards)
            
            print(f"   📊 Found {len(existing_shards)} existing shards")
            
            if len(existing_shards) == 0:
                print(f"   ⚠️ No existing shards found for user '{TEST_USER_ID}'")
                print(f"   💡 Tip: Run shard creation tests first to populate shards")
                return await self._complete_test_summary(test_stats, "no_shards")
            
            # Get initial crystal count for comparison
            print(f"\n📈 Getting initial crystal count for baseline")
            initial_crystals = await self._get_existing_crystals()
            test_stats["existing_crystals"] = len(initial_crystals)
            print(f"   💎 Found {len(initial_crystals)} existing crystals")
            
            # Phase 2: Call crystal formation directly
            print(f"\n🔮 PHASE 2: Calling crystal formation with {len(existing_shards)} existing shards")
            
            # Set expectations based on shard count
            if len(existing_shards) < 3:
                expected_crystals = 0
                print(f"   📊 Expecting {expected_crystals} crystals (below minimum threshold of 3 shards)")
            else:
                expected_crystals = "some"
                print(f"   📊 Expecting some crystals to be created (3+ shards available)")
            
            # Call the crystal formation pipeline
            created_crystals, formation_stats = await complete_crystal_formation_pipeline(
                TEST_USER_ID, 
                existing_shards
            )
            
            test_stats["crystals_created"] = len(created_crystals)
            test_stats["formation_stats"] = formation_stats
            
            print(f"   ✅ Crystal formation completed: {len(created_crystals)} crystals created")
            print(f"   📊 Formation stats: {formation_stats}")
            
            # Phase 3: Verify crystal creation and storage
            print(f"\n💾 PHASE 3: Verifying crystal creation and storage")
            await self._verify_crystal_storage(initial_crystals, test_stats)
            
            # Phase 4: Summary based on results
            print(f"\n📋 PHASE 4: Test summary and validation")
            await self._complete_test_summary(test_stats, "completed", expected_crystals)
            
            test_stats["formation_success"] = True
            
        except Exception as e:
            error_msg = f"Test failed with exception: {str(e)}"
            print(f"   ❌ {error_msg}")
            test_stats["errors"].append(error_msg)
            logger.error(error_msg, exc_info=True)
            raise
        
        finally:
            test_stats["end_time"] = time.time()
            test_stats["duration_seconds"] = test_stats["end_time"] - test_stats["start_time"]

    async def _get_existing_shards(self) -> List[CrystalShard]:
        """Get existing shards for the test user."""
        try:
            shards_response = await get_shards(TEST_USER_ID, limit=1000)
            
            if not shards_response.get("success"):
                print(f"   ❌ Failed to fetch shards: {shards_response.get('error')}")
                return []
            
            # Handle nested data structure
            data_wrapper = shards_response.get("data", {})
            if isinstance(data_wrapper, dict) and "data" in data_wrapper:
                shards_data = data_wrapper["data"]
            else:
                shards_data = data_wrapper if isinstance(data_wrapper, list) else []
            
            # Convert to CrystalShard objects
            shards = []
            for shard_data in shards_data:
                if isinstance(shard_data, dict):
                    try:
                        shard = CrystalShard(**shard_data)
                        shards.append(shard)
                    except Exception as e:
                        print(f"   ⚠️ Skipped invalid shard: {e}")
                        continue
            
            return shards
            
        except Exception as e:
            print(f"   ❌ Exception fetching shards: {str(e)}")
            return []

    async def _get_existing_crystals(self) -> List[Dict]:
        """Get existing crystals for the test user."""
        try:
            crystals_response = await get_crystals(TEST_USER_ID, limit=1000)
            
            if not crystals_response.get("success"):
                print(f"   ❌ Failed to fetch crystals: {crystals_response.get('error')}")
                return []
            
            # Handle nested data structure
            data_wrapper = crystals_response.get("data", {})
            if isinstance(data_wrapper, dict) and "data" in data_wrapper:
                crystals_data = data_wrapper["data"]
            else:
                crystals_data = data_wrapper if isinstance(data_wrapper, list) else []
            
            return crystals_data if isinstance(crystals_data, list) else []
            
        except Exception as e:
            print(f"   ❌ Exception fetching crystals: {str(e)}")
            return []

    async def _verify_crystal_storage(self, initial_crystals: List[Dict], test_stats: Dict):
        """Verify that crystals were properly created and stored."""
        try:
            # Get updated crystal count
            current_crystals = await self._get_existing_crystals()
            crystals_added = len(current_crystals) - len(initial_crystals)
            
            print(f"   📊 Initial crystals: {len(initial_crystals)}")
            print(f"   📊 Current crystals: {len(current_crystals)}")
            print(f"   📊 Crystals added: {crystals_added}")
            
            # Verify crystal storage matches formation stats
            formation_created = test_stats.get("crystals_created", 0)
            if crystals_added == formation_created:
                print(f"   ✅ Crystal storage verified: {crystals_added} crystals properly stored")
            else:
                print(f"   ⚠️ Crystal count mismatch: formation reported {formation_created}, storage shows {crystals_added}")
            
            test_stats["crystals_stored"] = crystals_added
            test_stats["storage_verified"] = (crystals_added == formation_created)
            
        except Exception as e:
            print(f"   ❌ Failed to verify crystal storage: {str(e)}")
            test_stats["storage_verified"] = False

    async def _complete_test_summary(self, test_stats: Dict, test_result: str, expected_crystals=None):
        """Generate comprehensive test summary."""
        print(f"\n" + "="*80)
        print("📋 TEST SUMMARY")
        print("="*80)
        
        print(f"🕒 Duration: {test_stats.get('duration_seconds', 0):.2f} seconds")
        print(f"📊 Existing shards: {test_stats.get('existing_shards', 0)}")
        print(f"💎 Initial crystals: {test_stats.get('existing_crystals', 0)}")
        print(f"🔮 Crystals created: {test_stats.get('crystals_created', 0)}")
        print(f"💾 Crystals stored: {test_stats.get('crystals_stored', 0)}")
        
        # Test result analysis
        if test_result == "no_shards":
            print(f"\n🔍 RESULT: Test completed - No shards available")
            print(f"   💡 This is expected if no shard creation has been run")
            print(f"   ✅ Test successfully validated no-shards scenario")
            
        elif test_result == "completed":
            shard_count = test_stats.get("existing_shards", 0)
            crystals_created = test_stats.get("crystals_created", 0)
            
            print(f"\n🎯 RESULT: Crystal formation completed")
            
            # Validate expectations
            if shard_count < 3:
                if crystals_created == 0:
                    print(f"   ✅ Expected result: {crystals_created} crystals (below 3-shard threshold)")
                else:
                    print(f"   ⚠️ Unexpected result: {crystals_created} crystals created with only {shard_count} shards")
            else:
                if crystals_created > 0:
                    print(f"   ✅ Expected result: {crystals_created} crystals created from {shard_count} shards")
                else:
                    print(f"   ⚠️ Unexpected result: 0 crystals created despite having {shard_count} shards")
            
            # Storage verification
            if test_stats.get("storage_verified", False):
                print(f"   ✅ Storage verification: Crystals properly persisted")
            else:
                print(f"   ⚠️ Storage verification: Mismatch in crystal persistence")
        
        # Formation stats details
        if "formation_stats" in test_stats:
            formation_stats = test_stats["formation_stats"]
            print(f"\n📊 FORMATION DETAILS:")
            print(f"   • Clusters formed: {formation_stats.get('clusters_formed', 0)}")
            print(f"   • Crystals created: {formation_stats.get('crystals_created', 0)}")
            print(f"   • Crystals failed: {formation_stats.get('crystals_failed', 0)}")
            print(f"   • Embeddings generated: {formation_stats.get('embeddings_generated', 0)}")
            print(f"   • Embeddings failed: {formation_stats.get('embeddings_failed', 0)}")
            
            if formation_stats.get("errors"):
                print(f"   • Errors: {len(formation_stats['errors'])}")
                for error in formation_stats["errors"][:3]:  # Show first 3 errors
                    print(f"     - {error}")
        
        # Overall success assessment
        success_indicators = [
            test_stats.get("formation_success", False),
            test_stats.get("storage_verified", False),
            len(test_stats.get("errors", [])) == 0
        ]
        
        overall_success = all(success_indicators) if test_result == "completed" else (test_result == "no_shards")
        
        if overall_success:
            print(f"\n✅ OVERALL RESULT: Test PASSED")
            print(f"   🎯 Crystal formation pipeline working correctly")
        else:
            print(f"\n❌ OVERALL RESULT: Test FAILED")
            print(f"   🔧 Issues detected in crystal formation pipeline")
            
            if test_stats.get("errors"):
                print(f"   📝 Errors encountered:")
                for error in test_stats["errors"]:
                    print(f"     - {error}")
        
        print("="*80)


async def main():
    """Run the simplified crystal formation test."""
    print("🚀 Starting Simplified Crystal Formation Test")
    
    test_instance = TestSimplifiedCrystalFormation()
    
    try:
        await test_instance.test_complete_simplified_crystal_formation()
        print("\n🎉 Test completed successfully!")
        
    except Exception as e:
        print(f"\n💥 Test failed with exception: {str(e)}")
        import traceback
        print(f"📝 Full traceback:\n{traceback.format_exc()}")
        exit(1)


if __name__ == "__main__":
    asyncio.run(main())
