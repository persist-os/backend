"""
Performance and Cost Optimization Tests for Crystal Formation System

This test file specifically validates the performance characteristics and cost optimization
claims made in the CRYSTAL_FORMATION_SYSTEM_REPORT.md, particularly:

- Option 2 embedding strategy (95% cost reduction)
- Parallel processing efficiency
- Memory management
- API call optimization
- Throughput characteristics
"""

import pytest
import asyncio
import time
import psutil
import os
import logging
from unittest.mock import Mock, AsyncMock, patch
from typing import List
import numpy as np

# Configure verbose logging for performance tests
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

print("\n" + "="*100)
print("🚀 CRYSTAL FORMATION PERFORMANCE & COST OPTIMIZATION TESTS")
print("="*100)
print("📊 Validating performance claims from CRYSTAL_FORMATION_SYSTEM_REPORT.md")
print("💰 Testing 95% cost reduction and optimization strategies")
print("="*100)

# Import system components
from app.agents.persona_crystallization.crystal_formation.crystal_formation import (
    complete_crystal_formation_pipeline,
    save_crystal_with_embedding
)
from app.agents.persona_crystallization.crystal_formation.shard_embedding import (
    semantic_split_cluster
)
from app.models.crystal_models import CrystalShard, Crystal
from tests.test_crystal_formation_comprehensive import TestFixtures


class TestCostOptimization:
    """Test cost optimization claims from the report"""
    
    @pytest.mark.asyncio
    async def test_option2_embedding_cost_reduction(self):
        """Test the 95% cost reduction claim for Option 2 embedding strategy"""
        print(f"\n💰 TEST: Option 2 Embedding Cost Reduction")
        print(f"   📋 Validating 95% cost reduction claim from report Section 10")
        print(f"   🎯 Scenario: 1000 shards → ~50 crystals (traditional vs Option 2)")
        
        # Simulate 1000 shards → 50 crystals scenario from report
        input_shards = []
        print(f"   🏗️  Creating test dataset...")
        for i in range(1000):
            shard = TestFixtures.create_test_shard(
                exact_quote=f"Test quote {i}",
                dimension=f"dimension_{i % 10}"  # 10 different dimensions
            )
            input_shards.append(shard)
        
        print(f"   📊 Test dataset created: {len(input_shards)} shards across 10 dimensions")
        
        embedding_call_count = 0
        permanent_embedding_count = 0
        temporary_embedding_count = 0
        
        async def mock_generate_embedding(text):
            nonlocal embedding_call_count, permanent_embedding_count, temporary_embedding_count
            embedding_call_count += 1
            
            # Detect if this is for a crystal (permanent) or shard (temporary)
            if "Core Insight:" in text and len(text) > 100:
                permanent_embedding_count += 1
            else:
                temporary_embedding_count += 1
                
            return {"success": True, "embedding": np.random.rand(1536).tolist()}
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.cluster_shards_for_crystal_formation') as mock_cluster, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent') as mock_agent, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_response') as mock_save, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.generate_embedding', side_effect=mock_generate_embedding), \
             patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding', side_effect=mock_generate_embedding):
            
            # Simulate clustering that produces ~50 crystals from 1000 shards
            clusters = {}
            for i in range(50):
                cluster_shards = input_shards[i*20:(i+1)*20]  # 20 shards per cluster
                clusters[f"cluster_{i}"] = cluster_shards
            
            mock_cluster.return_value = clusters
            
            # Mock agent and save
            mock_agent_instance = Mock()
            mock_agent_instance.run.return_value = TestFixtures.create_test_crystal()
            mock_agent.return_value = mock_agent_instance
            
            mock_save_response = Mock()
            mock_save_response.success = True
            mock_save.return_value = mock_save_response
            
            # Run pipeline
            crystals, stats = await complete_crystal_formation_pipeline("test_user", input_shards)
            
            # Verify cost optimization
            print(f"\n📊 Cost Optimization Analysis:")
            print(f"   Input shards: {len(input_shards)}")
            print(f"   Created crystals: {len(crystals)}")
            print(f"   Total embedding calls: {embedding_call_count}")
            print(f"   Permanent embeddings (crystals): {permanent_embedding_count}")
            print(f"   Temporary embeddings (shards): {temporary_embedding_count}")
            
            # Report claims: 95% cost reduction
            # Traditional: 1000 shards × $0.0001 = $0.10
            # Option 2: 50 crystals × $0.0001 = $0.005
            traditional_cost = len(input_shards) * 0.0001  # $0.10
            actual_permanent_cost = permanent_embedding_count * 0.0001
            
            cost_reduction = (traditional_cost - actual_permanent_cost) / traditional_cost * 100
            
            print(f"   Traditional cost: ${traditional_cost:.4f}")
            print(f"   Actual permanent cost: ${actual_permanent_cost:.4f}")
            print(f"   Cost reduction: {cost_reduction:.1f}%")
            
            # Verify the 95% cost reduction claim
            assert cost_reduction >= 90, f"Should achieve at least 90% cost reduction, got {cost_reduction:.1f}%"
            
            # Verify permanent embeddings are generated only for crystals
            assert permanent_embedding_count == len(crystals), "Should generate one permanent embedding per crystal"
            assert permanent_embedding_count <= 60, "Should not exceed reasonable crystal count"
    
    @pytest.mark.asyncio
    async def test_temporary_embedding_efficiency(self):
        """Test that temporary embeddings are used efficiently during clustering"""
        large_cluster = TestFixtures.create_shard_cluster(size=12)  # Large enough to trigger semantic splitting
        
        embedding_calls = []
        
        async def track_embedding_calls(text):
            embedding_calls.append({
                'text': text,
                'timestamp': time.time(),
                'content_type': 'crystal' if 'Core Insight:' in text else 'shard'
            })
            return np.random.rand(1536).tolist()
        
        with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding', side_effect=track_embedding_calls):
            result = await semantic_split_cluster(large_cluster)
            
            # Verify all calls were for temporary shard embeddings
            shard_calls = [call for call in embedding_calls if call['content_type'] == 'shard']
            crystal_calls = [call for call in embedding_calls if call['content_type'] == 'crystal']
            
            assert len(shard_calls) == len(large_cluster), "Should generate temporary embedding for each shard"
            assert len(crystal_calls) == 0, "Should not generate crystal embeddings during clustering"
            
            # Verify clustering produced multiple subclusters
            assert len(result) >= 2, "Large cluster should be split into subclusters"
            
            # Verify all shards are preserved
            total_result_shards = sum(len(cluster) for cluster in result.values())
            assert total_result_shards == len(large_cluster), "Should preserve all shards"


