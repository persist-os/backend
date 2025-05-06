import sys
import os
import pytest
import json

# Add parent directory to path before imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app
from unittest.mock import patch

client = TestClient(app)

def test_youtube_oauth_callback():
    """Test the youtube oauth callback."""

    response = client.post(
            "/youtube/oauth/callback", 
            json={
               "code": "4/0Ab_5qlnEmCtvCG2Rh3ArHdt44wbhxSmzkMV0JwUNc2ncmzfFcKOYMjYVeBRGS73bDCAg1g",
               "userId": "jK1kZhEM1ATjSiF9HPRPoM2Zhdu1"
            }
        )
        
    try:
        response_data = response.json()
    except json.JSONDecodeError:
        print("\nError: Invalid JSON response")
        print("Response text:", response.text)
        

    print(response_data)