#!/usr/bin/env python3
"""
Simple Convergence Test - Manual Data Creation

This script creates test data in the convergence_configs table to show you
what the integration looks like without running the full optimization.

Usage:
    python test_convergence_simple.py
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))

from app.convex_toolkit.api.convergence_convex import (
    get_top_configs,
    get_system_stats,
    save_config,
    batch_save_configs
)
from app.agents.shared_services.convergence_service import convergence_service

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def create_test_data():
    """Create test data in convergence_configs table."""
    
    print("🧪 Creating Test Data in convergence_configs")
    print("=" * 50)
    
    # Test 1: Single config creation
    print("\n📝 Test 1: Create single config")
    print("-" * 30)
    
    try:
        config_id = await save_config(
            system_name="context_enrichment",
            config_type="mab_params",
            params={
                "threshold": 0.35,
                "limit": 15,
                "content_types": ["cognitive_field", "note"],
                "shard_params": {
                    "limit": 5,
                    "dimensions": None,
                    "min_confidence": "high",
                    "keywords": None,
                    "tags": None
                }
            },
            score=0.87,
            rank=1,
            test_cases_passed=28,
            test_cases_total=30,
            optimization_run_id="test_run_001",
            algorithm_used="mab_evolution",
            version="1.0.0",
            status="candidate"
        )
        
        print(f"✅ Created config: {config_id}")
        
    except Exception as e:
        print(f"❌ Error creating config: {e}")
        return
    
    # Test 2: Batch config creation
    print("\n📝 Test 2: Create batch configs")
    print("-" * 30)
    
    try:
        batch_configs = [
            {
                "system_name": "context_enrichment",
                "config_type": "mab_params",
                "params": {
                    "threshold": 0.40,
                    "limit": 10,
                    "content_types": ["cognitive_field"],
                    "shard_params": {
                        "limit": 3,
                        "dimensions": None,
                        "min_confidence": "high",
                        "keywords": None,
                        "tags": None
                    }
                },
                "score": 0.82,
                "rank": 2,
                "test_cases_passed": 26,
                "test_cases_total": 30,
                "optimization_run_id": "test_run_001",
                "algorithm_used": "mab_evolution",
                "version": "1.0.0",
                "status": "candidate"
            },
            {
                "system_name": "context_enrichment",
                "config_type": "mab_params",
                "params": {
                    "threshold": 0.30,
                    "limit": 20,
                    "content_types": ["cognitive_field", "note", "conversation"],
                    "shard_params": {
                        "limit": 8,
                        "dimensions": None,
                        "min_confidence": "medium",
                        "keywords": None,
                        "tags": None
                    }
                },
                "score": 0.79,
                "rank": 3,
                "test_cases_passed": 25,
                "test_cases_total": 30,
                "optimization_run_id": "test_run_001",
                "algorithm_used": "mab_evolution",
                "version": "1.0.0",
                "status": "candidate"
            }
        ]
        
        result = await batch_save_configs(batch_configs)
        print(f"✅ Batch created: {result}")
        
    except Exception as e:
        print(f"❌ Error creating batch: {e}")
        return
    
    # Test 3: Check what we created
    print("\n📊 Test 3: Check created data")
    print("-" * 30)
    
    try:
        # Get system stats
        stats = await get_system_stats("context_enrichment")
        print(f"System stats: {stats}")
        
        # Get candidate configs (what we just created)
        candidate_configs = await get_top_configs("context_enrichment", limit=5, status="candidate")
        print(f"\nCandidate configs: {candidate_configs}")
        
        if candidate_configs.get("success"):
            configs = candidate_configs.get("data", [])
            print(f"\nTop {len(configs)} candidate configs:")
            
            for i, config in enumerate(configs, 1):
                print(f"\n  Config {i}:")
                print(f"    ID: {config.get('_id', 'N/A')}")
                print(f"    Score: {config.get('score', 'N/A'):.3f}")
                print(f"    Rank: {config.get('rank', 'N/A')}")
                print(f"    Status: {config.get('status', 'N/A')}")
                print(f"    Params: {config.get('params', {})}")
        else:
            print(f"❌ Error getting candidate configs: {candidate_configs.get('error', 'Unknown error')}")
        
        # Get active configs (should be empty)
        active_configs = await get_top_configs("context_enrichment", limit=5, status="active")
        if active_configs.get("success"):
            active_data = active_configs.get("data", [])
            print(f"\nActive configs: {len(active_data)} (should be 0)")
        
    except Exception as e:
        print(f"❌ Error checking data: {e}")
        return
    
    # Test 4: Test Convergence service
    print("\n🔧 Test 4: Test Convergence service")
    print("-" * 35)
    
    try:
        # Test loading optimized config
        config = await convergence_service.load_optimized_config(
            system_name="context_enrichment",
            rank=1
        )
        
        if config:
            score = config.get('score', 0)
            params = config.get('params', {})
            print(f"✅ Loaded rank 1 config:")
            print(f"   Score: {score if isinstance(score, (int, float)) else 'N/A'}")
            print(f"   Params: {params}")
        else:
            print("⚠️  No rank 1 config found")
        
        # Test loading top configs
        top_configs = await convergence_service.load_top_configs(
            system_name="context_enrichment",
            limit=3
        )
        
        print(f"✅ Loaded {len(top_configs)} top configs")
        for i, cfg in enumerate(top_configs, 1):
            score = cfg.get('score', 0)
            params = cfg.get('params', {})
            score_str = f"{score:.3f}" if isinstance(score, (int, float)) else str(score)
            print(f"  {i}. Score: {score_str}, Params: {params}")
        
    except Exception as e:
        print(f"❌ Error testing service: {e}")
        return
    
    # Test 5: Test Convergence integration
    print("\n🧠 Test 5: Test Convergence integration")
    print("-" * 30)
    
    try:
        from convergence import run_optimization
        
        # Test Convergence SDK optimization
        result = await run_optimization(
            config_dict={
                "api": {
                    "name": "test_optimization",
                    "endpoint": "internal_test",
                    "mock_mode": True
                },
                "search_space": {
                    "parameters": {
                        "threshold": {"type": "continuous", "min": 0.1, "max": 0.8},
                        "limit": {"type": "discrete", "values": [3, 5, 8]}
                    }
                },
                "evaluation": {
                    "test_cases": {"inline": [{"input": {"test": True}, "expected": {"quality": 0.8}}]},
                    "metrics": {"quality": {"weight": 1.0}}
                }
            }
        )
        
        print(f"✅ Convergence optimization result:")
        print(f"  Success: {result.get('success')}")
        print(f"  Best config: {result.get('best_config', {})}")
        print(f"  Best score: {result.get('best_score', 0)}")
        
    except Exception as e:
        print(f"❌ Error testing Convergence: {e}")
        return
    
    print("\n🎉 Test complete!")
    print("=" * 50)
    print("\nWhat you should see:")
    print("1. ✅ 3 configs in convergence_configs table")
    print("2. ✅ System stats showing 3 total configs")
    print("3. ✅ Convergence service loading configs")
    print("4. ✅ MAB system using Convergence configs as arms")
    print("\nNext: Check Convex dashboard to see the data!")


if __name__ == "__main__":
    print("🚀 Simple Convergence Test")
    print("This creates test data without running optimization")
    print("Make sure backend is running on port 8000")
    print("Make sure Convex is connected")
    print()
    
    asyncio.run(create_test_data())
