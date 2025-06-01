from typing import List, Dict, Any
from .base import call_convex_api

async def get_youtube_analyses_by_user(user_id: str, limit: int = 5) -> List[Dict[str, Any]]:
    """
    Fetch the last N YouTube video analyses for a user from Convex.
    """
    args = {"userId": user_id, "limit": limit}
    response = await call_convex_api("youtubeVideos:getByUser", method="GET", args=args)
    if not response.get("success"):
        return []
    videos = response.get("data", [])
    # Extract the 'analysis' field from each video
    return [video.get("analysis") for video in videos if video.get("analysis")] 