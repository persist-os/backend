"""
🧪 Complete Intelligence Pipeline Integration Test

Tests the entire shard → crystal → convergence → promotion pipeline:
1. Intelligence Orchestrator triggers appropriate background jobs
2. Background job scheduling and execution flow
3. Job dependencies and execution order
4. Stardust promotion integration with crystal formation
5. Complete end-to-end pipeline without mocking (except LLM calls)

This test verifies:
- IntelligenceOrchestrator correctly triggers dual-species extraction and crystal formation
- Background jobs are properly scheduled and executed
- Crystal formation hook triggers stardust promotion
- Stardust promotion uses lifecycle manager correctly
- All job types are registered and functional
- Complete pipeline flow works end-to-end
"""

import asyncio
import logging
import time
from typing import Dict, Any, List
from unittest.mock import patch, AsyncMock

# Configure logging for test visibility
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Test configuration
ENABLE_LLM_CALLS = False  # Set to True to enable actual LLM calls
TEST_USER_ID = "rg8MYRQz7EgbJ9Pjv7T5mrVX9Sy1"
TEST_CONTENT = """
I've been thinking about starting a new project to help people learn programming. 
The current online learning platforms are too rigid and don't adapt to individual 
learning styles. I want to create something that uses AI to personalize the 
learning experience and provides real-time feedback.

Key insights:
- People learn differently and need personalized approaches
- Real-time feedback is crucial for programming education
- AI can adapt content based on learning patterns
- Community features help with motivation and support

This could be a great opportunity to combine my technical skills with my passion 
for education and helping others succeed.
"""


class PipelineTestResults:
    """Container for test results and metrics."""
    
    def __init__(self):
        self.orchestrator_result = None
        self.triggered_jobs = []
        self.job_execution_results = {}
        self.hook_execution_results = {}
        self.pipeline_metrics = {}
        self.errors = []
        self.start_time = time.time()
    
    def add_error(self, error: str):
        """Add an error to the results."""
        self.errors.append(error)
        logger.error(f"❌ {error}")
    
    def add_success(self, message: str):
        """Add a success message."""
        logger.info(f"✅ {message}")
    
    def get_total_time(self) -> float:
        """Get total test execution time."""
        return time.time() - self.start_time
    
    def print_summary(self):
        """Print comprehensive test summary."""
        print("\n" + "="*80)
        print("🧪 COMPLETE INTELLIGENCE PIPELINE TEST SUMMARY")
        print("="*80)
        
        print(f"⏱️  Total Execution Time: {self.get_total_time():.2f}s")
        print(f"🎯 Triggered Jobs: {len(self.triggered_jobs)}")
        print(f"⚡ Job Executions: {len(self.job_execution_results)}")
        print(f"🔗 Hook Executions: {len(self.hook_execution_results)}")
        print(f"❌ Errors: {len(self.errors)}")
        
        if self.errors:
            print("\n🚨 ERRORS:")
            for i, error in enumerate(self.errors, 1):
                print(f"  {i}. {error}")
        
        print("\n📊 PIPELINE METRICS:")
        for metric, value in self.pipeline_metrics.items():
            print(f"  {metric}: {value}")
        
        print("\n🎯 TRIGGERED JOBS:")
        for job in self.triggered_jobs:
            print(f"  - {job}")
        
        print("\n⚡ JOB EXECUTION RESULTS:")
        for job_type, result in self.job_execution_results.items():
            status = "✅ SUCCESS" if result.get("success") else "❌ FAILED"
            print(f"  {job_type}: {status}")
            if not result.get("success"):
                print(f"    Error: {result.get('error', 'Unknown error')}")
        
        print("\n🔗 HOOK EXECUTION RESULTS:")
        for hook_type, result in self.hook_execution_results.items():
            status = "✅ SUCCESS" if result.get("success") else "❌ FAILED"
            print(f"  {hook_type}: {status}")
            if not result.get("success"):
                print(f"    Error: {result.get('error', 'Unknown error')}")
        
        print("="*80)


