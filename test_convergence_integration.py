#!/usr/bin/env python3
"""
Test Convergence Integration - End-to-End Testing Script

This script demonstrates how to test the Convergence foundation we built:
1. Triggers a Convergence optimization background job
2. Shows what data appears in convergence_configs table
3. Tests the integration flow

Usage:
    python test_convergence_integration.py
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))

from app.background_jobs.job_trigger import trigger_background_job
from app.background_jobs.types.job_types import JobType, JobPriority
from app.convex_toolkit.api.convergence_convex import (
    get_top_configs,
    get_system_stats,
    save_config
)
from app.agents.shared_services.convergence_service import convergence_service

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_convergence_integration():
    """Test the complete Convergence integration flow."""
    
    print("🧪 Testing Convergence Integration")
    print("=" * 50)
    
    # Test user ID
    test_user_id = "test_user_convergence"
    
    # Step 1: Check initial state
    print("\n📊 Step 1: Check initial state")
    print("-" * 30)
    
    try:
        stats = await get_system_stats("context_enrichment")
        print(f"Initial stats: {stats}")
        
        configs = await get_top_configs("context_enrichment", limit=5)
        print(f"Initial configs: {len(configs)} found")
        
    except Exception as e:
        print(f"❌ Error checking initial state: {e}")
        return
    
    # Step 2: Trigger Convergence optimization job
    print("\n🚀 Step 2: Trigger Convergence optimization")
    print("-" * 40)
    
    payload = {
        "system_name": "context_enrichment",
        "config_type": "mab_params",
        "yaml_path": None,  # Will use mock mode
        "test_cases_path": None,  # Will use inline test cases
        "evaluator_module": None,  # Will use default evaluator
        "top_n": 3,  # Save top 3 configs
        "algorithm": "mab_evolution",
        "generations": 2,  # Quick test (2 generations)
        "population_size": 5,  # Small population for testing
        "mutation_rate": 0.1,
        "crossover_rate": 0.5,
        "elite_size": 2,
        "parallel_workers": 1,
        "max_retries": 2,
        "early_stopping_enabled": True,
        "early_stopping_patience": 1,  # Quick stopping
        "early_stopping_min_improvement": 0.01
    }
    
    try:
        job_id = await trigger_background_job(
            job_type=JobType.CONVERGENCE_OPTIMIZATION,
            user_id=test_user_id,
            payload=payload,
            priority=JobPriority.NORMAL
        )
        
        if job_id:
            print(f"✅ Job triggered successfully: {job_id}")
            print("⏳ Waiting for job to complete...")
            
            # Wait a bit for job to process
            await asyncio.sleep(5)
            
        else:
            print("❌ Failed to trigger job")
            return
            
    except Exception as e:
        print(f"❌ Error triggering job: {e}")
        return
    
    # Step 3: Check results
    print("\n📈 Step 3: Check optimization results")
    print("-" * 35)
    
    try:
        # Check system stats
        stats = await get_system_stats("context_enrichment")
        print(f"Updated stats: {stats}")
        
        # Check configs
        configs_response = await get_top_configs("context_enrichment", limit=5)
        configs = configs_response.get('data', []) if configs_response.get('success') else []
        print(f"Configs found: {len(configs)}")
        
        for i, config in enumerate(configs, 1):
            print(f"\n  Config {i}:")
            print(f"    ID: {config.get('_id', 'N/A')}")
            print(f"    Score: {config.get('score', 'N/A'):.3f}")
            print(f"    Rank: {config.get('rank', 'N/A')}")
            print(f"    Status: {config.get('status', 'N/A')}")
            print(f"    Params: {config.get('params', {})}")
            print(f"    Algorithm: {config.get('algorithm_used', 'N/A')}")
            print(f"    Run ID: {config.get('optimization_run_id', 'N/A')}")
        
    except Exception as e:
        print(f"❌ Error checking results: {e}")
        return
    
    # Step 4: Test Convergence service
    print("\n🔧 Step 4: Test Convergence service")
    print("-" * 35)
    
    try:
        # Test loading optimized config (no fallback - forces optimization)
        config = await convergence_service.load_optimized_config(
            system_name="context_enrichment",
            rank=1
        )
        
        print(f"✅ Loaded config: {config}")
        
        # Test loading top configs (no fallback - forces optimization)
        top_configs = await convergence_service.load_top_configs(
            system_name="context_enrichment",
            limit=3
        )
        
        print(f"✅ Loaded {len(top_configs)} top configs")
        
    except Exception as e:
        print(f"❌ Error testing service: {e}")
        return
    
    # Step 5: Manual config creation (for testing)
    print("\n✏️  Step 5: Test manual config creation")
    print("-" * 40)
    
    try:
        # Create a test config manually
        test_config_response = await save_config(
            system_name="test_system",
            config_type="mab_params",
            params={"threshold": 0.75, "limit": 15, "test": True},
            score=0.95,
            rank=1,
            test_cases_passed=10,
            test_cases_total=10,
            optimization_run_id="manual_test_run",
            algorithm_used="manual_test",
            version="1.0.0",
            status="candidate"
        )
        
        print(f"✅ Created test config: {test_config_response}")
        
        # Check it was created
        test_configs_response = await get_top_configs("test_system", limit=1, status="candidate")
        test_configs = test_configs_response.get('data', []) if test_configs_response.get('success') else []
        if test_configs:
            print(f"✅ Test config found: {test_configs[0]}")
        else:
            print("❌ Test config not found")
        
    except Exception as e:
        print(f"❌ Error creating test config: {e}")
        return
    
    print("\n🎉 Integration test complete!")
    print("=" * 50)
    print("\nNext steps:")
    print("1. Check Convex dashboard for convergence_configs table")
    print("2. Run context enrichment MAB to see Convergence configs in action")
    print("3. Add more systems (crystal_thresholds, intelligence_triggers)")


async def test_context_enrichment_mab():
    """Test the context enrichment MAB integration."""
    
    print("\n🧠 Testing Context Enrichment MAB Integration")
    print("=" * 50)
    
    try:
        # Import the MAB function
        from app.background_jobs.context_enrichment_mab import load_enrichment_arms
        
        # Test loading arms
        arms = await load_enrichment_arms()
        
        print(f"✅ Loaded {len(arms)} enrichment arms:")
        for i, arm in enumerate(arms, 1):
            print(f"  {i}. {arm.get('arm_name', 'Unnamed')}")
            print(f"     Params: {arm.get('params', {})}")
            print(f"     Description: {arm.get('description', 'No description')}")
        
        # Test arm selection
        from app.background_jobs.context_enrichment_mab import select_enrichment_strategy
        
        strategy = await select_enrichment_strategy(
            user_id="test_user_mab",
            agent_type="chat"
        )
        
        print(f"\n✅ Selected strategy: {strategy}")
        
    except Exception as e:
        print(f"❌ Error testing MAB integration: {e}")
        return


if __name__ == "__main__":
    print("🚀 Starting Convergence Integration Tests")
    print("Make sure backend is running on port 8000")
    print("Make sure Redis is running")
    print("Make sure Convex is connected")
    print()
    
    # Run tests in the same event loop to avoid "Event loop is closed" errors
    async def run_all_tests():
        await test_convergence_integration()
        await test_context_enrichment_mab()
    
    asyncio.run(run_all_tests())
