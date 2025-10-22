#!/usr/bin/env python3
"""
Test script to verify Convergence-Convex integration.

This script tests:
1. Convex storage backend registration
2. Convergence framework using Convex storage
3. Data persistence to Convex
4. Data retrieval from Convex
"""

import asyncio
import json
import logging
import os
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

logger = logging.getLogger(__name__)


async def test_convex_storage_direct():
    """Test ConvexStorage directly."""
    logger.info("🧪 Testing ConvexStorage directly...")
    
    try:
        from convergence.storage.convex import ConvexStorage
        
        # Get Convex URL from environment
        convex_url = os.getenv("CONVEX_HTTP_URL")
        if not convex_url:
            logger.error("❌ CONVEX_HTTP_URL environment variable not set")
            return False
        
        logger.info(f"🔗 Using Convex URL: {convex_url}")
        
        # Test direct storage operations
        async with ConvexStorage(convex_url=convex_url) as storage:
            # Test save
            test_key = "test:convergence:integration"
            test_value = {
                "system_name": "test_system",
                "best_config": {"threshold": 0.5, "limit": 10},
                "best_score": 0.85,
                "timestamp": "2025-01-19T17:30:00Z"
            }
            
            logger.info(f"💾 Saving test data with key: {test_key}")
            await storage.save(test_key, test_value)
            
            # Test load
            logger.info(f"📖 Loading test data with key: {test_key}")
            loaded_value = await storage.load(test_key)
            
            if loaded_value == test_value:
                logger.info("✅ Direct ConvexStorage test PASSED")
                return True
            else:
                logger.error("❌ Direct ConvexStorage test FAILED - data mismatch")
                return False
                
    except Exception as e:
        logger.error(f"❌ Direct ConvexStorage test FAILED: {e}")
        return False


async def test_convergence_with_convex():
    """Test Convergence framework using Convex storage."""
    logger.info("🧪 Testing Convergence framework with Convex storage...")
    
    try:
        from convergence import run_optimization
        from convergence.storage import get_storage_registry
        
        # Get Convex URL from environment
        convex_url = os.getenv("CONVEX_HTTP_URL")
        if not convex_url:
            logger.error("❌ CONVEX_HTTP_URL environment variable not set")
            return False
        
        logger.info(f"🔗 Using Convex URL: {convex_url}")
        
        # Register Convex storage backend
        try:
            from convergence.storage.convex import ConvexStorage
            registry = get_storage_registry()
            
            if not registry.is_registered("convex"):
                logger.info("📝 Registering Convex storage backend")
                registry.register("convex", ConvexStorage)
            else:
                logger.info("✅ Convex storage backend already registered")
                
        except Exception as e:
            logger.error(f"❌ Failed to register Convex storage: {e}")
            return False
        
        # Create a simple Convergence config that uses Convex storage
        config = {
            "api": {
                "name": "test_convergence_convex",
                "endpoint": "http://localhost:8000/test",
                "mock_mode": True,  # Use mock mode for testing
                "request": {
                    "method": "POST",
                    "headers": {"Content-Type": "application/json"},
                    "timeout_seconds": 30
                },
                "auth": {"type": "none"}
            },
            "search_space": {
                "parameters": {
                    "threshold": {"type": "continuous", "min": 0.1, "max": 0.9, "step": 0.1},
                    "limit": {"type": "discrete", "values": [5, 7, 10, 12, 15]}
                }
            },
            "evaluation": {
                "test_cases": {
                    "inline": [
                        {
                            "id": "test_1",
                            "input": {"query": "test query"},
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
                    "generations": 2,  # Small for testing
                    "population_size": 3,  # Small for testing
                    "mutation_rate": 0.1,
                    "crossover_rate": 0.5,
                    "elite_size": 1
                },
                "execution": {
                    "parallel_workers": 1,
                    "max_retries": 1,
                    "early_stopping": {
                        "enabled": True,
                        "patience": 1,
                        "min_improvement": 0.01
                    }
                }
            },
            "society": {
                "enabled": True,
                "storage": {
                    "backend": "convex",
                    "convex_url": convex_url,
                    "api_key": os.getenv("CONVEX_API_KEY")  # Optional
                }
            }
        }
        
        logger.info("🚀 Running Convergence optimization with Convex storage...")
        logger.info(f"📊 Config: {json.dumps(config, indent=2)}")
        
        # Run optimization
        result = await run_optimization(config_dict=config)
        
        if result.get("success"):
            logger.info("✅ Convergence optimization completed successfully")
            logger.info(f"📈 Best Score: {result.get('best_score', 0):.4f}")
            logger.info(f"🔧 Best Config: {result.get('best_config', {})}")
            logger.info(f"📊 Configs Generated: {result.get('configs_generated', 0)}")
            logger.info(f"💾 Configs Saved: {result.get('configs_saved', 0)}")
            logger.info(f"🆔 Run ID: {result.get('optimization_run_id', 'N/A')}")
            
            # Verify data was saved to Convex
            logger.info("🔍 Verifying data was saved to Convex...")
            
            # Try to load the best config from Convex
            async with ConvexStorage(convex_url=convex_url) as storage:
                try:
                    # Look for optimization results in Convex
                    keys = await storage.list_keys("optimization:")
                    logger.info(f"📋 Found {len(keys)} optimization keys in Convex")
                    
                    if keys:
                        logger.info("✅ Data successfully persisted to Convex!")
                        for key in keys[:3]:  # Show first 3 keys
                            logger.info(f"   🔑 {key}")
                        return True
                    else:
                        logger.warning("⚠️ No optimization data found in Convex")
                        return False
                        
                except Exception as e:
                    logger.error(f"❌ Failed to verify Convex data: {e}")
                    return False
        else:
            logger.error(f"❌ Convergence optimization failed: {result.get('error', 'Unknown error')}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Convergence-Convex integration test FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests."""
    logger.info("🚀 Starting Convergence-Convex Integration Tests")
    logger.info("=" * 60)
    
    # Check environment
    convex_url = os.getenv("CONVEX_HTTP_URL")
    if not convex_url:
        logger.error("❌ CONVEX_HTTP_URL environment variable not set")
        logger.error("   Please set: export CONVEX_HTTP_URL=https://your-deployment.convex.site")
        return
    
    logger.info(f"🔗 Convex URL: {convex_url}")
    logger.info(f"🔑 API Key: {'Set' if os.getenv('CONVEX_API_KEY') else 'Not set (optional)'}")
    
    # Test 1: Direct ConvexStorage
    logger.info("\n" + "=" * 60)
    logger.info("TEST 1: Direct ConvexStorage")
    logger.info("=" * 60)
    
    test1_passed = await test_convex_storage_direct()
    
    # Test 2: Convergence with Convex
    logger.info("\n" + "=" * 60)
    logger.info("TEST 2: Convergence Framework with Convex Storage")
    logger.info("=" * 60)
    
    test2_passed = await test_convergence_with_convex()
    
    # Summary
    logger.info("\n" + "=" * 60)
    logger.info("TEST SUMMARY")
    logger.info("=" * 60)
    
    logger.info(f"🧪 Test 1 (Direct ConvexStorage): {'✅ PASSED' if test1_passed else '❌ FAILED'}")
    logger.info(f"🧪 Test 2 (Convergence + Convex): {'✅ PASSED' if test2_passed else '❌ FAILED'}")
    
    if test1_passed and test2_passed:
        logger.info("🎉 ALL TESTS PASSED! Convergence-Convex integration is working!")
    else:
        logger.error("💥 SOME TESTS FAILED! Check the logs above for details.")
    
    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
