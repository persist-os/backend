#!/usr/bin/env python3
"""
Crystal Generation Test Runner

Simple runner for crystal generation tests without pytest dependency.
"""

import asyncio
import sys
import os

# Add the backend directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_crystal_generation_comprehensive import TestCrystalGenerationComprehensive

async def main():
    """Run the crystal generation tests."""
    print("🚀 Starting Crystal Generation Tests (No Pytest)")
    print("="*80)
    
    test = TestCrystalGenerationComprehensive()
    
    # Run all tests
    tests = [
        ("Shard ID Flow Validation", test.test_shard_id_flow_validation),
        ("Crystal Formation with Context", test.test_crystal_formation_with_existing_context),
        ("Convex-Backend Alignment", test.test_convex_backend_alignment)
    ]
    
    results = {}
    
    for test_name, test_func in tests:
        print(f"\n🧪 Running {test_name}...")
        try:
            result = await test_func()
            results[test_name] = result
            print(f"✅ {test_name} completed")
        except Exception as e:
            print(f"❌ {test_name} failed: {str(e)}")
            results[test_name] = {"error": str(e)}
            import traceback
            traceback.print_exc()
    
    # Final summary
    print("\n" + "="*80)
    print("📊 COMPREHENSIVE TEST RESULTS SUMMARY")
    print("="*80)
    
    for test_name, result in results.items():
        print(f"\n🧪 {test_name}:")
        if "error" in result:
            print(f"  ❌ Failed: {result['error']}")
        else:
            # Print key metrics for each test
            if "id_mapping_correct" in result:
                print(f"  • ID mapping correct: {'✅' if result['id_mapping_correct'] else '❌'}")
            if "vector_search_working" in result:
                print(f"  • Vector search working: {'✅' if result['vector_search_working'] else '❌'}")
            if "formation_success" in result:
                print(f"  • Formation success: {'✅' if result['formation_success'] else '❌'}")
            if "field_mapping_correct" in result:
                print(f"  • Field mapping correct: {'✅' if result['field_mapping_correct'] else '❌'}")
    
    print(f"\n🏆 Tests completed. Check results above for detailed analysis.")

if __name__ == "__main__":
    asyncio.run(main())
