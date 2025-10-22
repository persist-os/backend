#!/usr/bin/env python3
"""
Convergence Config Seeder - Create Initial MAB Configs

This script creates initial Convergence configs so the MAB system can load them.
Without these configs, the MAB falls back to hardcoded arms and doesn't integrate with RL.

Usage:
    python seed_convergence_configs.py
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).parent
sys.path.insert(0, str(backend_path))

from app.convex_toolkit.api.convergence_convex import save_config

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def seed_convergence_configs():
    """Create initial Convergence configs for MAB system"""
    
    print("🌱 Seeding Convergence Configs for MAB Integration")
    print("=" * 60)
    
    # Define test configs that match the hardcoded arms
    test_configs = [
        {
            "name": "High Confidence Only",
            "params": {
                "threshold": 0.6,
                "limit": 5,
                "content_types": ["crystal"],
                "shard_params": {
                    "limit": 10,
                    "min_confidence": "high",
                    "dimensions": None,
                    "keywords": None,
                    "tags": None
                }
            },
            "score": 0.85,
            "rank": 1
        },
        {
            "name": "Medium Confidence Broad", 
            "params": {
                "threshold": 0.35,
                "limit": 10,
                "content_types": ["crystal", "note", "conversation"],
                "shard_params": {
                    "limit": 20,
                    "min_confidence": "medium",
                    "dimensions": None,
                    "keywords": None,
                    "tags": None
                }
            },
            "score": 0.78,
            "rank": 2
        },
        {
            "name": "All Confidence Massive",
            "params": {
                "threshold": 0.1,
                "limit": 20,
                "content_types": ["crystal", "note", "conversation"],
                "shard_params": {
                    "limit": 50,
                    "min_confidence": "low",
                    "dimensions": None,
                    "keywords": None,
                    "tags": None
                }
            },
            "score": 0.72,
            "rank": 3
        },
        {
            "name": "Vector-Heavy Minimal Shards",
            "params": {
                "threshold": 0.4,
                "limit": 15,
                "content_types": ["crystal", "note"],
                "shard_params": {
                    "limit": 5,
                    "min_confidence": "high",
                    "dimensions": None,
                    "keywords": None,
                    "tags": None
                }
            },
            "score": 0.81,
            "rank": 4
        },
        {
            "name": "Balanced Quality",
            "params": {
                "threshold": 0.45,
                "limit": 10,
                "content_types": ["crystal", "note"],
                "shard_params": {
                    "limit": 10,
                    "min_confidence": "high",
                    "dimensions": None,
                    "keywords": None,
                    "tags": None
                }
            },
            "score": 0.79,
            "rank": 5
        }
    ]
    
    created_configs = []
    
    for i, config in enumerate(test_configs):
        print(f"\n📝 Creating config {i+1}: {config['name']}")
        print("-" * 40)
        
        try:
            result = await save_config(
                system_name="context_enrichment",
                config_type="mab_params",
                params=config["params"],
                score=config["score"],
                rank=config["rank"],
                test_cases_passed=8 + i,  # Vary test cases
                test_cases_total=10,
                optimization_run_id="initial_seed_run",
                algorithm_used="manual_seed",
                version="1.0.0",
                status="active",  # Mark as active so MAB can use them
                generate_embedding=True  # Generate embeddings for vector search
            )
            
            if result.get("success"):
                config_id = result["data"]["configId"]
                created_configs.append(config_id)
                print(f"✅ Created: {config_id}")
                print(f"   Params: {config['params']}")
                print(f"   Score: {config['score']}")
            else:
                print(f"❌ Failed: {result.get('error')}")
                
        except Exception as e:
            print(f"❌ Exception: {e}")
    
    print(f"\n🎉 Seeding Complete!")
    print(f"Created {len(created_configs)} configs:")
    for config_id in created_configs:
        print(f"  - {config_id}")
    
    print(f"\n📋 Next Steps:")
    print(f"1. Check Convex dashboard: convergence_configs table")
    print(f"2. Verify configs have embeddings and contextTag fields")
    print(f"3. Test MAB system - it should now load these configs as arms")
    print(f"4. Send a chat message to trigger context enrichment")
    print(f"5. Check logs for: '[ContextMAB] Loaded X Convergence-optimized arms'")
    
    return created_configs

if __name__ == "__main__":
    asyncio.run(seed_convergence_configs())
