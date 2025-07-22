#!/usr/bin/env python3

"""
Local Infinite Scroll Test Script

This script tests the infinite scroll logic without using Google Cloud Tasks.
It simulates the exact same flow as the production code but calls functions synchronously.

Usage:
    python test_infinite_scroll_local.py

Requirements:
    - TEST_USER_ID and TEST_ACCESS_TOKEN in .env file
    - Instagram account with posts in queue
    - Backend environment variables set
"""

import asyncio
import logging
import sys
import os
import time
import json
from typing import Dict, Any, List
from dotenv import load_dotenv

# Add the backend directory to the Python path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(backend_dir)

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Get credentials from environment variables
TEST_USER_ID = os.getenv('TEST_USER_ID')
TEST_ACCESS_TOKEN = os.getenv('TEST_ACCESS_TOKEN')

if not TEST_USER_ID or not TEST_ACCESS_TOKEN:
    raise ValueError("Missing required environment variables: TEST_USER_ID and TEST_ACCESS_TOKEN must be set in .env file")

logger.info(f"Using TEST_USER_ID: {TEST_USER_ID[:10]}...")
logger.info(f"Using TEST_ACCESS_TOKEN: {TEST_ACCESS_TOKEN[:20]}...")

async def get_access_token_and_account_id(user_id: str) -> tuple[str, str]:
    """Get access token and Instagram account ID from Convex."""
    try:
        from app.convex_toolkit.api.insta_convex import get_instagram_tokens, get_instagram_account
        
        # Get access token from Convex first
        tokens_response = await get_instagram_tokens(user_id)
        if tokens_response.get("success"):
            access_token = tokens_response.get("data", {}).get("tokens", {}).get("accessToken")
            if access_token:
                logger.info("✅ Access token retrieved successfully from Convex")
            else:
                # Fallback to .env
                access_token = TEST_ACCESS_TOKEN
                logger.info("✅ Using access token from .env (Convex token not available)")
        else:
            # Fallback to .env
            access_token = TEST_ACCESS_TOKEN
            logger.info("✅ Using access token from .env (Convex tokens failed)")

        # Get Instagram account ID
        account_response = await get_instagram_account(user_id)
        logger.info(f"Account response: {account_response}")
        
        if account_response:
            # Check if it's a direct account object or nested in data
            if account_response.get("instagramAccountId"):
                instagram_account_id = account_response["instagramAccountId"]
            elif account_response.get("account", {}).get("instagramAccountId"):
                instagram_account_id = account_response["account"]["instagramAccountId"]
            elif account_response.get("data", {}).get("instagramAccountId"):
                instagram_account_id = account_response["data"]["instagramAccountId"]
            elif account_response.get("data", {}).get("account", {}).get("instagramAccountId"):
                # Handle nested data.account.instagramAccountId structure
                instagram_account_id = account_response["data"]["account"]["instagramAccountId"]
            else:
                logger.error(f"Could not find instagramAccountId in response: {account_response}")
                raise Exception("No Instagram account ID found in response")
            
            logger.info(f"✅ Instagram account ID: {instagram_account_id}")
        else:
            raise Exception("No Instagram account found for user")

        assert access_token is not None, "access_token should not be None"
        assert instagram_account_id is not None, "instagram_account_id should not be None"
        return access_token, instagram_account_id
        
    except Exception as e:
        logger.error(f"Failed to get credentials: {e}")
        raise

async def move_posts_from_queue_to_main(user_id: str, instagram_account_id: str) -> List[str]:
    """Move posts from queue to main table (Step 1 of infinite scroll)"""
    import httpx
    
    logger.info(f"Moving posts from queue to main for user {user_id}")
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{os.getenv('CONVEX_HTTP_URL')}/api/instagram/move-queue-to-main",
            json={
                "userId": user_id,
                "instagramAccountId": instagram_account_id
            }
        )
        
        if response.status_code != 200:
            raise Exception(f"Failed to move posts: {response.status_code} {response.text}")
        
        data = response.json()
        if not data.get("success"):
            raise Exception(f"Failed to move posts: {data.get('error')}")
        
        moved_posts = data.get("data", {}).get("movedPosts", [])
        moved_post_ids = [post.get("postId") for post in moved_posts if post.get("postId")]
        
        logger.info(f"✅ Moved {len(moved_post_ids)} posts from queue to main")
        return moved_post_ids

