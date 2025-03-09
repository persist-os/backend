import pytest
import sys
import os

# Add the parent directory to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from main import app 
from unittest.mock import patch

client = TestClient(app)

# Mock function for get_user_data
def mock_get_user_data(user_id):
    if user_id == "valid_user":
        return {"name": "Test User", "follower_count": 5000}
    return {"error": "User not found"}

@pytest.fixture
def mock_user_data():
    with patch("main.get_user_data", side_effect=mock_get_user_data):
        yield

# Test root endpoint
def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Backend is running"}

# Test /chat endpoint with valid user ID
def test_chat_valid_user():
    response = client.post("/chat", json={"user_id": "j57dakbnnxb0znmjnzfxrpg73s7bssfg", "query": "How do I grow my audience?"})
    assert response.status_code == 200
    assert "response" in response.json()

# Test /chat endpoint with invalid user ID
def test_chat_invalid_user(mock_user_data):
    response = client.post("/chat", json={"user_id": "invalid_user", "query": "Give me some tips!"})
    assert response.status_code == 400
    assert response.json()["detail"] == "User not found"

def interactive_chat(user_id: str = "j57dakbnnxb0znmjnzfxrpg73s7bssfg"):
    """
    Interactive chat function for testing continuous conversation.
    Press Ctrl+C to exit.
    """
    print("\nStarting interactive chat session...")
    print("Type your messages (Ctrl+C to exit)\n")
    
    try:
        while True:
            message = input("\nYou: ")
            response = client.post("/chat", json={"user_id": user_id, "query": message})
            print("\nAI:", response.json()["response"])
            
    except KeyboardInterrupt:
        print("\nEnding chat session...")

if __name__ == "__main__":
    interactive_chat()
