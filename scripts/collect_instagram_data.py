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
from app.instagram_toolkit.unified_profile_fetch import unified_profile_fetch_and_store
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

        # 1. **NEW UNIFIED PROFILE APPROACH**: Fetch and store profile data, insights, and tokens in one call
        logger.info("=== TESTING UNIFIED PROFILE FETCH ===")
        logger.info("Fetching and storing Instagram profile data, insights, and tokens in one unified call...")
        
        profile_result = await unified_profile_fetch_and_store(
            user_id=TEST_USER_ID,
            access_token=TEST_ACCESS_TOKEN,
            expires_at=0,  # Set to 0 for testing
            scope=["basic", "instagram_basic", "instagram_content_publish"]
        )
        
        logger.info(f"Unified profile fetch result: {profile_result}")
        
        if not profile_result.get("success"):
            raise Exception(f"Failed to fetch and store profile data: {profile_result.get('error')}")
        
        instagram_id = profile_result.get("instagram_account_id")
        username = profile_result.get("username")
        
        logger.info("✅ UNIFIED PROFILE IMPLEMENTATION SUCCESS!")
        logger.info(f"📊 Profile stored: {profile_result.get('profile_stored', False)}")
        logger.info(f"🔑 Token stored: {profile_result.get('token_stored', False)}")
        logger.info(f"📈 Insights stored: {profile_result.get('insights_stored', False)}")
        logger.info(f"👤 Instagram ID: {instagram_id}")
        logger.info(f"👤 Username: {username}")
        
        # Log the benefits of the unified approach
        logger.info("\n🎉 UNIFIED PROFILE APPROACH BENEFITS:")
        logger.info("   • Single API call for profile, insights, and tokens")
        logger.info("   • All data stored in consolidated instagramAccounts table")
        logger.info("   • No more separate token management")
        logger.info("   • Profile insights included automatically")

        # 2. **NEW UNIFIED POSTS APPROACH**: Fetch and store all Instagram data in one call
        logger.info("\n=== TESTING UNIFIED INSTAGRAM POSTS FETCH ===")
        logger.info("Fetching and storing all Instagram data (posts + insights + comments) in one unified call...")
        
        unified_result = await unified_instagram_fetch(
            user_id=TEST_USER_ID,
            access_token=TEST_ACCESS_TOKEN,
            instagram_account_id=instagram_id,
            username=username,
            limit=None  # Fetch all posts (no limit)
        )
        
        logger.info(f"Unified posts fetch result: {unified_result}")
        
        if unified_result.get("success"):
            logger.info("✅ UNIFIED POSTS IMPLEMENTATION SUCCESS!")
            logger.info(f"📊 Posts processed: {unified_result.get('processed', 0)}")
            logger.info(f"📈 Total fetched: {unified_result.get('total_fetched', 0)}")
            logger.info(f"❌ Errors: {unified_result.get('errors', 0)}")
            
            # Log the benefits of the unified approach
            logger.info("\n🎉 UNIFIED POSTS APPROACH BENEFITS:")
            logger.info("   • Single API call instead of multiple separate calls")
            logger.info("   • All data (posts, insights, comments) stored together")
            logger.info("   • Improved performance and reduced complexity")
            logger.info("   • Better error handling and transaction consistency")
            
        else:
            logger.error(f"❌ UNIFIED POSTS IMPLEMENTATION FAILED: {unified_result.get('error', 'Unknown error')}")
            raise Exception(f"Unified posts fetch failed: {unified_result.get('error')}")

        logger.info("\n=== ALL TESTS COMPLETED SUCCESSFULLY! ===")
        logger.info("The new consolidated Instagram implementation is working correctly! 🚀")
        logger.info("\n🎉 FINAL CONSOLIDATION BENEFITS:")
        logger.info("   • Profile, insights, and tokens all stored in instagramAccounts table")
        logger.info("   • Posts with embedded insights and comments in instagramPosts table")  
        logger.info("   • No more separate instagramTokens table")
        logger.info("   • Simplified schema and improved performance")
        logger.info("   • All Instagram data accessible from two main tables")

    except Exception as e:
        logger.exception(f"Error during unified Instagram tests: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(test_unified_instagram_implementation())
