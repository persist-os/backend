#!/usr/bin/env python3
"""
Quick test script to verify crystal formation fixes
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents.persona_crystallization.crystal_formation.shard_collector import days_since_created
from app.models.crystal_models import CrystalShard
from datetime import datetime
import time

def test_timestamp_handling():
    """Test the fixed timestamp handling"""
    print("🧪 Testing timestamp handling fixes...")
    
    # Create test shards with different timestamp formats
    test_cases = [
        # Seconds timestamp (normal)
        {"name": "seconds", "timestamp": time.time()},
        # Milliseconds timestamp (JavaScript Date.now())
        {"name": "milliseconds", "timestamp": time.time() * 1000},
        # Microseconds timestamp (high precision)
        {"name": "microseconds", "timestamp": time.time() * 1000000},
    ]
    
    for case in test_cases:
        try:
            # Create a test shard
            shard = CrystalShard(
                user_id="test_user",
                created_at=case["timestamp"],
                exact_quote="Test quote"
            )
            
            # Test the days_since_created function
            days = days_since_created(shard)
            print(f"✅ {case['name']} timestamp ({case['timestamp']:.0f}): {days} days ago")
            
        except Exception as e:
            print(f"❌ {case['name']} timestamp failed: {str(e)}")
            return False
    
    return True

def test_crystal_agent_import():
    """Test the fixed crystal agent import"""
    print("🧪 Testing crystal agent import fixes...")
    
    try:
        from app.agents.persona_crystallization.crystal_formation.crystal_agent import create_crystal_agent
        agent = create_crystal_agent("test_user")
        print(f"✅ Crystal agent created successfully: {type(agent)}")
        
        # Check if agent has run method
        if hasattr(agent, 'run'):
            print("✅ Agent has 'run' method (correct)")
        else:
            print("❌ Agent missing 'run' method")
            return False
            
        return True
        
    except Exception as e:
        print(f"❌ Crystal agent import failed: {str(e)}")
        return False

if __name__ == "__main__":
    print("🚀 Testing Crystal Formation Fixes")
    print("=" * 50)
    
    success = True
    
    # Test timestamp handling
    if not test_timestamp_handling():
        success = False
    
    print()
    
    # Test crystal agent import
    if not test_crystal_agent_import():
        success = False
    
    print()
    print("=" * 50)
    if success:
        print("🎉 All tests passed! Crystal formation fixes are working!")
    else:
        print("💥 Some tests failed. Check the errors above.")
    
    sys.exit(0 if success else 1)
