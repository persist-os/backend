import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import requests
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '..', '..', 'content', '.env'))

CONVEX_URL = os.getenv("EXPO_PUBLIC_CONVEX_URL")

def test_get_token():
    user_id = "test_user_id"

    url = f"{CONVEX_URL}/api/getInstagramToken"
    params = {
        "creatorId": user_id,
    }

    response = requests.get(url, params=params)
    
    if response.status_code == 200:
        print("Token fetched successfully:", response.json())
    else:
        print("Failed to fetch token:", response.status_code, response.text)

if __name__ == "__main__":
    test_get_token()