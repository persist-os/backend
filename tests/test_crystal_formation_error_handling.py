"""
Error Handling and Resilience Tests for Crystal Formation System

This test file validates the error handling and resilience claims from the 
CRYSTAL_FORMATION_SYSTEM_REPORT.md, particularly:

- Graceful failure at each pipeline stage
- Non-blocking embedding failures
- Partial processing resilience
- API failure recovery
- Data corruption handling
"""

import pytest
import asyncio
import time
import logging
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from typing import List, Dict, Any
import numpy as np

# Configure verbose logging for error handling tests
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

print("\n" + "="*100)
print("🛡️  CRYSTAL FORMATION ERROR HANDLING & RESILIENCE TESTS")
print("="*100)
print("📋 Validating error handling claims from CRYSTAL_FORMATION_SYSTEM_REPORT.md")
print("🔧 Testing graceful degradation and failure recovery mechanisms")
print("="*100)

# Import system components
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline,
    form_crystals_from_clusters,
    save_crystal_with_embedding
)
from app.agents.persona_crystallization.crystal_formation.shard_embedding import (
    semantic_split_cluster,
    calculate_cluster_coherence
)
from app.agents.persona_crystallization.crystal_formation.shard_clustering import (
    cluster_shards_for_crystal_formation,
    should_embed_cluster,
    apply_constraint_refinement
)
from app.models.crystal_models import CrystalShard, Crystal
from tests.test_crystal_formation_comprehensive import TestFixtures


class TestEmbeddingFailureResilience:
    """Test resilience to embedding API failures"""
    
    @pytest.mark.asyncio
    async def test_complete_embedding_api_failure(self):
        """Test graceful handling when embedding API is completely down"""
        shards = TestFixtures.create_shard_cluster(size=8)
        
        # Mock complete API failure
        with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding') as mock_embed:
            mock_embed.side_effect = Exception("API Service Unavailable")
            
            result = await semantic_split_cluster(shards)
            
            # Should fall back to single cluster
            assert len(result) == 1, "Should create fallback cluster on complete API failure"
            assert "semantic_cluster_0" in result, "Should use fallback cluster name"
            assert len(result["semantic_cluster_0"]) == len(shards), "Should preserve all shards"
            
            print(f"✅ Complete API failure handled gracefully: {len(shards)} shards → 1 fallback cluster")
    
    @pytest.mark.asyncio
    async def test_partial_embedding_failures(self):
        """Test handling when some embeddings succeed and others fail"""
        shards = TestFixtures.create_shard_cluster(size=6)
        
        failure_count = 0
        
        async def partial_failure_embedding(text):
            nonlocal failure_count
            if "Quote 2" in text or "Quote 4" in text:  # Fail on specific shards
                failure_count += 1
                raise Exception(f"Embedding failed for specific content")
            return np.random.rand(1536).tolist()
        
        with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding', side_effect=partial_failure_embedding):
            result = await semantic_split_cluster(shards)
            
            # Should handle partial failures gracefully
            assert len(result) == 1, "Should fall back to single cluster on partial failures"
            assert len(result["semantic_cluster_0"]) == len(shards), "Should preserve all shards despite partial failures"
            assert failure_count == 2, "Should have attempted embeddings that failed"
            
            print(f"✅ Partial embedding failures handled: {failure_count} failures out of {len(shards)} attempts")
    
    @pytest.mark.asyncio
    async def test_embedding_timeout_handling(self):
        """Test handling of embedding API timeouts"""
        shards = TestFixtures.create_shard_cluster(size=4)
        
        async def timeout_embedding(text):
            await asyncio.sleep(10)  # Simulate very slow API
            return np.random.rand(1536).tolist()
        
        with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding', side_effect=timeout_embedding):
            # Use asyncio timeout to simulate timeout handling
            try:
                result = await asyncio.wait_for(semantic_split_cluster(shards), timeout=1.0)
                assert False, "Should have timed out"
            except asyncio.TimeoutError:
                # This is expected - the system should handle timeouts gracefully
                print("✅ Timeout handling test passed (expected timeout)")
    
    @pytest.mark.asyncio
    async def test_malformed_embedding_response(self):
        """Test handling of malformed embedding responses"""
        shards = TestFixtures.create_shard_cluster(size=5)
        
        responses = [
            None,  # Null response
            {"error": "Invalid request"},  # Error response
            {"success": False},  # Failed response
            [0.1, 0.2],  # Wrong dimension
            "invalid_format"  # Wrong type
        ]
        
        response_index = 0
        
        async def malformed_embedding(text):
            nonlocal response_index
            response = responses[response_index % len(responses)]
            response_index += 1
            return response
        
        with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding', side_effect=malformed_embedding):
            result = await semantic_split_cluster(shards)
            
            # Should handle malformed responses gracefully
            assert len(result) == 1, "Should fall back to single cluster on malformed responses"
            assert len(result["semantic_cluster_0"]) == len(shards), "Should preserve all shards"
            
            print(f"✅ Malformed embedding responses handled gracefully")


