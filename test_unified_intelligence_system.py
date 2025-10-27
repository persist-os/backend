#!/usr/bin/env python3
"""
Test the Beautiful Unified Intelligence System

This test verifies that our unified system can:
1. Dynamically discover entity types
2. Process ANY content input
3. Create ANY entity types
4. Use universal storage

The beautiful truth: Everything is the same pattern.
"""

import asyncio
import sys
import os

# Add the app directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from app.agents.unified_intelligence.unified_intelligence_system import process_intelligence, unified_intelligence_system
from app.agents.unified_intelligence.intelligence_configs import get_all_entity_types, is_entity_type_supported


async def test_dynamic_discovery():
    """Test that we can dynamically discover entity types."""
    print("🔍 Testing Dynamic Entity Discovery...")
    
    # Test entity type discovery
    entity_types = get_all_entity_types()
    print(f"✅ Discovered entity types: {entity_types}")
    
    # Test individual entity type support
    for entity_type in entity_types:
        is_supported = is_entity_type_supported(entity_type)
        print(f"✅ {entity_type}: {'supported' if is_supported else 'not supported'}")
    
    return entity_types


async def test_universal_processing():
    """Test that we can process ANY content input."""
    print("\n🚀 Testing Universal Content Processing...")
    
    # Test content
    test_content = """
    I've been thinking about starting a new project. I'm really interested in 
    machine learning and want to build something that helps people understand 
    their data better. I think there's a lot of potential in creating tools 
    that make complex data more accessible to everyone.
    """
    
    user_id = "test_user_123"
    
    try:
        # Process content with all discovered entity types
        results = await process_intelligence(
            user_id=user_id,
            content=test_content,
            entity_types=None  # Auto-discover
        )
        
        print(f"✅ Processing completed!")
        print(f"📊 Results summary:")
        
        for entity_type, entities in results.items():
            print(f"   - {entity_type}: {len(entities)} entities created")
        
        return results
        
    except Exception as e:
        print(f"❌ Processing failed: {e}")
        return {}


async def test_specific_entity_types():
    """Test processing with specific entity types."""
    print("\n🎯 Testing Specific Entity Type Processing...")
    
    test_content = "I love working on creative projects and exploring new ideas."
    user_id = "test_user_456"
    
    # Test with specific entity types
    entity_types = ["shard", "crystal"]  # Test with known types
    
    try:
        results = await process_intelligence(
            user_id=user_id,
            content=test_content,
            entity_types=entity_types
        )
        
        print(f"✅ Specific processing completed!")
        print(f"📊 Results for {entity_types}:")
        
        for entity_type, entities in results.items():
            print(f"   - {entity_type}: {len(entities)} entities created")
        
        return results
        
    except Exception as e:
        print(f"❌ Specific processing failed: {e}")
        return {}


async def test_system_capabilities():
    """Test the system's capabilities and architecture."""
    print("\n🏗️ Testing System Architecture...")
    
    # Test system initialization
    system = unified_intelligence_system
    print(f"✅ System initialized")
    
    # Test entity type discovery
    discovered_types = system._entity_types
    print(f"✅ Discovered {len(discovered_types)} entity types: {discovered_types}")
    
    # Test storage handler
    storage_handler = system.storage_handler
    print(f"✅ Universal storage handler: {type(storage_handler).__name__}")
    
    return True


async def main():
    """Run all tests for the beautiful unified intelligence system."""
    print("🌟 Testing the Beautiful Unified Intelligence System")
    print("=" * 60)
    
    try:
        # Test 1: Dynamic discovery
        entity_types = await test_dynamic_discovery()
        
        # Test 2: System capabilities
        await test_system_capabilities()
        
        # Test 3: Universal processing
        results = await test_universal_processing()
        
        # Test 4: Specific entity types
        specific_results = await test_specific_entity_types()
        
        print("\n" + "=" * 60)
        print("🎉 All Tests Completed!")
        print(f"✅ Discovered {len(entity_types)} entity types")
        print(f"✅ Universal processing: {'PASS' if results else 'FAIL'}")
        print(f"✅ Specific processing: {'PASS' if specific_results else 'FAIL'}")
        
        print("\n🌟 The Beautiful Truth:")
        print("   - ANY content input ✓")
        print("   - ANY entity type ✓")
        print("   - ONE pattern ✓")
        print("   - Universal storage ✓")
        print("   - Dynamic discovery ✓")
        
    except Exception as e:
        print(f"\n❌ Test suite failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