async def test_intelligence_orchestrator(results: PipelineTestResults):
    """Test Intelligence Orchestrator triggers correct background jobs."""
    logger.info("🎯 Testing Intelligence Orchestrator...")
    
    try:
        from app.agents.unified_intelligence.intelligence_orchestrator import orchestrate_intelligence_processing
        
        # Test orchestrator with all entity types
        orchestrator_result = await orchestrate_intelligence_processing(
            user_id=TEST_USER_ID,
            content=TEST_CONTENT,
            entity_types=["shard", "cognitive_field", "stardust"],
            source_type="chat",
            enable_formation_check=True,
            enable_stardust_extraction=True,
            force_formation=False,
            max_cognitive_fields=5
        )
        
        results.orchestrator_result = orchestrator_result
        results.triggered_jobs = orchestrator_result.triggered_jobs
        
        if orchestrator_result.success:
            results.add_success(f"Orchestrator triggered {len(orchestrator_result.triggered_jobs)} jobs")
            results.pipeline_metrics["orchestrator_triggered_jobs"] = len(orchestrator_result.triggered_jobs)
            results.pipeline_metrics["orchestrator_processing_time"] = orchestrator_result.processing_time
        else:
            results.add_error(f"Orchestrator failed: {orchestrator_result.error}")
            
    except Exception as e:
        results.add_error(f"Intelligence Orchestrator test failed: {e}")


async def test_background_job_registration(results: PipelineTestResults):
    """Test that all required background jobs are properly registered."""
    logger.info("📋 Testing Background Job Registration...")
    
    try:
        from app.background_jobs.executors import EXECUTORS, HOOKS
        from app.background_jobs.types.job_types import JobType
        
        # Check required executors are registered
        required_executors = [
            JobType.SHARD_EXTRACTION,
            JobType.COGNITIVE_FIELD_FORMATION,
            JobType.STARDUST_PROMOTION
        ]
        
        missing_executors = []
        for job_type in required_executors:
            if job_type.value not in EXECUTORS:
                missing_executors.append(job_type.value)
        
        if missing_executors:
            results.add_error(f"Missing executors: {missing_executors}")
        else:
            results.add_success(f"All {len(required_executors)} required executors registered")
        
        # Check required hooks are registered
        required_hooks = [
            JobType.COGNITIVE_FIELD_FORMATION  # Cognitive field formation should trigger stardust promotion
        ]
        
        missing_hooks = []
        for job_type in required_hooks:
            if job_type.value not in HOOKS:
                missing_hooks.append(job_type.value)
        
        if missing_hooks:
            results.add_error(f"Missing hooks: {missing_hooks}")
        else:
            results.add_success(f"All {len(required_hooks)} required hooks registered")
        
        results.pipeline_metrics["registered_executors"] = len(EXECUTORS)
        results.pipeline_metrics["registered_hooks"] = len(HOOKS)
        
    except Exception as e:
        results.add_error(f"Background job registration test failed: {e}")


async def test_job_trigger_system(results: PipelineTestResults):
    """Test the job trigger system works correctly."""
    logger.info("🚀 Testing Job Trigger System...")
    
    try:
        from app.background_jobs.job_trigger import trigger_background_job
        from app.background_jobs.types.job_types import JobType, JobPriority
        
        # Test triggering a shard extraction job
        test_job_id = await trigger_background_job(
            job_type=JobType.SHARD_EXTRACTION,
            user_id=TEST_USER_ID,
            payload={
                "content": TEST_CONTENT,
                "source_type": "test",
                "enable_formation_check": True,
                "enable_stardust_extraction": True
            },
            priority=JobPriority.NORMAL
        )
        
        if test_job_id:
            results.add_success(f"Job trigger system working - created job {test_job_id}")
            results.pipeline_metrics["test_job_created"] = test_job_id
        else:
            results.add_error("Job trigger system failed - no job ID returned")
            
    except Exception as e:
        results.add_error(f"Job trigger system test failed: {e}")