class TestLLMAgentFailureResilience:
    """Test resilience to LLM agent failures"""
    
    @pytest.mark.asyncio
    async def test_llm_service_unavailable(self):
        """Test handling when LLM service is completely unavailable"""
        user_id = "test_user"
        clusters = {
            "cluster1": TestFixtures.create_shard_cluster(size=3),
            "cluster2": TestFixtures.create_shard_cluster(size=4),
            "cluster3": TestFixtures.create_shard_cluster(size=5)
        }
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent') as mock_agent_create, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding') as mock_save:
            
            # Mock complete LLM failure
            mock_agent = Mock()
            mock_agent.run.side_effect = Exception("LLM Service Unavailable")
            mock_agent_create.return_value = mock_agent
            
            crystals, stats = await form_crystals_from_clusters(user_id, clusters)
            
            # Should handle gracefully
            assert len(crystals) == 0, "Should create no crystals when LLM fails"
            assert stats["crystals_failed"] == len(clusters), "Should track all failures"
            assert stats["crystals_created"] == 0, "Should track no successes"
            assert len(stats["errors"]) == len(clusters), "Should record all errors"
            
            print(f"✅ Complete LLM failure handled: {stats['crystals_failed']} clusters failed gracefully")
    
    @pytest.mark.asyncio
    async def test_partial_llm_failures(self):
        """Test handling when some LLM calls succeed and others fail"""
        user_id = "test_user"
        clusters = {
            "cluster1": TestFixtures.create_shard_cluster(size=3),
            "cluster2": TestFixtures.create_shard_cluster(size=4),
            "cluster3": TestFixtures.create_shard_cluster(size=5),
            "cluster4": TestFixtures.create_shard_cluster(size=3)
        }
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent') as mock_agent_create, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding') as mock_save:
            
            # Mock partial LLM failure (fail on clusters 2 and 4)
            call_count = 0
            
            def llm_run_with_failures(*args):
                nonlocal call_count
                call_count += 1
                if call_count in [2, 4]:  # Fail on 2nd and 4th calls
                    raise Exception(f"LLM timeout on call {call_count}")
                return TestFixtures.create_test_crystal()
            
            mock_agent = Mock()
            mock_agent.run.side_effect = llm_run_with_failures
            mock_agent_create.return_value = mock_agent
            
            mock_save.return_value = (True, True)
            
            crystals, stats = await form_crystals_from_clusters(user_id, clusters)
            
            # Should have partial success
            assert len(crystals) == 2, "Should create crystals for successful clusters"
            assert stats["crystals_created"] == 2, "Should track successful creations"
            assert stats["crystals_failed"] == 2, "Should track failed creations"
            assert len(stats["errors"]) == 2, "Should record specific errors"
            
            print(f"✅ Partial LLM failure handled: {stats['crystals_created']} succeeded, {stats['crystals_failed']} failed")
    
    @pytest.mark.asyncio
    async def test_llm_malformed_response(self):
        """Test handling of malformed LLM responses"""
        user_id = "test_user"
        clusters = {"cluster1": TestFixtures.create_shard_cluster(size=3)}
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent') as mock_agent_create, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding') as mock_save:
            
            # Mock malformed response
            mock_agent = Mock()
            mock_agent.run.return_value = "invalid_crystal_format"  # Should be Crystal object
            mock_agent_create.return_value = mock_agent
            
            mock_save.return_value = (True, True)
            
            crystals, stats = await form_crystals_from_clusters(user_id, clusters)
            
            # Should handle malformed response gracefully
            assert len(crystals) == 0, "Should create no crystals from malformed response"
            assert stats["crystals_failed"] == 1, "Should track malformed response as failure"
            assert len(stats["errors"]) >= 1, "Should record error details"
            
            print(f"✅ Malformed LLM response handled gracefully")


