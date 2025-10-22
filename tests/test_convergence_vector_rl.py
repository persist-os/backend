"""
Comprehensive Test Suite for Convergence Vector Search + RL Integration

Tests the complete flow:
1. Config creation with embeddings
2. Vector search for contextual retrieval
3. RL reward tracking
4. Activity-based RL updates
"""

import pytest
import asyncio
import json
from unittest.mock import Mock, patch, AsyncMock
from typing import Dict, Any, List

# Test imports
from app.convex_toolkit.api.convergence_convex import (
    save_config,
    search_configs_by_context,
    _generate_context_tag
)
from app.agents.shared_services.convergence_service import (
    convergence_service,
    ConvergenceService
)
from app.background_jobs.context_enrichment_feedback_executor import (
    execute_context_enrichment_feedback
)


class TestConvergenceVectorRL:
    """Test suite for vector search and RL integration"""
    
    @pytest.fixture
    def mock_embedding_service(self):
        """Mock embedding service with predictable responses"""
        with patch('app.convex_toolkit.api.convergence_convex.embedding_service') as mock:
            mock.generate_embedding = AsyncMock()
            mock.generate_embedding.return_value = Mock(
                success=True,
                embedding=[0.1] * 768  # 768-dim vector
            )
            yield mock
    
    @pytest.fixture
    def mock_convex_api(self):
        """Mock Convex API calls"""
        with patch('app.convex_toolkit.api.convergence_convex.call_convex_api') as mock:
            mock.return_value = {
                "success": True,
                "data": {"configId": "test_config_123"}
            }
            yield mock
    
    @pytest.fixture
    def sample_mab_config(self):
        """Sample MAB configuration for testing"""
        return {
            "system_name": "context_enrichment",
            "config_type": "mab_params",
            "params": {
                "threshold": 0.35,
                "limit": 10,
                "content_types": ["crystal", "note"]
            },
            "score": 0.85,
            "rank": 1,
            "test_cases_passed": 8,
            "test_cases_total": 10,
            "optimization_run_id": "test_run_123",
            "algorithm_used": "mab_evolution",
            "version": "1.0.0"
        }
    
    @pytest.fixture
    def sample_tool_workflow_config(self):
        """Sample tool workflow configuration for testing"""
        return {
            "system_name": "entity_extraction_workflow",
            "config_type": "tool_workflow",
            "params": {
                "tools": ["extract_entities", "search_documents", "summarize_content"],
                "max_results": 5,
                "confidence_threshold": 0.8
            },
            "score": 0.92,
            "rank": 1,
            "test_cases_passed": 9,
            "test_cases_total": 10,
            "optimization_run_id": "test_run_456",
            "algorithm_used": "genetic_algorithm",
            "version": "1.0.0"
        }

    # ===== CONTEXT TAG GENERATION TESTS =====
    
    def test_generate_context_tag_mab_params(self):
        """Test context tag generation for MAB parameters"""
        params = {
            "threshold": 0.35,
            "limit": 10,
            "content_types": ["crystal", "note"]
        }
        
        tag = _generate_context_tag(params)
        
        # Should have deterministic hash + semantic label
        assert tag.startswith("ctx_")
        assert "high_confidence" in tag or "medium_confidence" in tag or "low_confidence" in tag
        assert len(tag.split("_")) >= 3  # ctx_hash_label format
    
    def test_generate_context_tag_tool_workflow(self):
        """Test context tag generation for tool workflows"""
        params = {
            "tools": ["extract_entities", "search_documents"],
            "max_results": 5
        }
        
        tag = _generate_context_tag(params)
        
        assert tag.startswith("ctx_")
        assert "tools" in tag or "workflow" in tag
    
    def test_context_tag_deterministic(self):
        """Test that same params generate same tag"""
        params = {"threshold": 0.4, "limit": 5}
        
        tag1 = _generate_context_tag(params)
        tag2 = _generate_context_tag(params)
        
        assert tag1 == tag2
    
    def test_context_tag_different_params(self):
        """Test that different params generate different tags"""
        params1 = {"threshold": 0.4, "limit": 5}
        params2 = {"threshold": 0.3, "limit": 5}
        
        tag1 = _generate_context_tag(params1)
        tag2 = _generate_context_tag(params2)
        
        assert tag1 != tag2

    # ===== CONFIG SAVE WITH EMBEDDINGS TESTS =====
    
    @pytest.mark.asyncio
    async def test_save_config_with_embedding_success(self, mock_embedding_service, mock_convex_api, sample_mab_config):
        """Test successful config save with embedding generation"""
        
        result = await save_config(
            system_name=sample_mab_config["system_name"],
            config_type=sample_mab_config["config_type"],
            params=sample_mab_config["params"],
            score=sample_mab_config["score"],
            rank=sample_mab_config["rank"],
            test_cases_passed=sample_mab_config["test_cases_passed"],
            test_cases_total=sample_mab_config["test_cases_total"],
            optimization_run_id=sample_mab_config["optimization_run_id"],
            algorithm_used=sample_mab_config["algorithm_used"],
            version=sample_mab_config["version"],
            generate_embedding=True
        )
        
        # Verify embedding service was called
        mock_embedding_service.generate_embedding.assert_called_once()
        call_args = mock_embedding_service.generate_embedding.call_args
        assert "context_enrichment" in call_args[0][0].text
        assert call_args[0][0].content_type == "convergence_config"
        
        # Verify Convex API was called with embedding
        mock_convex_api.assert_called_once()
        convex_args = mock_convex_api.call_args[1]["args"]
        assert "embedding" in convex_args
        assert "contextTag" in convex_args
        assert convex_args["embedding"] == [0.1] * 768
        
        # Verify result
        assert result["success"] is True
        assert result["data"]["configId"] == "test_config_123"
    
    @pytest.mark.asyncio
    async def test_save_config_embedding_failure_fallback(self, mock_convex_api, sample_mab_config):
        """Test config save continues when embedding generation fails"""
        
        with patch('app.convex_toolkit.api.convergence_convex.embedding_service') as mock_embedding:
            mock_embedding.generate_embedding = AsyncMock()
            mock_embedding.generate_embedding.return_value = Mock(success=False, error="API Error")
            
            result = await save_config(
                system_name=sample_mab_config["system_name"],
                config_type=sample_mab_config["config_type"],
                params=sample_mab_config["params"],
                score=sample_mab_config["score"],
                rank=sample_mab_config["rank"],
                test_cases_passed=sample_mab_config["test_cases_passed"],
                test_cases_total=sample_mab_config["test_cases_total"],
                optimization_run_id=sample_mab_config["optimization_run_id"],
                algorithm_used=sample_mab_config["algorithm_used"],
                version=sample_mab_config["version"],
                generate_embedding=True
            )
            
            # Should still succeed without embedding
            assert result["success"] is True
            mock_convex_api.assert_called_once()
            convex_args = mock_convex_api.call_args[1]["args"]
            assert "embedding" not in convex_args
            assert "contextTag" in convex_args  # Context tag should still be generated

    # ===== VECTOR SEARCH TESTS =====
    
    @pytest.mark.asyncio
    async def test_search_configs_by_context_success(self, mock_embedding_service):
        """Test successful vector search by context"""
        
        with patch('app.convex_toolkit.api.convergence_convex.call_convex_api') as mock_convex:
            mock_convex.return_value = {
                "success": True,
                "data": [
                    {
                        "_id": "config_1",
                        "params": {"threshold": 0.35, "limit": 10},
                        "score": 0.85,
                        "status": "active",
                        "_score": 0.92
                    },
                    {
                        "_id": "config_2", 
                        "params": {"threshold": 0.4, "limit": 8},
                        "score": 0.78,
                        "status": "active",
                        "_score": 0.88
                    }
                ]
            }
            
            result = await search_configs_by_context(
                system_name="context_enrichment",
                context_query="extract entities from research documents",
                limit=2
            )
            
            # Verify embedding was generated
            mock_embedding_service.generate_embedding.assert_called_once()
            call_args = mock_embedding_service.generate_embedding.call_args
            assert call_args[0][0].text == "extract entities from research documents"
            assert call_args[0][0].content_type == "query"
            
            # Verify Convex search was called
            mock_convex.assert_called_once()
            convex_args = mock_convex.call_args[1]["args"]
            assert convex_args["system_name"] == "context_enrichment"
            assert convex_args["embedding"] == [0.1] * 768
            assert convex_args["limit"] == 2
            
            # Verify result
            assert result["success"] is True
            assert len(result["data"]) == 2
            assert result["data"][0]["_score"] == 0.92
            assert result["data"][1]["_score"] == 0.88
    
    @pytest.mark.asyncio
    async def test_search_configs_by_context_no_results(self, mock_embedding_service):
        """Test vector search when no configs match"""
        
        with patch('app.convex_toolkit.api.convergence_convex.call_convex_api') as mock_convex:
            mock_convex.return_value = {
                "success": True,
                "data": []
            }
            
            result = await search_configs_by_context(
                system_name="context_enrichment",
                context_query="nonexistent context",
                limit=5
            )
            
            assert result["success"] is True
            assert result["data"] == []

    # ===== CONVERGENCE SERVICE TESTS =====
    
    @pytest.mark.asyncio
    async def test_load_contextual_config_with_results(self):
        """Test contextual config loading with vector search results"""
        
        with patch('app.convex_toolkit.api.convergence_convex.search_configs_by_context') as mock_search:
            mock_search.return_value = {
                "success": True,
                "data": [
                    {
                        "params": {"threshold": 0.35, "limit": 10},
                        "score": 0.85,
                        "_score": 0.92
                    }
                ]
            }
            
            result = await convergence_service.load_contextual_config(
                system_name="context_enrichment",
                context_query="research document analysis",
                limit=1
            )
            
            mock_search.assert_called_once_with(
                system_name="context_enrichment",
                context_query="research document analysis",
                limit=1
            )
            
            assert result == {"threshold": 0.35, "limit": 10}
    
    @pytest.mark.asyncio
    async def test_load_contextual_config_fallback_to_rank(self):
        """Test contextual config loading falls back to rank-based when no vector results"""
        
        with patch('app.convex_toolkit.api.convergence_convex.search_configs_by_context') as mock_search:
            mock_search.return_value = {"success": True, "data": []}
            
            with patch('app.convex_toolkit.api.convergence_convex.get_config_by_rank') as mock_rank:
                mock_rank.return_value = {
                    "success": True,
                    "data": {"params": {"threshold": 0.3, "limit": 5}}
                }
                
                result = await convergence_service.load_contextual_config(
                    system_name="context_enrichment",
                    context_query="unknown context",
                    limit=1
                )
                
                mock_rank.assert_called_once_with(
                    system_name="context_enrichment",
                    rank=1,
                    status="active"
                )
                
                assert result == {"threshold": 0.3, "limit": 5}
    
    def test_calculate_reward_from_posthog(self):
        """Test PostHog event to reward calculation"""
        
        events = [
            {"type": "success", "timestamp": 1234567890},
            {"type": "engagement", "timestamp": 1234567891},
            {"type": "error", "timestamp": 1234567892}
        ]
        
        reward = convergence_service.calculate_reward_from_posthog(events)
        
        # Should be: 0.3 (success) + 0.2 (engagement) - 0.5 (error) = 0.0
        assert reward == 0.0
        
        # Test with only positive events
        positive_events = [
            {"type": "success", "timestamp": 1234567890},
            {"type": "engagement", "timestamp": 1234567891}
        ]
        
        positive_reward = convergence_service.calculate_reward_from_posthog(positive_events)
        assert positive_reward == 0.5  # 0.3 + 0.2

    # ===== RL REWARD TRACKING TESTS =====
    
    @pytest.mark.asyncio
    async def test_record_config_usage_with_reward_success(self):
        """Test successful config usage recording with reward"""
        
        with patch('app.convex_toolkit.api.convergence_convex.record_config_usage') as mock_record:
            mock_record.return_value = {"success": True}
            
            await convergence_service.record_config_usage_with_reward(
                config_id="test_config_123",
                reward_score=0.75
            )
            
            mock_record.assert_called_once_with(
                config_id="test_config_123",
                success=True  # reward_score > 0
            )
    
    @pytest.mark.asyncio
    async def test_record_config_usage_with_negative_reward(self):
        """Test config usage recording with negative reward"""
        
        with patch('app.convex_toolkit.api.convergence_convex.record_config_usage') as mock_record:
            mock_record.return_value = {"success": True}
            
            await convergence_service.record_config_usage_with_reward(
                config_id="test_config_123",
                reward_score=-0.3
            )
            
            mock_record.assert_called_once_with(
                config_id="test_config_123",
                success=False  # reward_score < 0
            )

    # ===== BACKGROUND JOB INTEGRATION TESTS =====
    
    @pytest.mark.asyncio
    async def test_context_enrichment_feedback_job_success(self):
        """Test complete feedback job execution with Convergence RL integration"""
        
        with patch('app.background_jobs.context_enrichment_mab.record_enrichment_outcome') as mock_record:
            mock_record.return_value = None  # Async function
            
            result = await execute_context_enrichment_feedback(
                user_id="test_user_123",
                payload={
                    "decision_id": "decision_456",
                    "conversation_id": "conv_789",
                    "message_index": 2,
                    "agent_type": "chat"
                }
            )
            
            mock_record.assert_called_once_with(
                user_id="test_user_123",
                agent_type="chat",
                decision_id="decision_456",
                conversation_id="conv_789",
                message_index=2
            )
            
            assert result["success"] is True
            assert result["decision_id"] == "decision_456"
            assert result["agent_type"] == "chat"
    
    @pytest.mark.asyncio
    async def test_context_enrichment_feedback_job_missing_payload(self):
        """Test feedback job with missing required fields"""
        
        result = await execute_context_enrichment_feedback(
            user_id="test_user_123",
            payload={
                "conversation_id": "conv_789",
                "message_index": 2
                # Missing decision_id
            }
        )
        
        assert result["success"] is False
        assert "No decision_id provided" in result["error"]

    # ===== INTEGRATION TESTS =====
    
    @pytest.mark.asyncio
    async def test_end_to_end_mab_to_rl_flow(self, mock_embedding_service, mock_convex_api):
        """Test complete flow from MAB config creation to RL reward tracking"""
        
        # Step 1: Create MAB config with embedding
        config_result = await save_config(
            system_name="context_enrichment",
            config_type="mab_params",
            params={"threshold": 0.35, "limit": 10},
            score=0.85,
            rank=1,
            test_cases_passed=8,
            test_cases_total=10,
            optimization_run_id="test_run_123",
            algorithm_used="mab_evolution",
            version="1.0.0",
            generate_embedding=True
        )
        
        assert config_result["success"] is True
        config_id = config_result["data"]["configId"]
        
        # Step 2: Search configs by context
        with patch('app.convex_toolkit.api.convergence_convex.call_convex_api') as mock_search:
            mock_search.return_value = {
                "success": True,
                "data": [
                    {
                        "_id": config_id,
                        "params": {"threshold": 0.35, "limit": 10},
                        "score": 0.85,
                        "status": "active",
                        "_score": 0.92
                    }
                ]
            }
            
            search_result = await search_configs_by_context(
                system_name="context_enrichment",
                context_query="research document analysis",
                limit=1
            )
            
            assert search_result["success"] is True
            assert len(search_result["data"]) == 1
            assert search_result["data"][0]["_id"] == config_id
        
        # Step 3: Record reward for RL
        with patch('app.convex_toolkit.api.convergence_convex.record_config_usage') as mock_record:
            mock_record.return_value = {"success": True}
            
            await convergence_service.record_config_usage_with_reward(
                config_id=config_id,
                reward_score=0.75
            )
            
            mock_record.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_tool_workflow_vector_search(self, mock_embedding_service):
        """Test vector search for tool workflow configs"""
        
        with patch('app.convex_toolkit.api.convergence_convex.call_convex_api') as mock_convex:
            mock_convex.return_value = {
                "success": True,
                "data": [
                    {
                        "_id": "workflow_123",
                        "params": {
                            "tools": ["extract_entities", "search_documents"],
                            "max_results": 5
                        },
                        "score": 0.92,
                        "status": "active",
                        "_score": 0.95
                    }
                ]
            }
            
            result = await search_configs_by_context(
                system_name="entity_extraction_workflow",
                context_query="extract entities from legal documents",
                limit=1
            )
            
            assert result["success"] is True
            assert result["data"][0]["params"]["tools"] == ["extract_entities", "search_documents"]
            assert result["data"][0]["_score"] == 0.95


