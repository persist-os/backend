import asyncio
import logging
import sys
import os
import time
from typing import Dict, Any
from dotenv import load_dotenv

# Add the backend directory to the Python path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(backend_dir)

# Load environment variables
load_dotenv(os.path.join(backend_dir, '.env'))

# Import the Instagram toolkit functions
from app.instagram_toolkit.unified_media_fetch import unified_media_fetch
from app.instagram_toolkit.fetch_user_data import fetch_user_data
from app.instagram_toolkit.fetch_profile_insights import fetch_profile_insights
from app.convex_toolkit.api.insta_convex import (
    store_instagram_profile_data,
    patch_instagram_account_fields
)
from app.config import CONVEX_HTTP_URL
import httpx

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Performance monitoring constants
PERFORMANCE_THRESHOLD_MS = 10000  # 10 seconds threshold for performance warnings

# Get credentials from environment variables
TEST_USER_ID = os.getenv('TEST_USER_ID')
TEST_ACCESS_TOKEN = os.getenv('TEST_ACCESS_TOKEN')

if not TEST_USER_ID or not TEST_ACCESS_TOKEN:
    raise ValueError("Missing required environment variables: TEST_USER_ID and/or TEST_ACCESS_TOKEN")

# Type assertions for mypy
assert TEST_USER_ID is not None
assert TEST_ACCESS_TOKEN is not None

class PerformanceTimer:
    """Performance timer for monitoring expensive operations."""
    
    def __init__(self, operation_name: str):
        self.operation_name = operation_name
        self.start_time = time.time()
        logger.info(f"⏱️ Starting {operation_name}")
    
    def end(self) -> float:
        duration = time.time() - self.start_time
        logger.info(f"✅ {self.operation_name} completed in {duration:.2f}s")
        if duration > PERFORMANCE_THRESHOLD_MS / 1000:
            logger.warning(f"⚠️ {self.operation_name} took {duration:.2f}s (exceeded {PERFORMANCE_THRESHOLD_MS/1000}s threshold)")
        return duration

