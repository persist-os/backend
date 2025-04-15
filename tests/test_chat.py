import sys
import os
import json

# Add parent directory to path before imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app
from unittest.mock import patch

# Only import pytest if we're running tests
try:
    import pytest
    TESTING = True
except ImportError:
    TESTING = False

client = TestClient(app)

# Test root endpoint
if TESTING:
    def test_root():
        response = client.get("/")
        assert response.status_code == 200
        assert response.json() == {
            "message": "Content Backend API",
            "version": "1.0.0",
            "status": "running"
        }


def interactive_chat(user_id: str = "j973xtdbf2b11wd9f0b14hy5dx7bs3v0"):
    """
    Interactive chat function for testing continuous conversation.
    Press Ctrl+C to exit.
    """
    print("\nStarting interactive chat session...")
    print("Type your messages (Ctrl+C to exit)\n")
    
    is_first_message = True  # Track if this is the first message
    
    while True:
        try:
            message = input("\nYou: ")
            response = client.post(
                "/api/v1/chat",  # Updated to use the correct API prefix
                json={
                    "user_id": user_id, 
                    "query": message,
                    "is_first_message": is_first_message
                }
            )
            
            try:
                response_data = response.json()
            except json.JSONDecodeError:
                print("\nError: Invalid JSON response")
                print("Response text:", response.text)
                continue
            
            # Check if the response was successful
            if response.status_code != 200:
                print("\nError: Request failed with status code", response.status_code)
                if "detail" in response_data:
                    print("Details:", response_data["detail"])
                else:
                    print("Response data:", response_data)
                continue
                
            # Handle different response formats
            if "error" in response_data:
                print("\nError:", response_data["error"])
            elif "response" in response_data:
                print("\nAI:", response_data["response"])
            else:
                print("\nError: Unexpected response format")
                print("Response data:", response_data)
            
            is_first_message = False  # Set to False after first message
            
        except KeyboardInterrupt:
            print("\nEnding chat session...")
            break
        except Exception as e:
            print(f"\nAn error occurred: {str(e)}")
            print("Continuing chat session...")

if __name__ == "__main__":
    interactive_chat()