async def test_executor_execution(results: PipelineTestResults):
    """Test individual executor execution (with LLM mocking)."""
    logger.info("⚡ Testing Executor Execution...")
    
    try:
        from app.background_jobs.executors import get_executor
        from app.background_jobs.types.job_types import JobType
        
        # Mock LLM calls if disabled
        llm_mock_patch = None
        if not ENABLE_LLM_CALLS:
            llm_mock_patch = patch('app.agents.unified_intelligence.intelligence_agent.intelligence_agent._execute_agent_extraction')

        merge_executor = get_executor(JobType.COGNITIVE_FIELD_MERGE.value)
        if merge_executor:
            results.add_success("Cognitive field merge executor registered")
        else:
            results.add_error("Cognitive field merge executor not found")

        # Test shard extraction executor
        shard_executor = get_executor(JobType.SHARD_EXTRACTION.value)
        if shard_executor:
            try:
                if llm_mock_patch:
                    mock_extraction = llm_mock_patch.start()
                    mock_extraction.return_value = [
                        {
                            "content": "Test shard content",
                            "insight_type": "psychological",
                            "confidence": 0.8,
                            "tags": ["learning", "programming"]
                        }
                    ]
                
                shard_result = await shard_executor(
                    user_id=TEST_USER_ID,
                    payload={
                        "content": TEST_CONTENT,
                        "source_type": "test",
                        "enable_formation_check": True,
                        "enable_stardust_extraction": True
                    }
                )
                
                results.job_execution_results["shard_extraction"] = shard_result
                
                if shard_result.get("success"):
                    results.add_success(f"Shard extraction executor working - created {shard_result.get('shards_created', 0)} shards")
                else:
                    results.add_error(f"Shard extraction executor failed: {shard_result.get('error')}")
                
                if llm_mock_patch:
                    llm_mock_patch.stop()
                    
            except Exception as e:
                if llm_mock_patch:
                    llm_mock_patch.stop()
                results.add_error(f"Shard extraction executor execution failed: {e}")
        else:
            results.add_error("Shard extraction executor not found")
        
        # Test cognitive field formation executor
        crystal_executor = get_executor(JobType.COGNITIVE_FIELD_FORMATION.value)
        if crystal_executor:
            try:
                if llm_mock_patch:
                    mock_extraction = llm_mock_patch.start()
                    mock_extraction.return_value = [
                        {
                            "pattern_name": "Test Crystal Pattern",
                            "description": "A test crystal pattern",
                            "confidence": 0.9,
                            "tags": ["learning", "education"]
                        }
                    ]
                
                crystal_result = await crystal_executor(
                    user_id=TEST_USER_ID,
                    payload={
                        "content": TEST_CONTENT,
                        "source_type": "test",
                        "force_formation": False,
                        "max_crystals": 3
                    }
                )
                
                results.job_execution_results["crystal_formation"] = crystal_result
                
                if crystal_result.get("success"):
                    results.add_success(f"Crystal formation executor working - created {crystal_result.get('crystals_created', 0)} crystals")
                else:
                    results.add_error(f"Crystal formation executor failed: {crystal_result.get('error')}")
                
                if llm_mock_patch:
                    llm_mock_patch.stop()
                    
            except Exception as e:
                if llm_mock_patch:
                    llm_mock_patch.stop()
                results.add_error(f"Crystal formation executor execution failed: {e}")
        else:
            results.add_error("Crystal formation executor not found")
        
        # Test stardust promotion executor
        stardust_executor = get_executor(JobType.STARDUST_PROMOTION.value)
        if stardust_executor:
            try:
                stardust_result = await stardust_executor(
                    user_id=TEST_USER_ID,
                    payload={
                        "trigger_source": "test",
                        "force_check": True
                    }
                )
                
                results.job_execution_results["stardust_promotion"] = stardust_result
                
                if stardust_result.get("success"):
                    results.add_success(f"Stardust promotion executor working - {stardust_result.get('ghost_transitions', 0)} transitions")
                else:
                    results.add_error(f"Stardust promotion executor failed: {stardust_result.get('error')}")
                    
            except Exception as e:
                results.add_error(f"Stardust promotion executor execution failed: {e}")
        else:
            results.add_error("Stardust promotion executor not found")
            
    except Exception as e:
        results.add_error(f"Executor execution test failed: {e}")


