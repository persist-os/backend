#!/usr/bin/env python3
"""
Example: Using the Enhanced Core Response Handler

This demonstrates how the enhanced core.py now handles inconsistent
response formats automatically, both for agents and applications.
"""

import asyncio
import sys
import os
from datetime import datetime

# Add the app directory to the path
sys.path.append(os.path.join(os.path.dirname(__file__), 'app'))

# Import the enhanced core functions
from app.convex_toolkit.core import normalize_convex_response, ConvexToolkit
from app.convex_toolkit.api.users import get_user_by_id, list_users
from app.convex_toolkit.api.formation_convex import get_formation_status


async def demonstrate_application_usage():
    """Demonstrate how application code can use the normalized response handler."""
    
    print("🔧 APPLICATION USAGE DEMONSTRATION")
    print("=" * 60)
    
    try:
        # Example 1: User API (returns raw response)
        print("\n1. USER API CALL")
        print("-" * 30)
        
        raw_user_response = await get_user_by_id("test_user_id")
        print(f"Raw response type: {type(raw_user_response)}")
        print(f"Raw response keys: {list(raw_user_response.keys()) if isinstance(raw_user_response, dict) else 'Not a dict'}")
        
        # Normalize the response
        normalized_user_response = normalize_convex_response(raw_user_response)
        print(f"Normalized response: {normalized_user_response}")
        
        # Now you can always use the same pattern
        if normalized_user_response["success"]:
            print(f"✅ User data: {normalized_user_response['data']}")
        else:
            print(f"❌ Error: {normalized_user_response['error']}")
        
        # Example 2: Formation API (already returns ConvexResponse)
        print("\n2. FORMATION API CALL")
        print("-" * 30)
        
        raw_formation_response = await get_formation_status("test_user_id")
        print(f"Raw response type: {type(raw_formation_response)}")
        
        # Normalize the response (safe to call on already-normalized responses)
        normalized_formation_response = normalize_convex_response(raw_formation_response)
        print(f"Normalized response: {normalized_formation_response}")
        
        # Same consistent pattern
        if normalized_formation_response["success"]:
            print(f"✅ Formation data: {normalized_formation_response['data']}")
        else:
            print(f"❌ Error: {normalized_formation_response['error']}")
        
        print("\n✅ All responses now have consistent format!")
        
    except Exception as e:
        print(f"❌ Error in application demonstration: {str(e)}")


async def demonstrate_agent_usage():
    """Demonstrate how agents can use the enhanced toolkit."""
    
    print("\n🤖 AGENT USAGE DEMONSTRATION")
    print("=" * 60)
    
    try:
        # Create toolkit instance
        toolkit = ConvexToolkit()
        
        # Agent gets formatted strings (with sensitive data masking)
        print("\n1. AGENT GETS FORMATTED STRINGS")
        print("-" * 30)
        
        # Agent method returns formatted string
        user_info = await toolkit.get_user_by_id("test_user_id")
        print("User info (formatted for agent):")
        print(user_info)
        
        print("\n2. AUTOMATIC RESPONSE HANDLING")
        print("-" * 30)
        
        # The toolkit automatically handles inconsistent responses
        users_list = await toolkit.list_users()
        print("Users list (formatted for agent):")
        print(users_list)
        
        print("\n✅ Agent toolkit handles all response formats automatically!")
        
    except Exception as e:
        print(f"❌ Error in agent demonstration: {str(e)}")


async def main():
    """Main function to run the demonstrations."""
    
    print("🎯 ENHANCED CORE RESPONSE HANDLER DEMONSTRATION")
    print("=" * 60)
    print("This shows how the enhanced core.py handles inconsistent")
    print("response formats automatically for both agents and applications.")
    
    # Application usage
    await demonstrate_application_usage()
    
    # Agent usage
    await demonstrate_agent_usage()
    
    print("\n" + "=" * 60)
    print("🎉 SUMMARY:")
    print("✅ Agents get formatted strings with sensitive data masking")
    print("✅ Applications get consistent dict responses")
    print("✅ All API functions work regardless of their response format")
    print("✅ No changes needed to existing API files")
    print("✅ Minimal code changes - just enhanced core.py")


if __name__ == "__main__":
    asyncio.run(main())
