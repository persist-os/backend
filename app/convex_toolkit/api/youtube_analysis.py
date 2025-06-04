from typing import List, Dict, Any
from .base import call_convex_api
from urllib.parse import urlencode

async def get_youtube_analyses_by_user(user_id: str, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Fetch the last N YouTube video analyses for a user from Convex.
    """
    path = "/getAnalysesByUserPlatform?" + urlencode({"userId": user_id, "platform": "youtube", "limit": limit})
    response = await call_convex_api(path, method="GET", args=None)
    if not response.get("success"):
        return []
    analyses = response.get("data", [])
    return [a for a in analyses if a.get("output")] 