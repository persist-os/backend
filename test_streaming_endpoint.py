#!/usr/bin/env python3
"""
Quick test for streaming chat endpoint
Tests the /api/v1/chat/stream endpoint to ensure it's working correctly
"""

import asyncio
import httpx
import json
import sys

async def test_streaming_endpoint():
    """Test the streaming chat endpoint"""
    
    # Test configuration
    BACKEND_URL = "http://localhost:8000"
    TEST_USER_ID = "test-user-123"
    TEST_QUERY = "Hello, this is a test message for streaming"
    
    print("🧪 Testing Streaming Chat Endpoint")
    print(f"Backend URL: {BACKEND_URL}")
    print(f"User ID: {TEST_USER_ID}")
    print(f"Query: {TEST_QUERY}")
    print()
    
    # Prepare request payload
    payload = {
        "user_id": TEST_USER_ID,
        "query": TEST_QUERY,
        "is_first_message": True,
        "session_id": None,
        "notepad_context": None,
        "content_context": {},
        "vector_search_metadata": {},
        "file_attachments": [],
        "project_id": None,
        "widget_id": None,
        "widget_output_id": None,
        "conversation_type": "general"
    }
    
    try:
        print("📡 Sending streaming request...")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream(
                "POST",
                f"{BACKEND_URL}/api/v1/chat/stream",
                json=payload,
                headers={"Content-Type": "application/json"}
            ) as response:
                
                print(f"📊 Response Status: {response.status_code}")
                
                if response.status_code != 200:
                    print(f"❌ Request failed with status {response.status_code}")
                    print(f"Response: {await response.aread()}")
                    return False
                
                print("📺 Streaming response:")
                print("-" * 50)
                
                chunk_count = 0
                content_chunks = []
                
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        try:
                            data = json.loads(line[6:])  # Remove "data: " prefix
                            chunk_count += 1
                            
                            if data.get("type") == "content":
                                content = data.get("data", "")
                                content_chunks.append(content)
                                print(f"📝 Content chunk {chunk_count}: {content[:50]}{'...' if len(content) > 50 else ''}")
                                
                            elif data.get("type") == "complete":
                                metadata = data.get("data", {})
                                print(f"✅ Complete: {metadata}")
                                break
                                
                            elif data.get("type") == "error":
                                error = data.get("data", "")
                                print(f"❌ Error: {error}")
                                return False
                                
                        except json.JSONDecodeError:
                            print(f"⚠️  Non-JSON chunk: {line}")
                
                print("-" * 50)
                print(f"📊 Total chunks received: {chunk_count}")
                print(f"📝 Total content length: {sum(len(chunk) for chunk in content_chunks)} characters")
                
                if chunk_count > 0:
                    print("✅ Streaming endpoint is working correctly!")
                    return True
                else:
                    print("❌ No chunks received - streaming may not be working")
                    return False
                    
    except httpx.ConnectError:
        print("❌ Could not connect to backend")
        print("   Make sure backend is running: uvicorn app.main:app --reload")
        return False
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        return False

async def main():
    """Main test function"""
    print("🚀 Starting Streaming Endpoint Test")
    print()
    
    success = await test_streaming_endpoint()
    
    print()
    if success:
        print("🎉 All tests passed! Streaming endpoint is working correctly.")
        sys.exit(0)
    else:
        print("💥 Tests failed! Check the output above for details.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
