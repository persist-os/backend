import requests
from config import CONVEX_HTTP_URL

def get_user_data(user_id: str):
    """Fetch user data from Convex."""
    url = f"{CONVEX_HTTP_URL}/getCreatorById"
    response = requests.post(url, json={"creatorId": user_id})
    
    if response.status_code == 200:
        return response.json()
    else:
        return {"error": f"Failed to fetch user data: {response.text}"}