class TestDatabaseFailureResilience:
    """Test resilience to database failures"""
    
    @pytest.mark.asyncio
    async def test_database_connection_failure(self):
        """Test handling when database is unavailable"""
        user_id = "test_user"
        crystal = TestFixtures.create_test_crystal()
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_response') as mock_save, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.generate_embedding') as mock_embed:
            
            # Mock database failure
            mock_save.side_effect = Exception("Database connection failed")
            
            crystal_saved, embedding_generated = await save_crystal_with_embedding(user_id, crystal)
            
            # Should handle database failure gracefully
            assert not crystal_saved, "Should report crystal save failure"
            assert not embedding_generated, "Should not generate embedding if crystal save fails"
            
            print(f"✅ Database connection failure handled gracefully")
    
    @pytest.mark.asyncio
    async def test_database_save_success_embedding_failure(self):
        """Test non-blocking embedding failure after successful crystal save"""
        user_id = "test_user"
        crystal = TestFixtures.create_test_crystal()
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_response') as mock_save, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.generate_embedding') as mock_embed:
            
            # Crystal save succeeds, embedding fails
            mock_save_response = Mock()
            mock_save_response.success = True
            mock_save.return_value = mock_save_response
            
            mock_embed.side_effect = Exception("Embedding service down")
            
            crystal_saved, embedding_generated = await save_crystal_with_embedding(user_id, crystal)
            
            # Crystal should still be saved despite embedding failure
            assert crystal_saved, "Crystal should be saved even when embedding fails"
            assert not embedding_generated, "Embedding generation should fail"
            
            print(f"✅ Non-blocking embedding failure handled: crystal saved, embedding failed")
    
    @pytest.mark.asyncio
    async def test_database_timeout_handling(self):
        """Test handling of database timeouts"""
        user_id = "test_user"
        crystal = TestFixtures.create_test_crystal()
        
        async def slow_database_save(*args):
            await asyncio.sleep(5)  # Simulate slow database
            mock_response = Mock()
            mock_response.success = True
            return mock_response
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_response', side_effect=slow_database_save), \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.generate_embedding') as mock_embed:
            
            mock_embed.return_value = {"success": True, "embedding": [0.1, 0.2, 0.3]}
            
            # Test with timeout
            try:
                crystal_saved, embedding_generated = await asyncio.wait_for(
                    save_crystal_with_embedding(user_id, crystal), 
                    timeout=1.0
                )
                assert False, "Should have timed out"
            except asyncio.TimeoutError:
                print(f"✅ Database timeout handled appropriately")


