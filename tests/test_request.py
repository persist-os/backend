from convex_toolkit.api import (
    get_creator_by_id,
    list_creators,
    get_creator_social_presence,
    search_creators,
    get_creator_analytics
)
import json
from typing import Any, Dict
from datetime import datetime, timedelta
import pytest

class APITestError(Exception):
    """Custom exception for API test failures"""
    pass

def check_response(response: Dict[str, Any], context: str) -> Dict[str, Any]:
    """
    Check if the response indicates an error and raise an exception if it does.
    
    Args:
        response (Dict[str, Any]): The API response to check
        context (str): Context about the API call for error messages
        
    Returns:
        Dict[str, Any]: The original response if no error
        
    Raises:
        APITestError: If the response contains an error
    """
    if isinstance(response, dict) and "error" in response:
        raise APITestError(f"{context} failed: {response['error']}")
    return response

def print_response(name: str, response: Dict[str, Any]) -> None:
    """Helper function to print API responses."""
    print(f"\nResponse from {name}:")
    print(json.dumps(response, indent=2))

# Example creator IDs for testing
EXAMPLE_CREATOR_IDS = [
    "j973xtdbf2b11wd9f0b14hy5dx7bs3v0",  # Gaming creator
    "j97ccja7xdmwnjjktj5k1rnwah7bsz4e",  # Tech reviewer
    "j97fwts5a4wv8xtc8h66chv1x57br006"   # Fitness creator
]

def test_get_creator_by_id():
    """Test getting a single creator by ID."""
    for creator_id in EXAMPLE_CREATOR_IDS:
        print(f"\nTesting with creator ID: {creator_id}")
        result = get_creator_by_id(creator_id)
        check_response(result, f"get_creator_by_id for {creator_id}")
        print_response("get_creator_by_id", result)
        
        # Verify required fields are present
        assert "_id" in result, "Creator ID missing in response"
        assert "name" in result, "Creator name missing in response"
        assert "email" in result, "Creator email missing in response"

def test_list_creators():
    """Test listing creators with different filters."""
    # Test without filters
    print("\nTesting without filters")
    result = list_creators()
    check_response(result, "list_creators without filters")
    print_response("list_creators (no filters)", result)
    assert isinstance(result, dict), "Expected dictionary response"
    assert "creators" in result, "Expected 'creators' field in response"
    assert isinstance(result["creators"], list), "Expected creators to be a list"
    
    # Test with active filter only
    print("\nTesting with active filter")
    result = list_creators(is_active=True)
    check_response(result, "list_creators with active filter")
    print_response("list_creators (active only)", result)
    if result["creators"]:
        assert all(c.get("isActive", True) for c in result["creators"]), "Found inactive creators in active-only result"
    
    # Test with limit only
    print("\nTesting with limit")
    limit = 2
    result = list_creators(limit=limit)
    check_response(result, "list_creators with limit")
    print_response("list_creators (limit 2)", result)
    assert len(result["creators"]) <= limit, f"Got more creators than limit: {len(result['creators'])} > {limit}"
    
    # Test with both filters
    print("\nTesting with both filters")
    result = list_creators(is_active=True, limit=limit)
    check_response(result, "list_creators with both filters")
    print_response("list_creators (active only, limit 2)", result)
    assert len(result["creators"]) <= limit, f"Got more creators than limit: {len(result['creators'])} > {limit}"
    if result["creators"]:
        assert all(c.get("isActive", True) for c in result["creators"]), "Found inactive creators in active-only result"

def test_creator_social_presence():
    """Test getting creator's social media presence."""
    for creator_id in EXAMPLE_CREATOR_IDS:
        print(f"\nTesting social presence for creator ID: {creator_id}")
        result = get_creator_social_presence(creator_id)
        check_response(result, f"get_creator_social_presence for {creator_id}")
        print_response("get_creator_social_presence", result)
        
        # Verify social accounts structure
        assert "socialAccounts" in result, "Social accounts missing in response"
        assert isinstance(result["socialAccounts"], list), "Social accounts should be a list"
        for account in result["socialAccounts"]:
            assert "platform" in account, "Platform missing in social account"
            assert "username" in account, "Username missing in social account"
            assert "metadata" in account, "Metadata missing in social account"

def test_search_creators():
    """Test searching creators by name."""
    search_terms = ["Tech", "Gaming", "Fitness"]  # Example search terms matching our test data
    
    for term in search_terms:
        print(f"\nTesting search with term: {term}")
        result = search_creators(term)
        check_response(result, f"search_creators with term '{term}'")
        print_response(f"search_creators ({term})", result)
        
        assert isinstance(result, dict), "Expected dictionary response"
        assert "creators" in result, "Expected 'creators' field in response"
        assert isinstance(result["creators"], list), "Expected creators to be a list"

def test_creator_analytics():
    """Test getting creator analytics with different time ranges."""
    creator_id = EXAMPLE_CREATOR_IDS[0]  # Use first creator for analytics tests
    
    # Test without time range (should use default values from API)
    print("\nTesting analytics without time range")
    result = get_creator_analytics(creator_id)
    check_response(result, "get_creator_analytics without time range")
    print_response("get_creator_analytics (no time range)", result)
    
    # Test with last 24 hours
    end_time = int(datetime.now().timestamp() * 1000)
    start_time = int((datetime.now() - timedelta(days=1)).timestamp() * 1000)
    
    print("\nTesting analytics for last 24 hours")
    result = get_creator_analytics(
        creator_id,
        start_time=start_time,
        end_time=end_time
    )
    check_response(result, "get_creator_analytics for last 24 hours")
    print_response("get_creator_analytics (last 24 hours)", result)
    
    # Test with last 30 days
    start_time = int((datetime.now() - timedelta(days=30)).timestamp() * 1000)
    
    print("\nTesting analytics for last 30 days")
    result = get_creator_analytics(
        creator_id,
        start_time=start_time,
        end_time=end_time
    )
    check_response(result, "get_creator_analytics for last 30 days")
    print_response("get_creator_analytics (last 30 days)", result)
    
    # Verify analytics structure
    assert "analytics" in result, "Analytics data missing in response"
    assert isinstance(result["analytics"], dict), "Analytics should be a dictionary"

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
    
    failed_tests = []
    for test_func in test_functions:
        print(f"\n--- Running {test_func.__name__} ---")
        try:
            test_func()
            print(f"\n✅ {test_func.__name__} passed")
        except Exception as e:
            print(f"\n❌ {test_func.__name__} failed: {str(e)}")
            failed_tests.append((test_func.__name__, str(e)))
        print("\n" + "="*50)
    
    if failed_tests:
        print("\n❌ Some tests failed:")
        for test_name, error in failed_tests:
            print(f"  - {test_name}: {error}")
        raise APITestError("Test suite failed")
    else:
        print("\n✅ All tests passed!")

if __name__ == "__main__":
    run_all_tests()