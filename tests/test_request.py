from convex_toolkit.api import (
    get_creator_by_id,
    list_creators,
    get_creator_social_presence,
    search_creators,
    get_creator_analytics
)
import json
from typing import Any, Dict

def print_response(name: str, response: Dict[str, Any]) -> None:
    """Helper function to print API responses."""
    print(f"\nResponse from {name}:")
    print(json.dumps(response, indent=2))

def test_get_creator_by_id():
    """Test getting a single creator by ID."""
    creator_id = "j972xp29tb6tpjad6tsc50630h7br2hg"  # Example creator ID
    result = get_creator_by_id(creator_id)
    print_response("get_creator_by_id", result)

def test_list_creators():
    """Test listing creators with different filters."""
    # Test without filters
    result = list_creators()
    print_response("list_creators (no filters)", result)
    
    # Test with active filter
    result = list_creators(is_active=True, limit=5)
    print_response("list_creators (active only, limit 5)", result)

def test_creator_social_presence():
    """Test getting creator's social media presence."""
    creator_id = "j972xp29tb6tpjad6tsc50630h7br2hg"  # Example creator ID
    result = get_creator_social_presence(creator_id)
    print_response("get_creator_social_presence", result)

def test_search_creators():
    """Test searching creators by name."""
    search_term = "John"  # Example search term
    result = search_creators(search_term)
    print_response("search_creators", result)

def test_creator_analytics():
    """Test getting creator analytics with different time ranges."""
    creator_id = "j972xp29tb6tpjad6tsc50630h7br2hg"  # Example creator ID
    
    # Test without time range
    result = get_creator_analytics(creator_id)
    print_response("get_creator_analytics (no time range)", result)
    
    # Test with time range (last 30 days)
    from datetime import datetime, timedelta
    end_time = int(datetime.now().timestamp() * 1000)
    start_time = int((datetime.now() - timedelta(days=30)).timestamp() * 1000)
    
    result = get_creator_analytics(
        creator_id,
        start_time=start_time,
        end_time=end_time
    )
    print_response("get_creator_analytics (last 30 days)", result)

def run_all_tests():
    """Run all test functions."""
    print("\n=== Starting Convex API Tests ===\n")
    
    test_functions = [
        test_get_creator_by_id,
        test_list_creators,
        test_creator_social_presence,
        test_search_creators,
        test_creator_analytics
    ]
    
    for test_func in test_functions:
        print(f"\n--- Running {test_func.__name__} ---")
        test_func()
        print("\n" + "="*50)

if __name__ == "__main__":
    run_all_tests()