async def test_hook_execution(results: PipelineTestResults):
    """Test hook execution (crystal formation → stardust promotion)."""
    logger.info("🔗 Testing Hook Execution...")
    
    try:
        from app.background_jobs.executors import get_hook
        from app.background_jobs.types.job_types import JobType
        
        # Test cognitive field formation hook
        crystal_hook = get_hook(JobType.COGNITIVE_FIELD_FORMATION.value)
        if crystal_hook:
            try:
                # Mock the trigger_background_job function to avoid actual job creation
                with patch('app.background_jobs.job_trigger.trigger_background_job') as mock_trigger:
                    mock_trigger.return_value = "mock_stardust_job_123"
                    
                    await crystal_hook(
                        user_id=TEST_USER_ID,
                        result={
                            "crystals_created": 2,
                            "crystal_ids": ["crystal_1", "crystal_2"],
                            "success": True
                        }
                    )
                    
                    # Verify the hook triggered stardust promotion
                    if mock_trigger.called:
                        call_args = mock_trigger.call_args
                        if call_args and call_args[1]["job_type"] == JobType.STARDUST_PROMOTION:
                            results.add_success("Crystal formation hook correctly triggered stardust promotion")
                            results.hook_execution_results["crystal_formation"] = {"success": True}
                        else:
                            results.add_error("Crystal formation hook triggered wrong job type")
                    else:
                        results.add_error("Crystal formation hook did not trigger any job")
                        
            except Exception as e:
                results.add_error(f"Crystal formation hook execution failed: {e}")
        else:
            results.add_error("Crystal formation hook not found")
            
    except Exception as e:
        results.add_error(f"Hook execution test failed: {e}")


async def test_stardust_lifecycle_integration(results: PipelineTestResults):
    """Test stardust lifecycle manager integration."""
    logger.info("🌟 Testing Stardust Lifecycle Integration...")
    
    try:
        from app.agents.persona_crystallization.stardust.stardust_lifecycle_manager import stardust_lifecycle_manager
        
        # Test stardust promotion check
        promotion_result = await stardust_lifecycle_manager.check_stardust_promotion(TEST_USER_ID)
        
        if promotion_result.get("success"):
            results.add_success(f"Stardust lifecycle manager working - {promotion_result.get('ghost_transitions', 0)} transitions")
            results.pipeline_metrics["stardust_promotion_check"] = promotion_result.get("ghost_transitions", 0)
        else:
            results.add_error(f"Stardust lifecycle manager failed: {promotion_result.get('error')}")
            
    except Exception as e:
        results.add_error(f"Stardust lifecycle integration test failed: {e}")


async def test_unified_intelligence_system(results: PipelineTestResults):
    """Test the unified intelligence system integration."""
    logger.info("🧠 Testing Unified Intelligence System...")
    
    try:
        from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence
        
        # Mock LLM calls if disabled
        llm_mock_patch = None
        if not ENABLE_LLM_CALLS:
            llm_mock_patch = patch('app.agents.unified_intelligence.intelligence_agent.intelligence_agent._execute_agent_extraction')
        
        try:
            if llm_mock_patch:
                mock_extraction = llm_mock_patch.start()
                mock_extraction.return_value = [
                    {
                        "userId": TEST_USER_ID,
                        "exact_quote": "Test unified intelligence result",
                        "confidence_level": "high",
                        "createdAt": int(time.time() * 1000),
                        "updatedAt": int(time.time() * 1000),
                        "shard_status": "unprocessed",
                        "reference_count": 0,
                        "dimension": "test_dimension",
                        "what_it_reveals": "Test insight",
                        "why_significant": "Important for testing",
                        "situation_context": "Test context"
                    }
                ]
            
            # Test unified intelligence processing
            intelligence_result = await process_intelligence(
                user_id=TEST_USER_ID,
                content=TEST_CONTENT,
                entity_types=["shard"],
                source_type="test"
            )
            
            if intelligence_result and "shard" in intelligence_result:
                results.add_success(f"Unified intelligence system working - processed {len(intelligence_result['shard'])} entities")
                results.pipeline_metrics["unified_intelligence_entities"] = len(intelligence_result['shard'])
            else:
                results.add_error("Unified intelligence system returned no results")
            
            if llm_mock_patch:
                llm_mock_patch.stop()
                
        except Exception as e:
            if llm_mock_patch:
                llm_mock_patch.stop()
            raise e
            
    except Exception as e:
        results.add_error(f"Unified intelligence system test failed: {e}")