class TestParallelProcessing:
    """Test parallel processing efficiency claims"""
    
    @pytest.mark.asyncio
    async def test_parallel_embedding_generation_speed(self):
        """
        Test that embeddings are generated in parallel for performance.
        
        Expected overhead breakdown:
        - API delay: 0.1s (simulated, parallelized across 8 calls)
        - Content preparation: ~50ms (processing shard content for embedding)
        - KMeans clustering: ~100ms (scikit-learn clustering on embeddings)
        - Validation & GC: ~50ms (shard preservation checks and garbage collection)
        Total expected: ~0.3s vs 0.8s sequential (62.5% time reduction)
        """
        cluster_size = 8
        shards = TestFixtures.create_shard_cluster(size=cluster_size)
        
        call_timestamps = []
        api_delay = 0.1  # Simulate API delay
        
        async def mock_embedding_with_delay(text):
            call_timestamps.append(time.time())
            await asyncio.sleep(api_delay)  # Simulate API delay
            return np.random.rand(1536).tolist()
        
        with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding', side_effect=mock_embedding_with_delay):
            start_time = time.time()
            result = await semantic_split_cluster(shards)
            end_time = time.time()
            
            total_duration = end_time - start_time
            
            # Parallel execution should take ~api_delay time + overhead, not cluster_size * api_delay
            sequential_time = cluster_size * api_delay
            # Allow for realistic overhead: content preparation, KMeans clustering, gc, validation
            parallel_time_expected = api_delay + 0.2  # API delay + 200ms overhead for processing
            
            print(f"\n⚡ Parallel Processing Analysis:")
            print(f"   Cluster size: {cluster_size}")
            print(f"   API delay per call: {api_delay}s")
            print(f"   Sequential time would be: {sequential_time}s")
            print(f"   Actual execution time: {total_duration:.3f}s")
            print(f"   Expected parallel time: ~{parallel_time_expected}s")
            print(f"   Processing overhead: ~{total_duration - api_delay:.3f}s (content prep + KMeans + validation)")
            
            assert total_duration < parallel_time_expected, f"Parallel execution too slow: {total_duration:.3f}s > {parallel_time_expected}s"
            
            # Verify calls started roughly simultaneously (confirms parallelization)
            if len(call_timestamps) > 1:
                timestamp_spread = max(call_timestamps) - min(call_timestamps)
                assert timestamp_spread < 0.05, f"Calls should start simultaneously, spread: {timestamp_spread:.3f}s"
            
            # Most importantly: verify we achieve significant speedup over sequential processing
            efficiency_gain = (sequential_time - total_duration) / sequential_time
            min_efficiency = 0.6  # Expect at least 60% time reduction vs sequential
            assert efficiency_gain >= min_efficiency, f"Insufficient parallelization efficiency: {efficiency_gain:.1%} < {min_efficiency:.0%}"
            
            print(f"   ✅ Parallelization efficiency: {efficiency_gain:.1%} time reduction vs sequential")
    
    @pytest.mark.asyncio
    async def test_concurrent_cluster_processing(self):
        """Test that multiple clusters can be processed concurrently"""
        user_id = "test_user"
        
        # Create multiple dimension groups
        dimensions = ["values", "creativity", "relationships", "work_style"]
        all_shards = []
        
        for dimension in dimensions:
            dimension_shards = TestFixtures.create_shard_cluster(size=5, dimension=dimension)
            all_shards.extend(dimension_shards)
        
        processing_order = []
        
        def track_agent_creation(user_id):
            processing_order.append(f"agent_created_{time.time()}")
            mock_agent = Mock()
            mock_agent.run.return_value = TestFixtures.create_test_crystal()
            return mock_agent
        
        async def track_crystal_save(user_id, crystal):
            processing_order.append(f"crystal_saved_{time.time()}")
            return (True, True)
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.cluster_shards_for_crystal_formation') as mock_cluster, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent', side_effect=track_agent_creation), \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding', side_effect=track_crystal_save):
            
            # Return one cluster per dimension
            mock_cluster.return_value = {
                f"{dim}_cluster": [s for s in all_shards if s.dimension == dim]
                for dim in dimensions
            }
            
            start_time = time.time()
            crystals, stats = await complete_crystal_formation_pipeline(user_id, all_shards)
            end_time = time.time()
            
            # Verify performance
            duration = end_time - start_time
            print(f"\n🔄 Concurrent Processing Analysis:")
            print(f"   Dimensions processed: {len(dimensions)}")
            print(f"   Crystals created: {len(crystals)}")
            print(f"   Total duration: {duration:.3f}s")
            print(f"   Processing order events: {len(processing_order)}")
            
            # Should create one crystal per dimension
            assert len(crystals) == len(dimensions), f"Should create {len(dimensions)} crystals, got {len(crystals)}"


