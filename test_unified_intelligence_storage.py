#!/usr/bin/env python3
"""
Test script for the fixed Unified Intelligence System

This script tests the updated UniversalStorageHandler to ensure it properly
creates entities using Pydantic models and Convex functions.
"""

import asyncio
import sys
import os

# Add the backend directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.agents.unified_intelligence.unified_intelligence_system import UniversalStorageHandler


async def test_storage_handler():
    """Test the UniversalStorageHandler with sample data."""
    
    handler = UniversalStorageHandler()
    
    # Test data for each entity type
    test_user_id = "test_user_123"
    
    # Test shard creation
    print("🧪 Testing shard creation...")
    shard_data = [{
        "exact_quote": "I love working in the morning",
        "what_it_reveals": "Morning productivity preference",
        "why_significant": "Shows work pattern preference",
        "situation_context": "During work discussion",
        "dimension": "work_style",
        "confidence_level": "high"
    }]
    
    try:
        shard_results = await handler.store(test_user_id, "shard", shard_data)
        print(f"✅ Shard creation: {len(shard_results)} entities created")
        if shard_results and isinstance(shard_results[0], dict):
            print(f"   First shard ID: {shard_results[0].get('_id', 'No ID')}")
        elif shard_results:
            print(f"   First shard result: {shard_results[0]}")
    except Exception as e:
        print(f"❌ Shard creation failed: {e}")
    
    # Test crystal creation
    print("\n🧪 Testing crystal creation...")
    crystal_data = [{
        "title": "Morning Productivity Pattern",
        "description": "User prefers morning work sessions",
        "core_insight": "Peak productivity occurs in morning hours",
        "dimension": "work_style",
        "shardIds": ["shard_123", "shard_456"],
        "confidence_score": "high"
    }]
    
    try:
        crystal_results = await handler.store(test_user_id, "crystal", crystal_data)
        print(f"✅ Crystal creation: {len(crystal_results)} entities created")
        if crystal_results and isinstance(crystal_results[0], dict):
            print(f"   First crystal ID: {crystal_results[0].get('_id', 'No ID')}")
        elif crystal_results:
            print(f"   First crystal result: {crystal_results[0]}")
    except Exception as e:
        print(f"❌ Crystal creation failed: {e}")
    
    # Test stardust creation
    print("\n🧪 Testing stardust creation...")
    stardust_data = [{
        "name": "Website Development Project",
        "description": "Building a personal website",
        "keywords": ["website", "development", "portfolio"],
        "confidence": 0.8,
        "suggested_project_name": "Personal Portfolio Site",
        "suggested_project_description": "Create a professional portfolio website"
    }]
    
    try:
        stardust_results = await handler.store(test_user_id, "stardust", stardust_data)
        print(f"✅ Stardust creation: {len(stardust_results)} entities created")
        if stardust_results and isinstance(stardust_results[0], dict):
            print(f"   First stardust ID: {stardust_results[0].get('stardustId', 'No ID')}")
        elif stardust_results:
            print(f"   First stardust result: {stardust_results[0]}")
    except Exception as e:
        print(f"❌ Stardust creation failed: {e}")
    
    print("\n🎉 Storage handler test completed!")


if __name__ == "__main__":
    print("🚀 Testing Unified Intelligence System Storage Handler")
    print("=" * 60)
    
    try:
        asyncio.run(test_storage_handler())
    except KeyboardInterrupt:
        print("\n⏹️  Test interrupted by user")
    except Exception as e:
        print(f"\n💥 Test failed with error: {e}")
        import traceback
        traceback.print_exc()