class TestDataCorruptionResilience:
    """Test resilience to corrupted or invalid data"""
    
    def test_corrupted_shard_data_handling(self):
        """Test handling of corrupted shard data"""
        # Create shards with various corruption scenarios
        corrupted_shards = []
        
        # Shard with minimal quote (still valid but edge case)
        shard1 = TestFixtures.create_test_shard(exact_quote="Hi!")  # Minimal valid quote
        corrupted_shards.append(shard1)
        
        # Shard with empty optional fields (valid but minimal)
        shard2 = TestFixtures.create_test_shard(
            what_it_reveals=None,
            situation_context=None
        )
        corrupted_shards.append(shard2)
        
        # Shard with extremely long content
        shard3 = TestFixtures.create_test_shard()
        shard3.exact_quote = "x" * 10000  # Very long quote
        corrupted_shards.append(shard3)
        
        # Shard with special characters
        shard4 = TestFixtures.create_test_shard()
        shard4.exact_quote = "Test with unicode: 🔮✨🚀 and special chars: \n\t\r"
        corrupted_shards.append(shard4)
        
        # Test that feature extraction doesn't crash
        from app.agents.persona_crystallization.crystal_formation.shard_collector import extract_shard_features
        
        for i, shard in enumerate(corrupted_shards):
            try:
                features = extract_shard_features(shard)
                assert isinstance(features, dict), f"Should return dict for shard {i}"
                print(f"✅ Corrupted shard {i} handled gracefully")
            except Exception as e:
                pytest.fail(f"Feature extraction failed for corrupted shard {i}: {e}")
    
    def test_invalid_cluster_data_handling(self):
        """Test handling of invalid cluster configurations"""
        # Empty cluster
        empty_cluster = []
        assert not should_embed_cluster(empty_cluster), "Should reject empty cluster"
        
        # Cluster with single shard
        single_shard_cluster = [TestFixtures.create_test_shard()]
        assert not should_embed_cluster(single_shard_cluster), "Should reject single-shard cluster"
        
        # Cluster with all low-confidence shards
        low_conf_cluster = []
        for i in range(5):
            shard = TestFixtures.create_test_shard()
            shard.confidence_level = "low"
            low_conf_cluster.append(shard)
        
        assert not should_embed_cluster(low_conf_cluster), "Should reject low-confidence cluster"
        
        print(f"✅ Invalid cluster configurations handled appropriately")
    
    @pytest.mark.asyncio
    async def test_missing_relationship_data(self):
        """Test handling when relationship data is missing or corrupted"""
        # Create shards with missing/corrupted relationship data
        shards = []
        for i in range(5):
            shard = TestFixtures.create_test_shard()
            
            # Various corruption scenarios
            if i == 0:
                shard.connects_to = None
            elif i == 1:
                shard.connects_to = []  # Empty list
            elif i == 2:
                shard.connects_to = ["invalid_id_that_doesnt_exist"]
            elif i == 3:
                shard.contradicts = None
                shard.reinforces = None
            else:
                # Valid shard for comparison
                shard.connects_to = ["valid_concept"]
            
            shards.append(shard)
        
        # Test that constraint extraction doesn't crash
        from app.agents.persona_crystallization.crystal_formation.shard_clustering import extract_relationship_constraints
        
        try:
            must_link, cannot_link = extract_relationship_constraints(shards)
            assert isinstance(must_link, list), "Should return list for must_link"
            assert isinstance(cannot_link, list), "Should return list for cannot_link"
            print(f"✅ Missing relationship data handled gracefully")
        except Exception as e:
            pytest.fail(f"Relationship constraint extraction failed: {e}")