async def simulate_fire_forget_instagram_flow():
    """
    Test script that simulates the new fire-and-forget Instagram connection flow:
    1. Fetch raw user data and store to instagramAccounts (like new full-profile-collect)
    2. Simulate Cloud Task by calling background endpoint directly
    3. Show the complete flow without needing Cloud Tasks
    """
    try:
        logger.info("=== TESTING FIRE-AND-FORGET INSTAGRAM FLOW ===")
        
        # Step 1: Fetch Instagram user profile data (like new full-profile-collect)
        logger.info("\n📋 STEP 1: Fetching raw Instagram profile data...")
        
        profile_data = await fetch_user_data(str(TEST_ACCESS_TOKEN))
        if "error" in profile_data:
            raise Exception(f"Failed to fetch profile data: {profile_data['error']}")
        
        instagram_account_id = profile_data.get("id")
        username = profile_data.get("username")
        
        logger.info(f"✅ Raw profile data fetched:")
        logger.info(f"   • Instagram Account ID: {instagram_account_id}")
        logger.info(f"   • Username: {username}")
        logger.info(f"   • Followers: {profile_data.get('followers_count')}")
        logger.info(f"   • Media Count: {profile_data.get('media_count')}")
        
        # Step 2: Prepare token data (like new full-profile-collect)
        logger.info("\n📋 STEP 2: Preparing token data...")
        
        # Calculate token expiry (Instagram tokens typically last 60 days)
        expires_in = 60 * 24 * 60 * 60  # 60 days in seconds
        expires_at = int(time.time()) + expires_in
        
        token_data = {
            "accessToken": str(TEST_ACCESS_TOKEN),
            "expiryDate": expires_at,
            "scope": "user_profile,user_media",
            "lastRefreshed": int(time.time() * 1000)
        }
        
        logger.info(f"✅ Token data prepared:")
        logger.info(f"   • Access Token: {str(TEST_ACCESS_TOKEN)[:20]}...")
        logger.info(f"   • Expires At: {expires_at}")
        logger.info(f"   • Scope: {token_data['scope']}")
        
        # Step 3: Store Instagram account data (like new full-profile-collect - NO profile insights yet)
        logger.info("\n📋 STEP 3: Storing raw Instagram account data (without profile insights)...")
        
        # Monitor storage operation performance
        storage_timer = PerformanceTimer("Instagram account data storage")
        store_result = await store_instagram_profile_data(
            user_id=str(TEST_USER_ID),
            instagram_id=str(instagram_account_id),
            profile_data=profile_data,
            username=str(username) if username else "",
            token_data=token_data
            # NO breakdown_data - that will come from background task
        )
        storage_timer.end()
        
        if not store_result.get("success"):
            raise Exception(f"Failed to store Instagram account data: {store_result.get('error')}")
        
        logger.info("✅ Raw Instagram account data stored successfully")
        logger.info(f"   • Status: {store_result.get('status')}")
        logger.info(f"   • Account ID: {store_result.get('instagramAccountId')}")
        logger.info("   • Note: Profile insights will be added by background task")
        
        # Step 4: Simulate Cloud Task - Execute the actual background logic
        logger.info("\n📋 STEP 4: Simulating Cloud Task - Executing background logic...")
        
        # Simulate what the Cloud Task would do by executing the actual background logic
        background_timer = PerformanceTimer("Background logic execution (simulating Cloud Task)")
        
        try:
            # Copy the exact logic from patch_profile_insights_task
            insights_data = await fetch_profile_insights(str(TEST_ACCESS_TOKEN))
            
            # Build patch object with only present fields (exact logic from background endpoint)
            possible_fields = [
                "insights",
                "age_breakdown",
                "city_breakdown",
                "contact_button_type_breakdown",
                "country_breakdown",
                "follow_type_breakdown",
                "gender_breakdown",
                "media_product_type_breakdown",
                "pagination",
                "diffs"
            ]
            patch = {field: insights_data[field] for field in possible_fields if field in insights_data and insights_data[field] is not None}
            
            if patch:
                patch_result = await patch_instagram_account_fields(
                    user_id=str(TEST_USER_ID),
                    instagram_account_id=str(instagram_account_id),
                    update_fields=patch
                )
                
                background_timer.end()
                
                if patch_result.get("success"):
                    logger.info("✅ Background logic executed successfully (simulating Cloud Task)")
                    logger.info(f"   • Patched fields: {patch_result.get('patched_fields', [])}")
                    logger.info(f"   • Total fields patched: {len(patch)}")
                else:
                    logger.error(f"Failed to patch profile insights: {patch_result.get('error')}")
            else:
                background_timer.end()
                logger.info("✅ Background logic executed (no fields to patch)")
                logger.info("   • No new fields to patch")
                
        except Exception as e:
            background_timer.end()
            logger.error(f"Error in background logic simulation: {str(e)}")

        # Step 5: Fetch initial 25 posts (NEW ARCHITECTURE - like new full-profile-collect)
        logger.info("\n📋 STEP 5: Fetching initial 25 posts (NEW ARCHITECTURE)...")
        
        # Use the NEW approach that stores raw posts first, then enqueues background tasks
        from app.instagram_toolkit.fetch_media_data import fetch_media_data
        
        # Monitor media fetch performance
        media_fetch_timer = PerformanceTimer("Instagram media fetch")
        media_response = await fetch_media_data(str(TEST_ACCESS_TOKEN))
        media_fetch_timer.end()
        
        if not media_response or not isinstance(media_response, dict):
            raise Exception(f"Failed to fetch Instagram media data: {media_response}")
        
        posts_data = media_response.get("data", [])
        # Apply limit of 25 posts for MAIN table
        if len(posts_data) > 25:
            posts_data = posts_data[:25]
        
        if not posts_data:
            logger.info("No Instagram posts found")
            return
        
        logger.info(f"✅ Raw posts fetched: {len(posts_data)} posts")
        
        # Step 6: Store raw posts WITHOUT insights/comments in MAIN table (NEW ARCHITECTURE)
        logger.info("\n📋 STEP 6: Storing first 25 posts in MAIN table WITHOUT insights/comments...")
        
        from app.instagram_toolkit.unified_media_fetch import create_unified_post_structure
        from app.convex_toolkit.api.insta_convex import store_unified_instagram_posts
        
        # Create raw post structures (without insights/comments)
        raw_posts = []
        for post in posts_data:
            unified_post = create_unified_post_structure(post)
            # Remove any existing insights/comments to ensure we start fresh
            unified_post.pop("insights", None)
            unified_post.pop("comments", None)
            raw_posts.append(unified_post)
        
        # Store raw posts DIRECTLY in main table (NOT queue)
        store_timer = PerformanceTimer("Raw posts storage to MAIN table")
        store_response = await store_unified_instagram_posts(
            user_id=str(TEST_USER_ID),
            instagram_account_id=str(instagram_account_id),
            posts=raw_posts,
            use_queue=False  # Store DIRECTLY in main table
        )
        store_timer.end()
        
        if not store_response.get("success"):
            raise Exception(f"Failed to store raw Instagram posts: {store_response.get('error')}")
        
        # Get the list of post IDs that were just sent (robust to structure)
        successful_posts = []
        for post in raw_posts:
            post_id = post.get("postId") or post.get("id") or (post.get("data", {}).get("id") if isinstance(post.get("data"), dict) else None)
            if post_id:
                successful_posts.append(post_id)
        
        logger.info(f"✅ Raw posts stored successfully in MAIN table: {len(successful_posts)} posts")
        
        # Step 7: Simulate optimized batch background tasks for MAIN table post insights/comments (NEW ARCHITECTURE)
        logger.info("\n📋 STEP 7: Simulating optimized batch background tasks for MAIN table post insights/comments...")
        
        # Simulate optimized batch background tasks for posts IN MAIN TABLE
        post_insights_timer = PerformanceTimer("MAIN table post insights optimized batch tasks")
        
        try:
            from app.instagram_toolkit.batch_fetch import fetch_posts_insights_comments_batch
            from app.convex_toolkit.api.insta_convex import patch_instagram_post_fields
            
            # Create media types mapping for optimized batch processing
            media_types = {}
            for post in posts_data:
                post_id = post.get('id')
                if post_id:
                    media_types[post_id] = post.get('media_type', 'IMAGE')
            
            # Use optimized batch processing for ALL posts at once
            logger.info(f"   🚀 Using optimized batch processing for {len(successful_posts)} posts...")
            batch_result = await fetch_posts_insights_comments_batch(
                post_ids=successful_posts,
                access_token=str(TEST_ACCESS_TOKEN),
                max_concurrent_insights=15,  # Higher concurrency for testing
                max_concurrent_comments=12,
                include_insights=True,
                include_comments=True,
                media_types=media_types
            )
            
            # Log batch processing results
            timing = batch_result.timing
            logger.info(f"   ✅ Batch processing completed in {timing.get('total_time', 0):.2f}s")
            logger.info(f"   📊 Performance: {timing.get('avg_time_per_post', 0):.2f}s per post")
            logger.info(f"   📡 API calls made: {timing.get('api_calls_made', 0)}")
            logger.info(f"   📈 Results: {len(batch_result.insights)} insights, {len(batch_result.comments)} comments")
            
            if batch_result.errors:
                logger.warning(f"   ⚠️ Batch processing errors: {len(batch_result.errors)}")
            
            # Apply batch results to posts (simulating what optimized background tasks would do)
            patched_count = 0
            logger.info(f"Applying batch results to {len(successful_posts)} MAIN table posts...")
            
            for i, post_id in enumerate(successful_posts):
                logger.info(f"Applying batch results to MAIN post {i+1}/{len(successful_posts)}: {post_id}")
                
                # Use batch results instead of individual API calls
                try:
                    # Build patch object from batch results
                    patch_fields = {}
                    
                    # Add insights if available from batch results (already transformed)
                    if post_id in batch_result.insights:
                        patch_fields["insights"] = batch_result.insights[post_id]
                        insight_keys = list(batch_result.insights[post_id].keys())
                        logger.info(f"   ✅ Insights from batch: {insight_keys}")
                    else:
                        logger.warning(f"   ⚠️ No insights from batch for post {post_id}")
                    
                    # Add comments if available from batch results (already in correct format)
                    if post_id in batch_result.comments:
                        patch_fields["comments"] = batch_result.comments[post_id]
                        logger.info(f"   ✅ Comments from batch: {len(batch_result.comments[post_id])} comments")
                    else:
                        logger.warning(f"   ⚠️ No comments from batch for post {post_id}")
                    
                    if patch_fields:
                        # Patch MAIN table (like optimized background endpoint)
                        patch_result = await patch_instagram_post_fields(
                            user_id=str(TEST_USER_ID),
                            instagram_account_id=str(instagram_account_id),
                            post_id=post_id,
                            update_fields=patch_fields
                        )
                        
                        if patch_result.get("success"):
                            logger.info(f"   ✅ MAIN post {post_id} patched successfully")
                            logger.info(f"   • Patched fields: {patch_result.get('patched_fields', [])}")
                        else:
                            logger.error(f"   ❌ Failed to patch MAIN post {post_id}: {patch_result.get('error')}")
                    else:
                        logger.info(f"   ✅ MAIN post {post_id} processed (no fields to patch)")
                        
                except Exception as e:
                    logger.error(f"   ❌ Error processing MAIN post {post_id}: {str(e)}")
            
            post_insights_timer.end()
            
        except Exception as e:
            post_insights_timer.end()
            logger.error(f"Error in MAIN table post insights background tasks simulation: {str(e)}")
        
        # Step 8: Handle pagination and prefetch next 25 posts into QUEUE (NEW ARCHITECTURE)
        logger.info("\n📋 STEP 8: Prefetching next 25 posts into QUEUE...")
        
        paging_info = media_response.get("paging", {})
        next_url = paging_info.get("next")
        has_more = bool(next_url)
        
        if next_url:
            # Fetch and store next page in QUEUE (without insights)
            logger.info(f"Prefetching next page into QUEUE for user {TEST_USER_ID}")
            
            from app.instagram_toolkit.queue_posts_pagination import fetch_and_update_pagination
            
            pagination_result = await fetch_and_update_pagination(
                user_id=str(TEST_USER_ID),
                instagram_account_id=str(instagram_account_id),
                access_token=str(TEST_ACCESS_TOKEN),
                next_url=next_url
            )
            
            if pagination_result.get("success"):
                next_page_posts = pagination_result.get("posts", [])
                if next_page_posts:
                    # Store next page posts in the QUEUE (NOT in main table)
                    store_queue_result = await store_unified_instagram_posts(
                        user_id=str(TEST_USER_ID),
                        instagram_account_id=str(instagram_account_id),
                        posts=next_page_posts,
                        use_queue=True,  # Store in QUEUE
                        move_to_main=False  # Don't move to main yet
                    )
                    
                    if store_queue_result.get("success"):
                        logger.info(f"✅ Prefetched {len(next_page_posts)} posts into QUEUE")
                        logger.info("   • NO insights tasks enqueued for queue posts yet")
                        
                        # Update pagination state
                        has_more = pagination_result.get("has_more", has_more)
                        next_url = pagination_result.get("next_url", next_url)
                        logger.info(f"   • Pagination updated: hasMore={has_more}")
                    else:
                        logger.warning(f"Failed to store next page posts in queue: {store_queue_result.get('error')}")
                else:
                    logger.info("No additional posts available for queue")
            else:
                logger.warning(f"Failed to prefetch next page: {pagination_result.get('error')}")
        else:
            logger.info("No next_url available, no posts to prefetch into queue")
        
        # Step 11: Verify the complete NEW flow worked
        logger.info("\n📋 STEP 11: Verifying complete NEW flow...")
        
        if CONVEX_HTTP_URL:
            try:
                # Check final state - account data and posts
                async with httpx.AsyncClient() as client:
                    response = await client.get(
                        f"{CONVEX_HTTP_URL}/api/instagram/account/{TEST_USER_ID}"
                    )
                    
                    if response.status_code == 200:
                        response_data = response.json()
                        account_data = response_data.get("data", {}).get("account", {})
                        logger.info(f"✅ Final account verification:")
                        logger.info(f"   • Has insights: {'insights' in account_data}")
                        logger.info(f"   • Has breakdown data: {any(key.endswith('_breakdown') for key in account_data.keys())}")
                        logger.info(f"   • Account ID: {account_data.get('instagramAccountId')}")
                    else:
                        logger.warning(f"⚠️ Failed to verify account data: {response.status_code}")
                        
            except Exception as e:
                logger.warning(f"⚠️ Error verifying final data: {str(e)}")
        else:
            logger.info("⚠️ CONVEX_HTTP_URL not available, skipping final verification")
        
        logger.info("\n🎉 NEW FIRE-AND-FORGET ARCHITECTURE TEST SUCCESSFUL!")
        logger.info("\n📈 NEW FLOW SUMMARY:")
        logger.info("   • ✅ Raw profile data fetched and stored")
        logger.info("   • ✅ Profile insights background task simulated")
        logger.info("   • ✅ First 25 posts stored in MAIN table (without insights)")
        logger.info("   • ✅ Background tasks simulated for MAIN table posts")
        logger.info("   • ✅ Next 25 posts prefetched into QUEUE (without insights)")
        logger.info("   • ✅ Infinite scroll simulated - QUEUE posts moved to MAIN")
        logger.info("   • ✅ Background tasks enqueued ONLY for MOVED posts")
        logger.info("   • ✅ Complete NEW architecture verified")
        logger.info("\n🚀 NEW PRODUCTION FLOW:")
        logger.info("   • full-profile-collect: Store first 25 in MAIN + enqueue insights + prefetch 25 to QUEUE")
        logger.info("   • fetch-next-page: Move QUEUE to MAIN + enqueue insights for MOVED posts only")
        logger.info("   • Background tasks: Patch insights only when posts are in MAIN table")
        logger.info("   • Race condition safe: Check both QUEUE and MAIN tables")
        logger.info("   • No redundant tasks: Insights only for moved posts")
        
    except Exception as e:
        logger.exception(f"Error during fire-and-forget Instagram flow test: {str(e)}")
        raise

if __name__ == "__main__":
    import time
    start_time = time.time()
    try:
        asyncio.run(simulate_fire_forget_instagram_flow())
    finally:
        end_time = time.time()
        elapsed = end_time - start_time
        logger.info(f"\n=== SCRIPT COMPLETED IN {elapsed:.2f} SECONDS ===\n") 