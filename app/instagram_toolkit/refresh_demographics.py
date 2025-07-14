from typing import Dict, Any, Optional
from app.instagram_toolkit.unified_profile_fetch import unified_profile_fetch_and_store

async def refresh_instagram_demographics(
    user_id: str,
    access_token: str,
    expires_at: int = 0,
    scope: Optional[list] = None
) -> Dict[str, Any]:
    """
    Refresh only Instagram profile data and profile insights for a user.
    Calls unified_profile_fetch_and_store to fetch and update Convex.
    Args:
        user_id: Convex user ID
        access_token: Instagram access token
        expires_at: Token expiration timestamp (optional)
        scope: List of permission scopes (optional)
    Returns:
        Result dict from unified_profile_fetch_and_store
    """
    return await unified_profile_fetch_and_store(
        user_id=user_id,
        access_token=access_token,
        expires_at=expires_at,
        scope=scope if scope is not None else []
    ) 