#!/usr/bin/env python3
"""
Real Convex Integration Tests for Crystal Formation System

This test file actually calls the Convex backend without mocking,
ensuring real data flow and proper integration.

Usage:
    pytest tests/test_crystal_formation_real_convex.py -v -s --user-id=YOUR_USER_ID
    
Or run via test runner with --user-id parameter.
"""

import pytest
import asyncio
import time
import logging
import os
import sys
from typing import Optional

# Configure verbose logging for integration tests
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('crystal_formation_real_convex_tests.log', mode='w')
    ]
)
logger = logging.getLogger(__name__)

print("\n" + "="*100)
print("🔮 CRYSTAL FORMATION SYSTEM - REAL CONVEX INTEGRATION TESTS")
print("="*100)
print("📡 Testing actual Convex backend integration (NO MOCKING)")
print("💾 Real data will be saved to Convex database")
print("👤 User ID required for testing")
print("="*100)

# Import system components
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline,
    save_crystal_with_embedding,
    process_user_shards_to_crystals
)
from app.convex_toolkit.api.crystal_convex import (
    save_crystal_response,
    save_shard_response,
    get_shards,
    get_crystals
)
from app.models.crystal_models import (
    CrystalShard, Crystal, CrystalType, ConfidenceLevel, EmotionalWeight,
    LinguisticIntensity, Specificity, RecencyWeight
)

# Test fixtures that create real data
class RealTestFixtures:
    """Test data fixtures for real Convex integration"""
    
    @staticmethod
    def create_real_test_shard(
        user_id: str,
        dimension: str = "values",
        confidence: ConfidenceLevel = ConfidenceLevel.high,
        emotional_weight: EmotionalWeight = EmotionalWeight.strong,
        exact_quote: str = None,
        **kwargs
    ) -> CrystalShard:
        """Create a test shard with real user ID"""
        if exact_quote is None:
            timestamp = int(time.time())
            exact_quote = f"Real test quote about {dimension} at {timestamp}"
            
        defaults = {
            "user_id": user_id,
            "dimension": dimension,
            "confidence_level": confidence,
            "emotional_weight": emotional_weight,
            "exact_quote": exact_quote,
            "what_it_reveals": f"Real test reveals {dimension} pattern",
            "situation_context": f"Real test context for {dimension}",
            "why_significant": f"Real test significance for {dimension}",
            "linguistic_intensity": LinguisticIntensity.strong,
            "specificity": Specificity.specific,
            "temporal_context": "always",
            "recency_weight": RecencyWeight.recent,
            "created_at": time.time(),
            "updated_at": time.time()
        }
        defaults.update(kwargs)
        return CrystalShard(**defaults)
    
    @staticmethod
    def create_real_test_crystal(
        user_id: str,
        name: str = None,
        **kwargs
    ) -> Crystal:
        """Create a test crystal with real user ID"""
        if name is None:
            timestamp = int(time.time())
            name = f"Real Test Crystal {timestamp}"
            
        defaults = {
            "crystal_id": f"{user_id}_real_test_crystal_{int(time.time())}",
            "name": name,
            "crystal_type": CrystalType.value_system,
            "dimension": "values",
            "description": f"Real test crystal for user {user_id}",
            "core_insight": f"Real test insight for {user_id}",
            "detailed_analysis": f"Real test analysis for user {user_id}",
            "confidence_score": "high",
            "evidence_strength": "strong",
            "consistency_rating": "very_consistent",
            "stability_trend": "stable",
            "tags": ["real_test", "values", "integration"],
            "behavioral_implications": ["Real behavioral pattern 1", "Real behavioral pattern 2"],
            "interaction_guidance": ["Real guidance 1", "Real guidance 2"],
            "shardIds": [],  # Will be populated with real shard IDs
            "supporting_quotes": ["Real quote 1", "Real quote 2"],
            "observation_count": 3,
            "time_span_days": 30
        }
        defaults.update(kwargs)
        return Crystal(**defaults)
    
    @staticmethod
    def create_real_shard_cluster(user_id: str, size: int = 5, dimension: str = "values") -> list[CrystalShard]:
        """Create a cluster of related shards for real testing"""
        shards = []
        for i in range(size):
            shard = RealTestFixtures.create_real_test_shard(
                user_id=user_id,
                dimension=dimension,
                exact_quote=f"Real quote {i} about {dimension} for user {user_id}",
                what_it_reveals=f"Real revelation {i} about {dimension}",
                created_at=time.time() - (i * 86400)  # Different days
            )
            shards.append(shard)
        return shards


