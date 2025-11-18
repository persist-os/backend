#!/usr/bin/env python3
"""
Test Google Search Tool

Simple test to verify google_search tool works correctly.
"""
import asyncio
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agno.tools.googlesearch import GoogleSearchTools

async def test_google_search():
    """Test google_search tool directly."""
    print("=" * 80)
    print("Testing Google Search Tool")
    print("=" * 80)
    
    # Initialize tool
    print("\n1. Initializing GoogleSearchTools...")
    try:
        search_tools = GoogleSearchTools(
            enable_google_search=True,
            fixed_max_results=5,
            fixed_language="en",
            timeout=10
        )
        print(f"   ✅ GoogleSearchTools initialized: {search_tools.name}")
        print(f"   ✅ Tools available: {len(search_tools.tools)} tool(s)")
    except Exception as e:
        print(f"   ❌ Failed to initialize: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    # Test search
    print("\n2. Testing google_search function...")
    try:
        # Get the google_search method directly from the toolkit instance
        google_search_func = search_tools.google_search
        
        if not google_search_func:
            print("   ❌ google_search function not found")
            return False
        
        print(f"   ✅ Found google_search function")
        
        # Test the underlying library directly
        print("\n3. Testing underlying googlesearch library...")
        try:
            from googlesearch import search as google_search_lib
            print("   ✅ Imported googlesearch library")
            
            print("\n4. Executing direct search: 'latest AI news 2025'...")
            print("   (This may take a few seconds...)")
            # Library signature: search(term, num_results=10, lang='en', ...)
            results_list = list(google_search_lib("latest AI news 2025", num_results=5, lang="en", timeout=10))
            
            print(f"   ✅ Got {len(results_list)} results from library")
            
            if len(results_list) == 0:
                print("\n   ⚠️ WARNING: Library returned 0 results")
                print("   This means Google is blocking the scraper")
                print("   Solutions:")
                print("   1. Use Google Custom Search API (requires API key)")
                print("   2. Use a different search provider")
                print("   3. Add delays/retries")
                return False
            else:
                print(f"\n   ✅ SUCCESS: Library works! Got {len(results_list)} URLs")
                for i, url in enumerate(results_list[:3], 1):
                    print(f"      {i}. {url}")
                return True
        except Exception as e:
            print(f"\n   ❌ Library test failed: {e}")
            import traceback
            traceback.print_exc()
            return False
        
        # Call the function directly (if library test passes)
        print("\n5. Executing via GoogleSearchTools wrapper...")
        result = google_search_func(
            query="latest AI news 2025",
            max_results=5,
            language="en"
        )
        
        print(f"\n4. Result type: {type(result)}")
        print(f"   Result length: {len(result) if isinstance(result, str) else 'N/A'}")
        
        if isinstance(result, str):
            print(f"\n5. Result content (first 500 chars):")
            print("-" * 80)
            print(result[:500])
            print("-" * 80)
            
            # Try to parse as JSON
            import json
            try:
                parsed = json.loads(result)
                print(f"\n6. Parsed JSON: {len(parsed)} results")
                for i, item in enumerate(parsed[:3], 1):
                    print(f"   Result {i}:")
                    print(f"     Title: {item.get('title', 'N/A')[:60]}")
                    print(f"     URL: {item.get('url', 'N/A')[:60]}")
                    print(f"     Description: {item.get('description', 'N/A')[:60]}")
                
                if len(parsed) == 0:
                    print("\n   ⚠️ WARNING: Empty results! This is the problem.")
                    print("   Possible causes:")
                    print("   - Google is blocking the scraper")
                    print("   - Rate limiting")
                    print("   - Network issues")
                    print("   - googlesearch-python library issue")
                    return False
                else:
                    print(f"\n   ✅ SUCCESS: Got {len(parsed)} results")
                    return True
            except json.JSONDecodeError:
                print("\n   ⚠️ Result is not valid JSON")
                print(f"   Raw result: {result}")
                return False
        else:
            print(f"\n   ⚠️ Unexpected result type: {type(result)}")
            print(f"   Result: {result}")
            return False
            
    except Exception as e:
        print(f"\n   ❌ Search failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    print("Starting Google Search Test...\n")
    success = asyncio.run(test_google_search())
    print("\n" + "=" * 80)
    if success:
        print("✅ TEST PASSED: Google search tool works!")
    else:
        print("❌ TEST FAILED: Google search tool returned empty results")
    print("=" * 80)
    sys.exit(0 if success else 1)