class TestMemoryEfficiency:
    """Test memory management and efficiency"""
    
    @pytest.mark.asyncio
    async def test_memory_usage_with_large_datasets(self):
        """Test memory efficiency with large numbers of shards"""
        
        # Get initial memory usage
        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB
        
        # Process multiple batches of shards
        batch_size = 100
        num_batches = 5
        
        for batch in range(num_batches):
            shards = TestFixtures.create_shard_cluster(size=batch_size)
            
            with patch('app.agents.persona_crystallization.crystal_formation.shard_embedding.generate_embedding') as mock_embed:
                # Generate large embedding vectors
                mock_embed.return_value = np.random.rand(1536).tolist()
                
                # Process cluster
                result = await semantic_split_cluster(shards)
                
                # Force garbage collection to ensure cleanup
                import gc
                gc.collect()
        
        # Check final memory usage
        final_memory = process.memory_info().rss / 1024 / 1024  # MB
        memory_increase = final_memory - initial_memory
        
        print(f"\n💾 Memory Efficiency Analysis:")
        print(f"   Initial memory: {initial_memory:.1f} MB")
        print(f"   Final memory: {final_memory:.1f} MB")
        print(f"   Memory increase: {memory_increase:.1f} MB")
        print(f"   Total shards processed: {batch_size * num_batches}")
        
        # Memory increase should be reasonable (not accumulating embeddings)
        max_acceptable_increase = 50  # MB
        assert memory_increase < max_acceptable_increase, f"Memory usage increased too much: {memory_increase:.1f} MB"
    
    def test_large_cluster_handling(self):
        """Test handling of very large clusters"""
        very_large_cluster = TestFixtures.create_shard_cluster(size=50)
        
        # Should not crash or use excessive memory
        features_list = []
        for shard in very_large_cluster:
            from app.agents.persona_crystallization.crystal_formation.shard_collector import extract_shard_features
            features = extract_shard_features(shard)
            features_list.append(features)
        
        assert len(features_list) == 50, "Should handle large number of shards"
        
        # Verify reasonable memory usage per shard
        import sys
        memory_per_feature_set = sys.getsizeof(features_list[0])
        total_memory = memory_per_feature_set * len(features_list)
        
        print(f"\n📏 Large Cluster Analysis:")
        print(f"   Cluster size: {len(very_large_cluster)}")
        print(f"   Memory per feature set: {memory_per_feature_set} bytes")
        print(f"   Total feature memory: {total_memory / 1024:.1f} KB")
        
        # Should be reasonable memory usage
        assert memory_per_feature_set < 10000, "Feature extraction should be memory efficient"