# ===== PERFORMANCE TESTS =====

class TestConvergenceVectorRLPerformance:
    """Performance tests for vector search and RL integration"""
    
    @pytest.mark.asyncio
    async def test_embedding_generation_performance(self):
        """Test embedding generation doesn't block for too long"""
        import time
        
        with patch('app.convex_toolkit.api.convergence_convex.embedding_service') as mock_embedding:
            mock_embedding.generate_embedding = AsyncMock()
            mock_embedding.generate_embedding.return_value = Mock(
                success=True,
                embedding=[0.1] * 768
            )
            
            start_time = time.time()
            
            await save_config(
                system_name="test_performance",
                config_type="mab_params",
                params={"threshold": 0.35},
                score=0.85,
                rank=1,
                test_cases_passed=8,
                test_cases_total=10,
                optimization_run_id="perf_test",
                algorithm_used="test",
                version="1.0.0",
                generate_embedding=True
            )
            
            elapsed = time.time() - start_time
            assert elapsed < 1.0  # Should complete within 1 second
    
    @pytest.mark.asyncio
    async def test_vector_search_performance(self):
        """Test vector search completes quickly"""
        import time
        
        with patch('app.convex_toolkit.api.convergence_convex.embedding_service') as mock_embedding:
            mock_embedding.generate_embedding = AsyncMock()
            mock_embedding.generate_embedding.return_value = Mock(
                success=True,
                embedding=[0.1] * 768
            )
            
            with patch('app.convex_toolkit.api.convergence_convex.call_convex_api') as mock_convex:
                mock_convex.return_value = {"success": True, "data": []}
                
                start_time = time.time()
                
                await search_configs_by_context(
                    system_name="test_performance",
                    context_query="performance test query",
                    limit=5
                )
                
                elapsed = time.time() - start_time
                assert elapsed < 2.0  # Should complete within 2 seconds


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
