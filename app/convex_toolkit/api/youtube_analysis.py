from typing import List, Dict, Any
from .base import call_convex_api

async def get_youtube_analyses_by_user(user_id: str, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Fetch the last N YouTube video analyses for a user from Convex.
    """
    params = f"?userId={user_id}&platform=youtube&limit={limit}"
    path = f"/getAnalysesByUserPlatform{params}"
    response = await call_convex_api(path, method="GET")
    if not response.get("success"):
        return []
    analyses = response.get("data", [])
    return [a for a in analyses if a.get("output")] 