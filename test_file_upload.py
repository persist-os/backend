#!/usr/bin/env python3
"""
Simple test script for file upload functionality.
"""

import requests
import os
import tempfile
from pathlib import Path

def test_file_upload():
    """Test the file upload endpoint."""
    
    # Create a test file
    test_content = "This is a test file for upload functionality."
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        f.write(test_content)
        test_file_path = f.name
    
    try:
        # Test file upload
        url = "http://localhost:8000/api/v1/files/upload"
        
        # You'll need to replace this with a valid API key
        api_key = "your-api-key-here"
        
        with open(test_file_path, 'rb') as f:
            files = {'file': f}
            data = {
                'user_id': 'test-user-123',
                'conversation_id': 'test-conversation-456'
            }
            headers = {
                'Authorization': f'Bearer {api_key}'
            }
            
            response = requests.post(url, files=files, data=data, headers=headers)
            
            print(f"Status Code: {response.status_code}")
            print(f"Response: {response.json()}")
            
            if response.status_code == 200:
                print("✅ File upload test passed!")
            else:
                print("❌ File upload test failed!")
                
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
    finally:
        # Clean up test file
        os.unlink(test_file_path)

if __name__ == "__main__":
    print("Testing file upload functionality...")
    test_file_upload()