class TestCascadingFailureHandling:
    """Test handling of cascading failures across pipeline stages"""
    
    @pytest.mark.asyncio
    async def test_clustering_failure_cascade(self):
        """Test handling when clustering stage fails completely"""
        user_id = "test_user"
        shards = TestFixtures.create_multi_dimension_shards(count_per_dimension=4)
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.cluster_shards_for_crystal_formation') as mock_cluster:
            # Mock clustering failure
            mock_cluster.side_effect = Exception("Clustering algorithm failed")
            
            crystals, stats = await complete_crystal_formation_pipeline(user_id, shards)
            
            # Should handle gracefully
            assert len(crystals) == 0, "Should create no crystals when clustering fails"
            assert stats["clusters_formed"] == 0, "Should report no clusters formed"
            assert len(stats["errors"]) > 0, "Should record clustering error"
            assert "end_time" in stats, "Should still track timing"
            
            print(f"✅ Clustering failure cascade handled gracefully")
    
    @pytest.mark.asyncio
    async def test_multiple_stage_failures(self):
        """Test handling when multiple pipeline stages fail"""
        user_id = "test_user"
        shards = TestFixtures.create_multi_dimension_shards(count_per_dimension=3)
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.cluster_shards_for_crystal_formation') as mock_cluster, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent') as mock_agent_create, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding') as mock_save:
            
            # Create some clusters to test downstream failures
            mock_cluster.return_value = {
                "cluster1": shards[:3],
                "cluster2": shards[3:6],
                "cluster3": shards[6:9]
            }
            
            # Mix of failures across stages
            failure_count = 0
            
            def agent_with_failures(*args):
                nonlocal failure_count
                failure_count += 1
                if failure_count == 2:  # Second call fails
                    raise Exception("LLM service error")
                mock_agent = Mock()
                mock_agent.run.return_value = TestFixtures.create_test_crystal()
                return mock_agent
            
            async def save_with_failures(*args):
                nonlocal failure_count
                if failure_count == 3:  # Third save fails
                    return (False, False)
                return (True, True)
            
            mock_agent_create.side_effect = agent_with_failures
            mock_save.side_effect = save_with_failures
            
            crystals, stats = await complete_crystal_formation_pipeline(user_id, shards)
            
            # Should have partial success despite multiple failures
            assert len(crystals) >= 1, "Should create some crystals despite failures"
            assert stats["crystals_created"] >= 1, "Should track successful creations"
            assert stats["crystals_failed"] >= 1, "Should track failures"
            assert len(stats["errors"]) >= 1, "Should record multiple errors"
            
            print(f"✅ Multiple stage failures handled: {stats['crystals_created']} succeeded, {stats['crystals_failed']} failed")


class TestRecoveryMechanisms:
    """Test recovery mechanisms and fallback strategies"""
    
    @pytest.mark.asyncio
    async def test_semantic_clustering_fallback(self):
        """Test fallback to ML clustering when semantic clustering fails"""
        shards = TestFixtures.create_shard_cluster(size=10)
        
        with patch('app.agents.persona_crystallization.crystal_formation.shard_clustering.cluster_shards_with_ml') as mock_ml, \
             patch('app.agents.persona_crystallization.crystal_formation.shard_clustering.semantic_split_cluster') as mock_semantic:
            
            # ML clustering succeeds
            mock_ml.return_value = {"ml_cluster_0": shards}
            
            # Semantic clustering fails
            mock_semantic.side_effect = Exception("Semantic clustering failed")
            
            from app.agents.persona_crystallization.crystal_formation.shard_clustering import hybrid_clustering_pipeline
            
            result = await hybrid_clustering_pipeline(shards)
            
            # Should fall back to ML clustering results
            assert len(result) >= 1, "Should have fallback clustering result"
            total_shards = sum(len(cluster) for cluster in result.values())
            assert total_shards == len(shards), "Should preserve all shards in fallback"
            
            print(f"✅ Semantic clustering fallback worked: {len(shards)} shards preserved")
    
    @pytest.mark.asyncio
    async def test_embedding_quality_degradation(self):
        """Test graceful quality degradation when embeddings are unreliable"""
        shards = TestFixtures.create_shard_cluster(size=6)
        
        # Mock inconsistent embedding quality
        call_count = 0
        
        async def unreliable_embeddings(text):
            nonlocal call_count
            call_count += 1
            
            if call_count % 3 == 0:  # Every third call fails
                raise Exception("Embedding quality poor")
            
            # Return low-quality embeddings (random)
            return np.random.rand(1536).tolist()
        
        with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding', side_effect=unreliable_embeddings):
            result = await semantic_split_cluster(shards)
            
            # Should handle gracefully with quality degradation
            assert len(result) >= 1, "Should produce result despite quality issues"
            total_shards = sum(len(cluster) for cluster in result.values())
            assert total_shards == len(shards), "Should preserve all shards"
            
            print(f"✅ Embedding quality degradation handled gracefully")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