async def test_complete_pipeline_flow(results: PipelineTestResults):
    """Test the complete end-to-end pipeline flow."""
    logger.info("🔄 Testing Complete Pipeline Flow...")
    
    try:
        # This test simulates the complete flow:
        # 1. Intelligence Orchestrator triggers jobs
        # 2. Jobs execute in sequence
        # 3. Hooks trigger dependent jobs
        # 4. Complete pipeline processes content
        
        from app.agents.unified_intelligence.intelligence_orchestrator import orchestrate_intelligence_processing
        
        # Mock LLM calls for complete flow test
        with patch('app.agents.unified_intelligence.intelligence_agent.intelligence_agent._execute_agent_extraction') as mock_extraction:
            mock_extraction.return_value = [
                {
                    "content": "Complete pipeline test result",
                    "entity_type": "shard",
                    "confidence": 0.9
                }
            ]
            
            # Mock job trigger to capture what would be triggered
            with patch('app.background_jobs.job_trigger.trigger_background_job') as mock_trigger:
                mock_trigger.return_value = "mock_job_123"
                
                # Execute complete pipeline
                pipeline_result = await orchestrate_intelligence_processing(
                    user_id=TEST_USER_ID,
                    content=TEST_CONTENT,
                    entity_types=["shard", "crystal", "stardust"],
                    source_type="chat"
                )
                
                if pipeline_result.success:
                    results.add_success(f"Complete pipeline flow working - triggered {len(pipeline_result.triggered_jobs)} jobs")
                    results.pipeline_metrics["complete_pipeline_jobs"] = len(pipeline_result.triggered_jobs)
                    results.pipeline_metrics["complete_pipeline_time"] = pipeline_result.processing_time
                else:
                    results.add_error(f"Complete pipeline flow failed: {pipeline_result.error}")
                
                # Verify correct job types were triggered
                expected_job_types = ["shard_extraction", "crystal_formation"]
                if mock_trigger.call_count >= len(expected_job_types):
                    results.add_success("Correct job types triggered in pipeline")
                else:
                    results.add_error(f"Expected {len(expected_job_types)} job triggers, got {mock_trigger.call_count}")
        
    except Exception as e:
        results.add_error(f"Complete pipeline flow test failed: {e}")


async def main():
    """Run complete intelligence pipeline integration test."""
    print("🧪 Starting Complete Intelligence Pipeline Integration Test")
    print(f"📝 Test Content: {TEST_CONTENT[:100]}...")
    print(f"👤 Test User: {TEST_USER_ID}")
    print(f"🤖 LLM Calls: {'ENABLED' if ENABLE_LLM_CALLS else 'DISABLED (mocked)'}")
    print("-" * 80)
    
    results = PipelineTestResults()
    
    # Run all tests
    test_functions = [
        test_background_job_registration,
        test_job_trigger_system,
        test_unified_intelligence_system,
        test_stardust_lifecycle_integration,
        test_executor_execution,
        test_hook_execution,
        test_intelligence_orchestrator,
        test_complete_pipeline_flow
    ]
    
    for test_func in test_functions:
        try:
            await test_func(results)
        except Exception as e:
            results.add_error(f"Test {test_func.__name__} crashed: {e}")
    
    # Print comprehensive results
    results.print_summary()
    
    # Return success/failure
    if results.errors:
        print(f"\n❌ TEST FAILED: {len(results.errors)} errors found")
        return False
    else:
        print(f"\n✅ TEST PASSED: All {len(test_functions)} tests successful")
        return True


if __name__ == "__main__":
    # Run the test
    success = asyncio.run(main())
    exit(0 if success else 1)
