import pytest
import sys
import os
import json

# Add the parent directory to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from main import app, convex_toolkit
from unittest.mock import patch, Mock

client = TestClient(app)

# Sample creator data for testing
SAMPLE_CREATOR_DATA = {
    "_creationTime": 1741560092387.1235,
    "_id": "test_user_id",
    "apiKey": "test_key",
    "apiKeys": [],
    "createdAt": 1741560092387,
    "email": "test@example.com",
    "isActive": True,
    "name": "Test User",
    "socialAccounts": [],
    "updatedAt": 1741560092387
}

@pytest.fixture
def mock_convex():
    with patch.object(convex_toolkit, 'get_creator_by_id') as mock:
        mock.return_value = json.dumps(SAMPLE_CREATOR_DATA)
        yield mock

# Test root endpoint
def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Backend is running"}

# Test /chat endpoint with valid user ID
def test_chat_valid_user(mock_convex):
    response = client.post("/chat", json={"user_id": "test_user_id", "query": "How do I grow my audience?"})
    assert response.status_code == 200
    assert "response" in response.json()
    assert "status" in response.json()
    assert response.json()["status"] == "success"

# Test /chat endpoint with invalid user ID
def test_chat_invalid_user(mock_convex):
    mock_convex.return_value = None
    response = client.post("/chat", json={"user_id": "invalid_user", "query": "Give me some tips!"})
    assert "error" in response.json()
    assert response.json()["error"] == "User not found"

def interactive_chat(user_id: str = "j973xtdbf2b11wd9f0b14hy5dx7bs3v0"):
    """
    Interactive chat function for testing continuous conversation.
    Press Ctrl+C to exit.
    """
    print("\nStarting interactive chat session...")
    print("Type your messages (Ctrl+C to exit)\n")
    
    is_first_message = True  # Track if this is the first message
    
    try:
        while True:
            message = input("\nYou: ")
            response = client.post(
                "/chat", 
                json={
                    "user_id": user_id, 
                    "query": message,
                    "is_first_message": is_first_message
                }
            )
            response_data = response.json()
            
            if "error" in response_data:
                print("\nError:", response_data["error"])
            print("\nAI:", response_data["response"])
            
            is_first_message = False  # Set to False after first message
            
    except KeyboardInterrupt:
        print("\nEnding chat session...")
    except Exception as e:
        print(f"\nAn error occurred: {str(e)}")
        print("Ending chat session...")

if __name__ == "__main__":
    interactive_chat()
