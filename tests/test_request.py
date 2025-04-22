from app.convex_toolkit.api.users import (
    get_user_by_id,
    list_users,
    get_user_by_email,
    create_user,
    update_user
)
import json
from typing import Any, Dict
from datetime import datetime, timedelta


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

# Test user ID for testing
TEST_USER_ID = "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"

def test_get_user_by_id():
    """Test getting a single user by ID."""
    print(f"\nTesting with user ID: {TEST_USER_ID}")
    result = get_user_by_id(TEST_USER_ID)
    check_response(result, f"get_user_by_id for {TEST_USER_ID}")
    print_response("get_user_by_id", result)

def test_get_user_by_email():
    """Test getting a user by email."""
    test_email = "ariaxhan@gmail.com"
    print(f"\nTesting with user email: {test_email}")
    result = get_user_by_email(test_email)
    check_response(result, f"get_user_by_email for {test_email}")
    print_response("get_user_by_email", result)

def test_list_users():
    """Test listing users."""
    print("\nTesting list_users")
    result = list_users()
    check_response(result, "list_users")
    print_response("list_users", result)


def run_all_tests():
    """Run all test functions."""
    print("\n=== Starting Convex API Tests ===\n")
    
    test_functions = [
        test_get_user_by_id,
        test_get_user_by_email,
        test_list_users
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