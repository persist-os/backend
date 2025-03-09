import pytest
from fastapi.testclient import TestClient
from main import app  # Import the FastAPI app from main.py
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
def test_chat_valid_user(mock_user_data):
    response = client.post("/chat", json={"user_id": "valid_user", "query": "How do I grow my audience?"})
    assert response.status_code == 200
    assert "response" in response.json()

# Test /chat endpoint with invalid user ID
def test_chat_invalid_user(mock_user_data):
    response = client.post("/chat", json={"user_id": "invalid_user", "query": "Give me some tips!"})
    assert response.status_code == 400
    assert response.json()["detail"] == "User not found"

# Test /report endpoint
def test_report():
    response = client.post("/report", json={"input_text": "Analyze this content performance."})
    assert response.status_code == 200
    assert isinstance(response.text, str)