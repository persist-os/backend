import asyncio
import logging
import sys
import os
from typing import Dict, Any
from dotenv import load_dotenv

# Add the backend directory to the Python path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(backend_dir)

# Load environment variables
load_dotenv(os.path.join(backend_dir, '.env'))

from app.instagram_toolkit.fetch_media_data import fetch_media_data
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_profile_insights import fetch_profile_insights
from app.instagram_toolkit.fetch_stories import fetch_stories
from app.instagram_toolkit.fetch_post_insights import fetch_post_insights
from app.instagram_toolkit.fetch_post_comments import fetch_post_comments
from app.convex_toolkit.api.insta_convex import (
    update_instagram_token,
    store_instagram_profile_data,
    store_instagram_posts_bulk,
    store_instagram_profile_insights,
    store_instagram_stories,
    store_instagram_post_insights,
    store_instagram_post_comments
)
from app.utility.collision_detection import check_instagram_collision, CollisionDetectionError

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Get credentials from environment variables
TEST_USER_ID = os.getenv('TEST_USER_ID')
TEST_ACCESS_TOKEN = os.getenv('TEST_ACCESS_TOKEN')

if not TEST_USER_ID or not TEST_ACCESS_TOKEN:
    raise ValueError("Missing required environment variables: TEST_USER_ID and/or TEST_ACCESS_TOKEN")

async def test_instagram_tables():
    """
    Test script to verify all Instagram table operations using hardcoded credentials.
    Tests the following tables:
    - instagramTokens
    - instagramAccounts
    - instagramPosts
    - instagramProfileInsights
    - instagramStories
    - instagramPostInsights
    - instagramPostComments
    """
    try:
        logger.info("Starting Instagram table tests...")

        # 1. First, fetch and store the Instagram profile data
        logger.info("Fetching and storing Instagram profile data...")
        profile_data = await fetch_user_data(TEST_ACCESS_TOKEN)
        if not profile_data or "error" in profile_data:
            raise Exception(f"Failed to fetch profile data: {profile_data.get('error', 'Unknown error')}")

        # Get the Instagram ID from the profile data
        instagram_id = profile_data.get("id")
        if not instagram_id:
            raise Exception("Failed to get Instagram ID from profile data")

        logger.info(f"Retrieved Instagram ID: {instagram_id}")

        # COLLISION DETECTION: Check if this Instagram account is already connected
        logger.info("=== TESTING COLLISION DETECTION ===")
        try:
            logger.info(f"Checking for collision with Instagram account ID: {instagram_id}")
            collision_result = await check_instagram_collision(instagram_id)
            logger.info(f"✅ No collision detected. Result: {collision_result}")
        except CollisionDetectionError as e:
            logger.error(f"❌ COLLISION DETECTED: {str(e)}")
            logger.error("This Instagram account is already connected to another Content account!")
            logger.error("Stopping execution to prevent duplicate account creation.")
            return
        except Exception as e:
            logger.error(f"⚠️ Error during collision detection: {str(e)}")
            logger.error("Proceeding with caution - collision detection failed")
        
        logger.info("=== COLLISION DETECTION COMPLETE ===\n")

        # Store the profile data first to get the Convex ID
        profile_result = await store_instagram_profile_data(
            user_id=TEST_USER_ID,
            instagram_id=instagram_id,  # Use the Instagram ID as instagram_id
            profile_data=profile_data,
            username=profile_data.get("username")
        )
        
        # Add debug logging for profile result
        logger.info(f"Profile storage result: {profile_result}")
        
        if not profile_result.get("success"):
            raise Exception(f"Failed to store profile data: {profile_result.get('error', 'Unknown error')}")
        
        # Get the Convex ID from the stored profile
        # The response structure should be: { success: true, status: "created/updated", instagramAccountId: "..." }
        convex_id = profile_result.get("instagramAccountId")
        if not convex_id:
            logger.error(f"Profile result missing instagramAccountId: {profile_result}")
            raise Exception("Failed to get instagramAccountId from stored profile")
        
        logger.info(f"Successfully stored profile data with instagramAccountId: {convex_id}")

        # 2. Test instagramTokens table
        # Stores the Instagram access token and related credentials
        logger.info("Testing instagramTokens table...")
        token_result = await update_instagram_token(
            user_id=TEST_USER_ID,
            instagram_account_id=convex_id,
            access_token=TEST_ACCESS_TOKEN,
            refresh_token="test_refresh_token",
            expires_at=0,  # Set to 0 for testing
            scope=["basic", "instagram_basic", "instagram_content_publish"]
        )
        logger.info(f"Token storage result: {token_result}")

        # 3. Test instagramPosts table
        # Stores Instagram posts in bulk
        logger.info("Testing instagramPosts table...")
        media_data = await fetch_media_data(TEST_ACCESS_TOKEN)
        posts = media_data if isinstance(media_data, list) else media_data.get("data", [])
        posts_result = await store_instagram_posts_bulk(
            user_id=TEST_USER_ID,
            instagram_account_id=convex_id,
            posts=posts
        )
        logger.info(f"Posts storage result: {posts_result}")

        # 4. Test instagramProfileInsights table
        # Stores profile-level insights
        logger.info("Testing instagramProfileInsights table...")
        profile_insights = await fetch_profile_insights(TEST_ACCESS_TOKEN)
        insights_result = await store_instagram_profile_insights(
            user_id=TEST_USER_ID,
            instagram_id=convex_id,
            insights_data=profile_insights
        )
        logger.info(f"Profile insights storage result: {insights_result}")

        # 5. Test instagramStories table
        # Stores Instagram stories
        logger.info("Testing instagramStories table...")
        stories = await fetch_stories(TEST_ACCESS_TOKEN)
        if "error" not in stories and stories.get("data"):
            stories_result = await store_instagram_stories(
                user_id=TEST_USER_ID,
                instagram_id=convex_id,
                stories_data=stories.get("data", [])
            )
            logger.info(f"Stories storage result: {stories_result}")

        # 6. Test instagramPostInsights and instagramPostComments tables
        # Stores insights and comments for each post
        logger.info("Testing instagramPostInsights and instagramPostComments tables...")
        for post in posts[:5]:  # Test with first 5 posts to avoid rate limits
            post_id = post.get("id")
            if post_id:
                # Test instagramPostInsights table
                post_insights = await fetch_post_insights(post_id, TEST_ACCESS_TOKEN)
                if "error" not in post_insights:
                    insights_result = await store_instagram_post_insights(
                        user_id=TEST_USER_ID,
                        post_id=post_id,
                        insights_data=post_insights
                    )
                    logger.info(f"Post insights storage result for post {post_id}: {insights_result}")

                # Test instagramPostComments table
                post_comments = await fetch_post_comments(post_id, TEST_ACCESS_TOKEN)
                if "error" not in post_comments and post_comments.get("data"):
                    comments_result = await store_instagram_post_comments(
                        user_id=TEST_USER_ID,
                        post_id=post_id,
                        comments_data=post_comments.get("data", [])
                    )
                    logger.info(f"Post comments storage result for post {post_id}: {comments_result}")

        logger.info("All Instagram table tests completed successfully!")

    except Exception as e:
        logger.exception(f"Error during Instagram table tests: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(test_instagram_tables())