async def fetch_post_insights_and_comments(user_id: str, access_token: str, post_id: str) -> Dict[str, Any]:
    """Fetch insights and comments for a single post using optimized batch processing (Step 2 of infinite scroll)"""
    try:
        from app.instagram_toolkit.batch_fetch import fetch_posts_insights_comments_batch
        
        # Use optimized batch processing (even for single post for consistency and performance)
        batch_result = await fetch_posts_insights_comments_batch(
            post_ids=[post_id],
            access_token=access_token,
            max_concurrent_insights=3,  # Lower concurrency for single post
            max_concurrent_comments=3,
            include_insights=True,
            include_comments=True,
            media_types=None  # Let it determine optimal metrics
        )
        
        # Extract results from batch
        insights_data = batch_result.insights.get(post_id, {})
        comments_data = {"data": batch_result.comments.get(post_id, [])}
        
        # Log performance improvement
        timing = batch_result.timing
        logger.info(f"Optimized fetch completed in {timing.get('total_time', 0):.2f}s for post {post_id}")
        
        return {
            "status": "success",
            "postId": post_id,
            "insights": insights_data,
            "comments": comments_data,
            "performance": {
                "batch_processing_time": timing.get('total_time', 0),
                "api_calls_made": timing.get('api_calls_made', 0)
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to fetch insights/comments for post {post_id}: {e}")
        return {
            "status": "error", 
            "postId": post_id,
            "error": str(e)
        }

async def fetch_next_page_posts(user_id: str, instagram_account_id: str, access_token: str) -> List[Dict]:
    """Fetch next page of posts and add to queue (Step 3 of infinite scroll)"""
    try:
        from app.convex_toolkit.api.insta_convex import get_instagram_account_pagination
        from app.instagram_toolkit.queue_posts_pagination import fetch_and_update_pagination
        
        # Get current pagination state
        logger.info("Getting pagination info...")
        pagination_response = await get_instagram_account_pagination(user_id, instagram_account_id)
        
        if not pagination_response.get("success"):
            logger.warning(f"Failed to get pagination info: {pagination_response.get('error')}")
            return []
            
        pagination_data = pagination_response.get("data", {})
        next_url = pagination_data.get("nextUrl")
        has_more = pagination_data.get("hasMorePosts", False)
        
        logger.info(f"Pagination state: hasMore={has_more}, nextUrl={'present' if next_url else 'None'}")
        
        if not next_url or not has_more:
            logger.info("No next_url available, no more posts to fetch")
            return []
        
        # Fetch next page
        logger.info("Fetching next page of posts...")
        result = await fetch_and_update_pagination(
            user_id=user_id,
            instagram_account_id=instagram_account_id,
            access_token=access_token,
            next_url=next_url
        )
        
        if not result.get("success"):
            logger.warning(f"Failed to fetch next page: {result.get('error')}")
            return []
        
        new_posts = result.get("posts", [])  # ✅ Fixed: use "posts" instead of "new_posts"
        logger.info(f"✅ Next page fetch complete: {len(new_posts)} posts will be added to queue")
        
        # Now store these posts in the queue
        logger.info("Storing next page posts in queue...")
        from app.convex_toolkit.api.insta_convex import store_unified_instagram_posts
        
        if new_posts:
            store_result = await store_unified_instagram_posts(
                user_id=user_id,
                instagram_account_id=instagram_account_id,
                posts=new_posts,
                use_queue=True,
                move_to_main=False  # Store in queue only
            )
            
            if store_result.get("success"):
                logger.info(f"✅ Successfully stored {len(new_posts)} posts in queue")
            else:
                logger.error(f"Failed to store posts in queue: {store_result.get('error')}")
                return []
        
        return new_posts
        
    except Exception as e:
        logger.error(f"Failed to fetch next page: {e}")
        return []

async def run_infinite_scroll_cycle(user_id: str, instagram_account_id: str, access_token: str, cycle_num: int) -> Dict[str, Any]:
    """Run one complete infinite scroll cycle"""
    logger.info(f"\n🔄 RUNNING TEST #{cycle_num}/2")
    logger.info("=" * 40)
    
    start_time = time.time()
    
    try:
        # Step 1: Move posts from queue to main
        logger.info("📦 STEP 1: Moving posts from queue to main...")
        moved_post_ids = await move_posts_from_queue_to_main(user_id, instagram_account_id)
        
        if not moved_post_ids:
            logger.warning("⚠️ No posts were moved from queue to main")
            if cycle_num > 1:
                # This is expected for cycle 2+ if no new posts were queued
                return {
                    "success": False,
                    "reason": "no_posts_in_queue",
                    "moved_posts": 0,
                    "insights_fetched": 0,
                    "next_page_posts": 0,
                    "duration": time.time() - start_time
                }
        
        # Step 2: Fetch insights for moved posts (parallel processing)
        logger.info("🔍 STEP 2: Fetching insights for moved posts...")
        if moved_post_ids:
            # Run insights fetch in parallel for all moved posts
            insights_tasks = [
                fetch_post_insights_and_comments(user_id, access_token, post_id) 
                for post_id in moved_post_ids
            ]
            
            insight_results = await asyncio.gather(*insights_tasks, return_exceptions=True)
            
            # Log results
            successful_insights = 0
            for i, result in enumerate(insight_results):
                if isinstance(result, Exception):
                    logger.error(f"❌ Post {moved_post_ids[i]} insights failed: {result}")
                elif isinstance(result, dict) and result.get("status") == "success":
                    successful_insights += 1
                else:
                    status = result.get("status") if isinstance(result, dict) else "unknown"
                    logger.warning(f"⚠️ Post {moved_post_ids[i]} insights: {status}")
            
            logger.info(f"✅ Successfully fetched insights for {successful_insights}/{len(moved_post_ids)} posts")
        else:
            successful_insights = 0
        
        # Step 3: Fetch next page and add to queue
        logger.info("📄 STEP 3: Fetching next page posts...")
        next_page_posts = await fetch_next_page_posts(user_id, instagram_account_id, access_token)
        
        duration = time.time() - start_time
        logger.info(f"✅ Test #{cycle_num} completed successfully in {duration:.2f}s")
        
        return {
            "success": True,
            "moved_posts": len(moved_post_ids),
            "insights_fetched": successful_insights,
            "next_page_posts": len(next_page_posts),
            "duration": duration
        }
        
    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"❌ Test #{cycle_num} failed after {duration:.2f}s: {e}")
        return {
            "success": False,
            "error": str(e),
            "moved_posts": 0,
            "insights_fetched": 0,
            "next_page_posts": 0,
            "duration": duration
        }

async def main():
    """Main test function"""
    logger.info("🚀 STARTING INFINITE SCROLL LOCAL TEST")
    logger.info("=" * 80)
    
    start_time = time.time()
    
    try:
        # Get credentials and account info
        logger.info("\n🔐 STEP 1: Getting access token and account info...")
        # Assert that TEST_USER_ID is not None (already checked above)
        assert TEST_USER_ID is not None, "TEST_USER_ID should not be None"
        access_token, instagram_account_id = await get_access_token_and_account_id(TEST_USER_ID)
        
        # Run 2 infinite scroll cycles
        results = []
        for cycle in range(1, 3):  # Run cycles 1 and 2
            try:
                result = await run_infinite_scroll_cycle(TEST_USER_ID, instagram_account_id, access_token, cycle)
                results.append(result)
                
                # Stop if cycle failed
                if not result["success"] and cycle > 1 and result.get("reason") != "no_posts_in_queue":
                    logger.error(f"❌ Test #{cycle} failed, stopping further cycles")
                    break
                elif not result["success"] and result.get("reason") == "no_posts_in_queue":
                    logger.warning(f"⚠️ Test #{cycle} skipped - no posts in queue (this is expected for subsequent cycles)")
                    break
                    
            except Exception as e:
                logger.error(f"❌ Test #{cycle} crashed: {e}")
                results.append({
                    "success": False,
                    "error": str(e),
                    "moved_posts": 0,
                    "insights_fetched": 0,
                    "next_page_posts": 0,
                    "duration": 0
                })
                break
            
            # Brief pause between cycles
            if cycle < 2:
                logger.info("⏸️ Brief pause before next cycle...")
                await asyncio.sleep(2)
        
        # Summary
        total_duration = time.time() - start_time
        successful_cycles = sum(1 for r in results if r["success"])
        total_moved = sum(r["moved_posts"] for r in results)
        total_insights = sum(r["insights_fetched"] for r in results)
        total_next_posts = sum(r["next_page_posts"] for r in results)
        
        logger.info("\n" + "=" * 80)
        logger.info("📊 INFINITE SCROLL TEST SUMMARY")
        logger.info("=" * 80)
        logger.info(f"✅ Successful cycles: {successful_cycles}/{len(results)}")
        logger.info(f"📦 Total posts moved: {total_moved}")
        logger.info(f"🔍 Total insights fetched: {total_insights}")
        logger.info(f"📄 Total next page posts: {total_next_posts}")
        logger.info(f"⏱️ Total duration: {total_duration:.2f}s")
        
        if successful_cycles == len(results):
            logger.info("🎉 All tests passed successfully!")
        else:
            logger.error("❌ Some tests failed. Check the logs above for details.")
        
        logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"💥 Test suite crashed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main()) 