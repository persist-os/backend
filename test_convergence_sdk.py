"""
Test script to verify Convergence SDK integration.

Run this after installing the-convergence package.
"""

import asyncio
import sys


async def test_import():
    """Test that Convergence SDK can be imported."""
    try:
        from convergence import run_optimization, __version__
        print(f"✅ Convergence SDK imported successfully")
        print(f"   Version: {__version__}")
        return True
    except ImportError as e:
        print(f"❌ Failed to import Convergence SDK: {e}")
        print(f"\nTo fix:")
        print(f"  cd /path/to/the-convergence")
        print(f"  pip install -e .")
        return False


async def test_basic_optimization():
    """Test basic optimization with mock mode."""
    from convergence import run_optimization
    
    print("\n🧪 Testing basic optimization (mock mode)...")
    
    config = {
        "api": {
            "name": "test_api",
            "endpoint": "http://localhost:8000/test",
            "mock_mode": True,  # Use mock for testing
            "request": {
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "timeout_seconds": 30
            },
            "auth": {"type": "none"}
        },
        "search_space": {
            "parameters": {
                "threshold": {"type": "continuous", "min": 0.1, "max": 0.5},
                "limit": {"type": "discrete", "values": [5, 10, 15, 20]}
            }
        },
        "evaluation": {
            "test_cases": {
                "inline": [
                    {
                        "id": "test_1",
                        "input": {"query": "test"},
                        "expected": {"score": 0.8}
                    }
                ]
            },
            "metrics": {
                "accuracy": {"weight": 1.0, "type": "exact_match"}
            }
        },
        "optimization": {
            "algorithm": "mab_evolution",
            "evolution": {
                "generations": 2,  # Quick test
                "population_size": 5,
                "mutation_rate": 0.1,
                "crossover_rate": 0.5,
                "elite_size": 1
            },
            "execution": {
                "parallel_workers": 1,
                "max_retries": 2,
                "early_stopping": {
                    "enabled": True,
                    "patience": 2,
                    "min_improvement": 0.01
                }
            }
        },
        "output": {
            "save_path": "./test_results",
            "formats": ["json"]
        },
        "legacy": {"enabled": False},
        "society": {"enabled": False}
    }
    
    try:
        result = await run_optimization(config_dict=config)
        
        if result["success"]:
            print(f"✅ Optimization completed successfully")
            print(f"   Best config: {result['best_config']}")
            print(f"   Best score: {result['best_score']:.3f}")
            print(f"   Configs generated: {result['configs_generated']}")
            return True
        else:
            print(f"❌ Optimization failed: {result.get('error')}")
            return False
    
    except Exception as e:
        print(f"❌ Error during optimization: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_backend_integration():
    """Test integration with backend executor."""
    print("\n🧪 Testing backend executor integration...")
    
    try:
        from app.background_jobs.executors.convergence_optimization import (
            execute_convergence_optimization,
            _build_convergence_config
        )
        
        print("✅ Backend executor imports work")
        
        # Test config builder
        payload = {
            "system_name": "test_system",
            "config_type": "mab_params",
            "generations": 2,
            "population_size": 5
        }
        
        config = _build_convergence_config(payload)
        print(f"✅ Config builder works")
        print(f"   System: {config['api']['name']}")
        print(f"   Generations: {config['optimization']['evolution']['generations']}")
        
        return True
    
    except Exception as e:
        print(f"❌ Backend integration test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests."""
    print("=" * 70)
    print("Convergence SDK Integration Tests")
    print("=" * 70)
    
    # Test 1: Import
    if not await test_import():
        print("\n❌ Installation required. Exiting.")
        sys.exit(1)
    
    # Test 2: Basic optimization
    if not await test_basic_optimization():
        print("\n⚠️  Basic optimization failed")
    
    # Test 3: Backend integration
    if not await test_backend_integration():
        print("\n⚠️  Backend integration needs work")
    
    print("\n" + "=" * 70)
    print("✅ All tests completed!")
    print("=" * 70)
    print("\nNext steps:")
    print("  1. Review test results above")
    print("  2. Check SDK_USAGE.md for usage examples")
    print("  3. Run actual optimization with real config")


if __name__ == "__main__":
    asyncio.run(main())