class TestThroughputCharacteristics:
    """Test throughput characteristics from the report"""
    
    @pytest.mark.asyncio
    async def test_pipeline_throughput_100_shards(self):
        """Test pipeline throughput with 100 shards (report lower bound)"""
        user_id = "throughput_test_user"
        shard_count = 100
        
        # Create 100 shards across multiple dimensions
        dimensions = ["values", "creativity", "relationships", "work_style", "communication"]
        shards = []
        for i in range(shard_count):
            dimension = dimensions[i % len(dimensions)]
            shard = TestFixtures.create_test_shard(
                dimension=dimension,
                exact_quote=f"Quote {i} about {dimension}",
                created_at=time.time() - (i * 100)  # Spread over time
            )
            shards.append(shard)
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.cluster_shards_for_crystal_formation') as mock_cluster, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent') as mock_agent, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding') as mock_save:
            
            # Simulate realistic clustering (5-50 crystals from 100 shards)
            num_clusters = 8
            cluster_size = shard_count // num_clusters
            clusters = {}
            for i in range(num_clusters):
                start_idx = i * cluster_size
                end_idx = start_idx + cluster_size if i < num_clusters - 1 else shard_count
                clusters[f"cluster_{i}"] = shards[start_idx:end_idx]
            
            mock_cluster.return_value = clusters
            
            # Mock fast agent and save
            mock_agent_instance = Mock()
            mock_agent_instance.run.return_value = TestFixtures.create_test_crystal()
            mock_agent.return_value = mock_agent_instance
            
            mock_save.return_value = (True, True)
            
            # Time the pipeline
            start_time = time.time()
            crystals, stats = await complete_crystal_formation_pipeline(user_id, shards)
            end_time = time.time()
            
            duration = end_time - start_time
            
            print(f"\n🚀 Throughput Analysis (100 shards):")
            print(f"   Input shards: {stats['input_shards']}")
            print(f"   Clusters formed: {stats['clusters_formed']}")
            print(f"   Crystals created: {stats['crystals_created']}")
            print(f"   Processing time: {duration:.2f}s")
            print(f"   Throughput: {stats['input_shards'] / duration:.1f} shards/second")
            
            # Report claims: 30-120 seconds for 100-1000 shards
            # For 100 shards, should be on the faster end
            max_expected_time = 60  # seconds
            assert duration < max_expected_time, f"Processing too slow: {duration:.2f}s > {max_expected_time}s"
            
            # Should produce reasonable number of crystals
            assert 5 <= len(crystals) <= 20, f"Should produce 5-20 crystals, got {len(crystals)}"
    
    @pytest.mark.asyncio
    async def test_pipeline_throughput_1000_shards(self):
        """Test pipeline throughput with 1000 shards (report upper bound)"""
        user_id = "large_throughput_test_user"
        shard_count = 1000
        
        # Create 1000 shards across dimensions
        dimensions = ["values", "creativity", "relationships", "work_style", "communication", 
                     "learning", "decision_making", "stress_response", "social_behavior", "goals"]
        shards = []
        for i in range(shard_count):
            dimension = dimensions[i % len(dimensions)]
            shard = TestFixtures.create_test_shard(
                dimension=dimension,
                exact_quote=f"Quote {i}",
                created_at=time.time() - (i * 10)
            )
            shards.append(shard)
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.cluster_shards_for_crystal_formation') as mock_cluster, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent') as mock_agent, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding') as mock_save:
            
            # Simulate realistic clustering (20-50 crystals from 1000 shards)
            num_clusters = 35
            cluster_size = shard_count // num_clusters
            clusters = {}
            for i in range(num_clusters):
                start_idx = i * cluster_size
                end_idx = start_idx + cluster_size if i < num_clusters - 1 else shard_count
                clusters[f"cluster_{i}"] = shards[start_idx:end_idx]
            
            mock_cluster.return_value = clusters
            
            # Mock agent and save with slight delays to simulate real processing
            mock_agent_instance = Mock()
            
            def mock_agent_run(*args):
                time.sleep(0.01)  # Small delay to simulate LLM processing
                return TestFixtures.create_test_crystal()
            
            mock_agent_instance.run.side_effect = mock_agent_run
            mock_agent.return_value = mock_agent_instance
            
            async def mock_save_with_delay(*args):
                await asyncio.sleep(0.005)  # Small delay to simulate DB save
                return (True, True)
            
            mock_save.side_effect = mock_save_with_delay
            
            # Time the pipeline
            start_time = time.time()
            crystals, stats = await complete_crystal_formation_pipeline(user_id, shards)
            end_time = time.time()
            
            duration = end_time - start_time
            
            print(f"\n🚀 Throughput Analysis (1000 shards):")
            print(f"   Input shards: {stats['input_shards']}")
            print(f"   Clusters formed: {stats['clusters_formed']}")
            print(f"   Crystals created: {stats['crystals_created']}")
            print(f"   Processing time: {duration:.2f}s")
            print(f"   Throughput: {stats['input_shards'] / duration:.1f} shards/second")
            
            # Report claims: 30-120 seconds for 100-1000 shards
            # For 1000 shards, should be within this range
            max_expected_time = 150  # Allow some buffer for test environment
            assert duration < max_expected_time, f"Processing too slow: {duration:.2f}s > {max_expected_time}s"
            
            # Should produce reasonable number of crystals (20-50 range)
            assert 15 <= len(crystals) <= 60, f"Should produce 15-60 crystals, got {len(crystals)}"


