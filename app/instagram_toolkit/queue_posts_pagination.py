import logging
from typing import Optional

logger = logging.getLogger(__name__)

async def fetch_and_update_pagination(
    user_id: str,
    instagram_account_id: str,
    access_token: str,
    next_url: str
) -> dict:
    """
    Fetch the next page of Instagram posts using next_url, return the posts (as unified post structures without insights/comments), and update pagination info in Convex.
    Args:
        user_id: Convex user ID
        instagram_account_id: Instagram account ID
        access_token: Instagram access token
        next_url: The next URL for pagination
    Returns:
        dict: {'success': True, 'posts': [...], 'next_url': ..., 'has_more': ...}
    """
    from app.instagram_toolkit.fetch_media_data import fetch_instagram_posts_with_next_url
    from app.instagram_toolkit.unified_media_fetch import create_unified_post_structure
    from app.convex_toolkit.api.insta_convex import update_instagram_account_pagination

    try:
        next_response = await fetch_instagram_posts_with_next_url(next_url)
        next_posts_data = next_response.get("data", [])
        next_paging_info = next_response.get("paging", {})

        # Create unified post structures (without insights/comments)
        unified_posts = []
        for post in next_posts_data:
            unified_post = create_unified_post_structure(post)
            unified_post.pop("insights", None)
            unified_post.pop("comments", None)
            unified_posts.append(unified_post)

        # Update pagination with next batch info
        has_more = "next" in next_paging_info
        next_next_url = next_paging_info.get("next")
        pagination_result = await update_instagram_account_pagination(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            next_url=next_next_url,
            has_more_posts=has_more,
            total_posts_fetched=len(unified_posts)
        )
        if pagination_result.get("success"):
            logger.info(f"[fetch_and_update_pagination] Pagination updated: hasMore={has_more}, next_url={next_next_url}")
        else:
            logger.warning(f"[fetch_and_update_pagination] Failed to update pagination: {pagination_result.get('error')}")

        return {
            "success": True,
            "posts": unified_posts,
            "next_url": next_next_url,
            "has_more": has_more
        }
    except Exception as e:
        logger.warning(f"[fetch_and_update_pagination] Failed to fetch posts for queue: {e}")
        return {
            "success": False,
            "error": str(e),
            "posts": [],
            "next_url": None,
            "has_more": False
        }