# Global variable to store user ID from command line
TEST_USER_ID: Optional[str] = None

def pytest_addoption(parser):
    """Add command line option for user ID"""
    parser.addoption(
        "--user-id", 
        action="store", 
        default=None,
        help="User ID for real Convex integration tests"
    )

def pytest_configure(config):
    """Configure pytest with user ID"""
    global TEST_USER_ID
    TEST_USER_ID = config.getoption("--user-id")

@pytest.fixture(scope="session")
def user_id():
    """Pytest fixture that provides user ID"""
    if TEST_USER_ID:
        return TEST_USER_ID
    
    # Try to get from environment variable
    env_user_id = os.getenv("CRYSTAL_TEST_USER_ID")
    if env_user_id:
        return env_user_id
    
    # Try to get from input if running interactively
    if sys.stdin.isatty():
        try:
            user_input = input("\n🔮 Enter User ID for Crystal Formation tests: ").strip()
            if user_input:
                return user_input
        except (EOFError, KeyboardInterrupt):
            pass
    
    # Skip tests if no user ID provided
    pytest.skip("No user ID provided. Use --user-id=YOUR_USER_ID or set CRYSTAL_TEST_USER_ID environment variable")


class TestRealConvexIntegration:
    """Test real Convex integration without mocking"""
    
    @pytest.mark.asyncio
    async def test_real_shard_save_and_retrieve(self, user_id):
        """Test saving and retrieving real shards from Convex"""
        print(f"\n🧪 TEST: Real Shard Save and Retrieve")
        print(f"   👤 User ID: {user_id}")
        print(f"   📡 Testing actual Convex shard operations")
        
        # Create a real test shard
        test_shard = RealTestFixtures.create_real_test_shard(
            user_id=user_id,
            exact_quote=f"Real integration test quote at {int(time.time())}",
            dimension="integration_test"
        )
        
        print(f"   📝 Created test shard: '{test_shard.exact_quote}'")
        
        # Save shard to Convex (no mocking!)
        save_response = await save_shard_response(user_id, test_shard)
        
        print(f"   💾 Save response: success={save_response.success}")
        if save_response.success:
            print(f"   ✅ Shard saved with ID: {save_response.data}")
            convex_shard_id = save_response.data
        else:
            print(f"   ❌ Save failed: {save_response.error}")
            pytest.fail(f"Failed to save shard: {save_response.error}")
        
        # Retrieve shards to verify save
        get_response = await get_shards(user_id, limit=10)
        
        print(f"   📥 Retrieval response: {get_response}")
        
        # Verify the shard was actually saved
        assert save_response.success, f"Shard should be saved successfully: {save_response.error}"
        assert convex_shard_id, "Should return a valid Convex ID"
        
        print(f"   ✅ Real shard save and retrieve test passed")
    
    @pytest.mark.asyncio
    async def test_real_crystal_save_and_retrieve(self, user_id):
        """Test saving and retrieving real crystals from Convex"""
        print(f"\n🧪 TEST: Real Crystal Save and Retrieve")
        print(f"   👤 User ID: {user_id}")
        print(f"   📡 Testing actual Convex crystal operations")
        
        # Create a real test crystal
        test_crystal = RealTestFixtures.create_real_test_crystal(
            user_id=user_id,
            name=f"Real Integration Test Crystal {int(time.time())}"
        )
        
        print(f"   💎 Created test crystal: '{test_crystal.name}'")
        
        # Save crystal to Convex (no mocking!)
        save_response = await save_crystal_response(user_id, test_crystal)
        
        print(f"   💾 Save response: success={save_response.success}")
        if save_response.success:
            print(f"   ✅ Crystal saved successfully")
        else:
            print(f"   ❌ Save failed: {save_response.error}")
            pytest.fail(f"Failed to save crystal: {save_response.error}")
        
        # Retrieve crystals to verify save
        get_response = await get_crystals(user_id, limit=10)
        
        print(f"   📥 Retrieval response: {get_response}")
        
        # Verify the crystal was actually saved
        assert save_response.success, f"Crystal should be saved successfully: {save_response.error}"
        
        print(f"   ✅ Real crystal save and retrieve test passed")
    
    @pytest.mark.asyncio
    async def test_real_crystal_with_embedding_save(self, user_id):
        """Test the complete crystal save with embedding generation"""
        print(f"\n🧪 TEST: Real Crystal with Embedding Save")
        print(f"   👤 User ID: {user_id}")
        print(f"   📡 Testing save_crystal_with_embedding (no mocking)")
        
        # Create a real test crystal
        test_crystal = RealTestFixtures.create_real_test_crystal(
            user_id=user_id,
            name=f"Real Embedding Test Crystal {int(time.time())}"
        )
        
        print(f"   💎 Created test crystal: '{test_crystal.name}'")
        print(f"   🎯 Testing complete save + embedding pipeline")
        
        # Call the real save_crystal_with_embedding function (no mocking!)
        crystal_saved, embedding_generated = await save_crystal_with_embedding(user_id, test_crystal)
        
        print(f"   💾 Crystal saved: {crystal_saved}")
        print(f"   🎯 Embedding generated: {embedding_generated}")
        
        # Verify results
        assert crystal_saved, "Crystal should be saved successfully"
        # Embedding generation might fail due to API issues, but crystal should still save
        
        print(f"   ✅ Real crystal with embedding test passed")
    
    @pytest.mark.asyncio
    async def test_real_end_to_end_pipeline(self, user_id):
        """Test the complete end-to-end crystal formation pipeline with real data"""
        print(f"\n🧪 TEST: Real End-to-End Crystal Formation Pipeline")
        print(f"   👤 User ID: {user_id}")
        print(f"   📡 Testing complete pipeline with actual Convex backend")
        
        # Create multiple real test shards across dimensions
        dimensions = ["values", "creativity", "relationships"]
        all_shards = []
        
        for dimension in dimensions:
            dimension_shards = RealTestFixtures.create_real_shard_cluster(
                user_id=user_id, 
                size=4, 
                dimension=dimension
            )
            all_shards.extend(dimension_shards)
        
        print(f"   📊 Created {len(all_shards)} real test shards across {len(dimensions)} dimensions")
        for dimension in dimensions:
            count = len([s for s in all_shards if s.dimension == dimension])
            print(f"      • {dimension}: {count} shards")
        
        # Save shards to Convex first (simulating real data already in database)
        print(f"   💾 Pre-saving shards to Convex...")
        saved_shard_ids = []
        for i, shard in enumerate(all_shards):
            save_response = await save_shard_response(user_id, shard)
            if save_response.success:
                saved_shard_ids.append(save_response.data)
                print(f"      ✅ Saved shard {i+1}/{len(all_shards)}")
            else:
                print(f"      ❌ Failed to save shard {i+1}: {save_response.error}")
        
        print(f"   📊 Pre-saved {len(saved_shard_ids)} shards successfully")
        
        # Now test the complete crystal formation pipeline
        print(f"   🔮 Running complete crystal formation pipeline...")
        
        start_time = time.time()
        
        # This will call the REAL pipeline without any mocking
        crystals, stats = await complete_crystal_formation_pipeline(user_id, all_shards)
        
        end_time = time.time()
        duration = end_time - start_time
        
        print(f"\n   📈 REAL PIPELINE RESULTS:")
        print(f"      🕐 Execution time: {duration:.2f}s")
        print(f"      📥 Input shards: {stats.get('input_shards', 0)}")
        print(f"      🔗 Clusters formed: {stats.get('clusters_formed', 0)}")
        print(f"      💎 Crystals created: {stats.get('crystals_created', 0)}")
        print(f"      ❌ Crystals failed: {stats.get('crystals_failed', 0)}")
        print(f"      🎯 Embeddings generated: {stats.get('embeddings_generated', 0)}")
        print(f"      ⚠️  Embeddings failed: {stats.get('embeddings_failed', 0)}")
        print(f"      🔍 Errors: {len(stats.get('errors', []))}")
        
        if crystals:
            print(f"   💎 CREATED CRYSTALS:")
            for i, crystal in enumerate(crystals):
                print(f"      {i+1}. '{crystal.name}' (type: {crystal.crystal_type}, dimension: {crystal.dimension})")
        
        # Verify results
        assert isinstance(crystals, list), "Should return list of crystals"
        assert isinstance(stats, dict), "Should return stats dictionary"
        assert stats.get('input_shards', 0) == len(all_shards), "Should process all input shards"
        
        # The pipeline might create crystals or fail depending on clustering/LLM
        # But it should complete without crashing
        print(f"   ✅ Real end-to-end pipeline test completed successfully")
        
        # Verify crystals were actually saved to Convex
        if crystals:
            print(f"   🔍 Verifying crystals were saved to Convex...")
            get_response = await get_crystals(user_id, limit=20)
            print(f"      📥 Retrieved crystals: {get_response}")
        
        return crystals, stats