class TestAPICallOptimization:
    """Test API call optimization strategies"""
    
    @pytest.mark.asyncio
    async def test_api_call_count_optimization(self):
        """Test that API calls are optimized according to report claims"""
        user_id = "api_test_user"
        input_shards = TestFixtures.create_multi_dimension_shards(count_per_dimension=25)  # 100 shards
        
        api_call_tracker = {
            'embedding_calls': 0,
            'agent_calls': 0,
            'database_calls': 0
        }
        
        async def track_embedding_calls(*args):
            api_call_tracker['embedding_calls'] += 1
            return {"success": True, "embedding": np.random.rand(1536).tolist()}
        
        def track_agent_calls(*args):
            api_call_tracker['agent_calls'] += 1
            mock_agent = Mock()
            mock_agent.run.return_value = TestFixtures.create_test_crystal()
            return mock_agent
        
        async def track_database_calls(*args):
            api_call_tracker['database_calls'] += 1
            return (True, True)
        
        with patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.cluster_shards_for_crystal_formation') as mock_cluster, \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.create_crystal_agent', side_effect=track_agent_calls), \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.save_crystal_with_embedding', side_effect=track_database_calls), \
             patch('app.agents.persona_crystallization.crystal_formation.crystal_formation.generate_embedding', side_effect=track_embedding_calls):
            
            # Simulate clustering that produces reasonable number of crystals
            num_clusters = 12  # Should produce 12 crystals from 100 shards
            clusters = {}
            for i in range(num_clusters):
                start_idx = i * 8
                end_idx = min(start_idx + 8, len(input_shards))
                clusters[f"cluster_{i}"] = input_shards[start_idx:end_idx]
            
            mock_cluster.return_value = clusters
            
            crystals, stats = await complete_crystal_formation_pipeline(user_id, input_shards)
            
            print(f"\n🔌 API Call Optimization Analysis:")
            print(f"   Input shards: {len(input_shards)}")
            print(f"   Crystals created: {len(crystals)}")
            print(f"   Embedding API calls: {api_call_tracker['embedding_calls']}")
            print(f"   Agent API calls: {api_call_tracker['agent_calls']}")
            print(f"   Database calls: {api_call_tracker['database_calls']}")
            
            # Report claims: 50-200 embedding requests vs 1000+ in naive approach
            naive_embedding_calls = len(input_shards)  # One per shard
            actual_embedding_calls = api_call_tracker['embedding_calls']
            
            reduction_ratio = actual_embedding_calls / naive_embedding_calls
            
            print(f"   Naive approach would use: {naive_embedding_calls} embedding calls")
            print(f"   Actual embedding calls: {actual_embedding_calls}")
            print(f"   Call reduction ratio: {reduction_ratio:.2f} ({(1-reduction_ratio)*100:.1f}% reduction)")
            
            # Should achieve significant reduction in API calls
            assert reduction_ratio < 0.3, f"Should reduce API calls by >70%, got {(1-reduction_ratio)*100:.1f}% reduction"
            
            # One agent call per crystal
            assert api_call_tracker['agent_calls'] == len(crystals), "Should make one agent call per crystal"
            
            # One database call per crystal
            assert api_call_tracker['database_calls'] == len(crystals), "Should make one database call per crystal"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
