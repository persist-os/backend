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

# Use the new unified implementation
from app.instagram_toolkit.unified_fetch import unified_instagram_fetch
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.convex_toolkit.api.insta_convex import (
    update_instagram_token,
    store_instagram_profile_data,
    store_unified_instagram_posts
)
# from app.utility.collision_detection import check_instagram_collision, CollisionDetectionError

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Get credentials from environment variables
TEST_USER_ID = os.getenv('TEST_USER_ID')
TEST_ACCESS_TOKEN = os.getenv('TEST_ACCESS_TOKEN')

if not TEST_USER_ID or not TEST_ACCESS_TOKEN:
    raise ValueError("Missing required environment variables: TEST_USER_ID and/or TEST_ACCESS_TOKEN")

async def test_unified_instagram_implementation():
    """
    Test script to verify the new unified Instagram implementation.
    This tests:
    - Unified data fetching (posts, insights, comments in one call)
    - Unified data storage (single instagramPosts table)
    - Profile data storage (instagramAccounts table)
    - Token management (instagramTokens table)
    """
    try:
        logger.info("Starting unified Instagram implementation tests...")

        # 1. First, fetch basic profile data to get Instagram ID
        logger.info("Fetching Instagram profile data...")
        profile_data = await fetch_user_data(TEST_ACCESS_TOKEN)
        
        if profile_data.get("error"):
            raise Exception(f"Failed to fetch profile data: {profile_data.get('error')}")

        instagram_id = profile_data.get("id")
        username = profile_data.get("username", "unknown")
        
        if not instagram_id:
            raise Exception("Failed to get Instagram ID from profile data")

        logger.info(f"Retrieved Instagram ID: {instagram_id}, Username: {username}")

        # # 2. COLLISION DETECTION: Check if this Instagram account is already connected
        # logger.info("=== TESTING COLLISION DETECTION ===")
        # try:
        #     logger.info(f"Checking for collision with Instagram account ID: {instagram_id}")
        #     collision_result = await check_instagram_collision(instagram_id)
        #     logger.info(f"✅ No collision detected. Result: {collision_result}")
        # except CollisionDetectionError as e:
        #     logger.error(f"❌ COLLISION DETECTED: {str(e)}")
        #     logger.error("This Instagram account is already connected to another Content account!")
        #     logger.error("Stopping execution to prevent duplicate account creation.")
        #     return
        # except Exception as e:
        #     logger.error(f"⚠️ Error during collision detection: {str(e)}")
        #     logger.error("Proceeding with caution - collision detection failed")
        
        # logger.info("=== COLLISION DETECTION COMPLETE ===\n")

        # 3. Store profile data first
        logger.info("Storing Instagram profile data...")
        profile_result = await store_instagram_profile_data(
            user_id=TEST_USER_ID,
            instagram_id=instagram_id,
            profile_data=profile_data,
            username=username
        )
        
        logger.info(f"Profile storage result: {profile_result}")
        
        if not profile_result.get("success"):
            raise Exception(f"Failed to store profile data: {profile_result.get('error', 'Unknown error')}")
        
        logger.info(f"✅ Successfully stored profile data")

        # 4. Store Instagram tokens
        logger.info("Storing Instagram tokens...")
        token_result = await update_instagram_token(
            user_id=TEST_USER_ID,
            instagram_account_id=instagram_id,
            access_token=TEST_ACCESS_TOKEN,
            refresh_token="test_refresh_token",
            expires_at=0,  # Set to 0 for testing
            scope=["basic", "instagram_basic", "instagram_content_publish"]
        )
        logger.info(f"Token storage result: {token_result}")

        # 5. **NEW UNIFIED APPROACH**: Fetch and store all Instagram data in one call
        logger.info("=== TESTING UNIFIED INSTAGRAM FETCH ===")
        logger.info("Fetching and storing all Instagram data (posts + insights + comments) in one unified call...")
        
        unified_result = await unified_instagram_fetch(
            user_id=TEST_USER_ID,
            access_token=TEST_ACCESS_TOKEN,
            instagram_account_id=instagram_id,
            username=username,
            limit=None  # Fetch all posts (no limit)
        )
        
        logger.info(f"Unified fetch result: {unified_result}")
        
        if unified_result.get("success"):
            logger.info("✅ UNIFIED IMPLEMENTATION SUCCESS!")
            logger.info(f"📊 Posts processed: {unified_result.get('processed', 0)}")
            logger.info(f"📈 Total fetched: {unified_result.get('total_fetched', 0)}")
            logger.info(f"❌ Errors: {unified_result.get('errors', 0)}")
            logger.info(f"👤 Profile stored: {unified_result.get('profile_stored', False)}")
            
            # Log the benefits of the unified approach
            logger.info("\n🎉 UNIFIED APPROACH BENEFITS:")
            logger.info("   • Single API call instead of multiple separate calls")
            logger.info("   • All data (posts, insights, comments) stored together")
            logger.info("   • Improved performance and reduced complexity")
            logger.info("   • Better error handling and transaction consistency")
            
        else:
            logger.error(f"❌ UNIFIED IMPLEMENTATION FAILED: {unified_result.get('error', 'Unknown error')}")
            raise Exception(f"Unified fetch failed: {unified_result.get('error')}")

        logger.info("\n=== ALL TESTS COMPLETED SUCCESSFULLY! ===")
        logger.info("The new unified Instagram implementation is working correctly! 🚀")

    except Exception as e:
        logger.exception(f"Error during unified Instagram tests: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(test_unified_instagram_implementation())