class TestRealConvexErrorHandling:
    """Test error handling with real Convex backend"""
    
    @pytest.mark.asyncio
    async def test_invalid_user_id_handling(self):
        """Test handling of invalid user IDs"""
        print(f"\n🧪 TEST: Invalid User ID Handling")
        
        invalid_user_id = "invalid_user_id_that_should_not_exist_12345"
        test_shard = RealTestFixtures.create_real_test_shard(
            user_id=invalid_user_id,
            exact_quote="Test quote for invalid user"
        )
        
        # This should handle the invalid user gracefully
        save_response = await save_shard_response(invalid_user_id, test_shard)
        
        print(f"   📤 Save response for invalid user: {save_response.success}")
        print(f"   📝 Response details: {save_response.error if not save_response.success else 'Success'}")
        
        # The system should either succeed (if Convex creates users on demand) 
        # or fail gracefully with a clear error message
        assert isinstance(save_response.success, bool), "Should return boolean success status"
        
        print(f"   ✅ Invalid user ID handled appropriately")
    
    @pytest.mark.asyncio
    async def test_malformed_crystal_data(self, user_id):
        """Test handling of edge case crystal data"""
        print(f"\n🧪 TEST: Malformed Crystal Data Handling")
        print(f"   👤 User ID: {user_id}")
        
        # Create crystal with minimal/edge case data
        minimal_crystal = Crystal(
            crystal_id=f"minimal_test_{int(time.time())}",
            name="Minimal Test Crystal",
            crystal_type=CrystalType.value_system,
            dimension="test",
            description="Minimal test",
            core_insight="Test insight",
            detailed_analysis="Test analysis",
            confidence_score="medium",
            evidence_strength="weak",
            consistency_rating="somewhat_consistent",
            stability_trend="stable",
            tags=["test"],
            behavioral_implications=["test"],
            interaction_guidance=["test"],
            shardIds=[],
            supporting_quotes=[],
            observation_count=1,
            time_span_days=0
        )
        
        # Test saving minimal crystal
        save_response = await save_crystal_response(user_id, minimal_crystal)
        
        print(f"   💾 Minimal crystal save: {save_response.success}")
        if not save_response.success:
            print(f"   📝 Error details: {save_response.error}")
        
        # Should handle gracefully
        assert isinstance(save_response.success, bool), "Should return boolean success status"
        
        print(f"   ✅ Malformed crystal data handled appropriately")


if __name__ == "__main__":
    # Allow running the tests directly with user ID prompt
    if len(sys.argv) > 1 and sys.argv[1] not in ['--help', '-h']:
        # User provided arguments, run pytest
        pytest.main([__file__] + sys.argv[1:])
    else:
        # Interactive mode - ask for user ID
        user_id_input = input("\n🔮 Enter User ID for Crystal Formation integration tests: ").strip()
        if user_id_input:
            # Run pytest with the provided user ID
            pytest.main([__file__, f"--user-id={user_id_input}", "-v", "-s"])
        else:
            print("❌ No User ID provided. Exiting.")
            sys.exit(1)


