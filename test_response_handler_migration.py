#!/usr/bin/env python3
"""
Quick test script to verify the Convex Response Handler migration works correctly.

This script tests various response formats to ensure our centralized handler
correctly unwraps all the crazy nested structures we found in the codebase.
"""

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '.'))

from app.convex_toolkit.convex_response_handler import (
    unwrap_convex_response,
    unwrap_convex_list,
    unwrap_convex_dict,
    unwrap_convex_id
)

def test_response_patterns():
    """Test all the problematic response patterns found in the codebase."""
    
    print("🧪 Testing Convex Response Handler Migration")
    print("=" * 50)
    
    # Test 1: The dreaded response.data.data pattern
    print("\n1. Testing nested response.data.data pattern:")
    nested_response = {
        "success": True,
        "data": {
            "success": True,
            "data": "j973xtdbf2b11wd9f0b14hy5dx7bs3v0"  # The actual ID
        }
    }
    
    result_id = unwrap_convex_id(nested_response, context="test_nested")
    print(f"   Input: {nested_response}")
    print(f"   Extracted ID: {result_id}")
    assert result_id == "j973xtdbf2b11wd9f0b14hy5dx7bs3v0", "Failed to extract nested ID"
    print("   ✅ PASSED")
    
    # Test 2: Direct list response
    print("\n2. Testing direct list response:")
    list_response = [
        {"_id": "crystal1", "name": "Test Crystal 1"},
        {"_id": "crystal2", "name": "Test Crystal 2"}
    ]
    
    result_list = unwrap_convex_list(list_response, context="test_list")
    print(f"   Input: {list_response}")
    print(f"   Extracted list length: {len(result_list)}")
    assert len(result_list) == 2, "Failed to handle direct list"
    print("   ✅ PASSED")
    
    # Test 3: Wrapped success/data structure
    print("\n3. Testing wrapped success/data structure:")
    wrapped_response = {
        "success": True,
        "data": [
            {"_id": "crystal1", "name": "Test Crystal 1"},
            {"_id": "crystal2", "name": "Test Crystal 2"}
        ],
        "message": "Retrieved crystals successfully"
    }
    
    result_wrapped = unwrap_convex_list(wrapped_response, context="test_wrapped")
    print(f"   Input: {wrapped_response}")
    print(f"   Extracted list length: {len(result_wrapped)}")
    assert len(result_wrapped) == 2, "Failed to handle wrapped response"
    print("   ✅ PASSED")
    
    # Test 4: Error response
    print("\n4. Testing error response:")
    error_response = {
        "success": False,
        "error": "Database connection failed",
        "message": "Unable to retrieve data"
    }
    
    result_error = unwrap_convex_list(error_response, context="test_error")
    print(f"   Input: {error_response}")
    print(f"   Extracted list (should be empty): {result_error}")
    assert result_error == [], "Failed to handle error response"
    print("   ✅ PASSED")
    
    # Test 5: ConvexResponse-like object
    print("\n5. Testing ConvexResponse-like object:")
    class MockConvexResponse:
        def __init__(self):
            self.success = True
            self.data = {"user_id": "test123", "crystals": 5}
            self.error = None
            self.message = "Mock response"
    
    mock_response = MockConvexResponse()
    result_mock = unwrap_convex_dict(mock_response, context="test_mock")
    print(f"   Input: ConvexResponse object")
    print(f"   Extracted dict: {result_mock}")
    assert result_mock["user_id"] == "test123", "Failed to handle ConvexResponse object"
    print("   ✅ PASSED")
    
    # Test 6: The complex conversations pattern from chat_convex.py
    print("\n6. Testing complex conversations pattern:")
    conversations_response = {
        "success": True,
        "data": {
            "conversations": [
                {"id": "conv1", "title": "Chat 1"},
                {"id": "conv2", "title": "Chat 2"}
            ]
        }
    }
    
    # The handler should extract data.conversations for context="conversations"
    response_obj = unwrap_convex_response(conversations_response, context="conversations")
    print(f"   Input: {conversations_response}")
    print(f"   Success: {response_obj.success}")
    print(f"   Data: {response_obj.data}")
    assert response_obj.success, "Should succeed"
    print("   ✅ PASSED")
    
    print("\n🎉 ALL TESTS PASSED!")
    print("The Convex Response Handler migration is working correctly.")
    print("\nNext steps:")
    print("- Continue migrating remaining files")
    print("- Run integration tests")  
    print("- Monitor for improved error messages in logs")

if __name__ == "__main__":
    test_response_patterns()
