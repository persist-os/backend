#!/usr/bin/env python3
"""
Test script to check Instagram queue status directly.
"""

import asyncio
import httpx
import os
import logging
from typing import Dict, Any

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
CONVEX_HTTP_URL = os.getenv("CONVEX_HTTP_URL")
TEST_USER_ID = "aQW9xQRgoycKUu1HAYnC0NfuGHn1"
TEST_INSTAGRAM_ACCOUNT_ID = "30301506206100282"

async def test_queue_status():
    """Test the queue status directly."""
    if not CONVEX_HTTP_URL:
        logger.error("CONVEX_HTTP_URL not set")
        return
    
    logger.info("🔍 Testing queue status directly...")
    
    try:
        async with httpx.AsyncClient() as client:
            # Test the queue status endpoint directly
            response = await client.post(
                f"{CONVEX_HTTP_URL}/api/instagram/queue/status",
                json={
                    "userId": TEST_USER_ID,
                    "instagramAccountId": TEST_INSTAGRAM_ACCOUNT_ID
                }
            )
            
            logger.info(f"📊 Queue status response: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                logger.info(f"📊 Queue status data: {data}")
                
                if data.get("success"):
                    queue_count = data.get("data", {}).get("queueCount", 0)
                    logger.info(f"📊 Queue count: {queue_count}")
                else:
                    logger.error(f"❌ Queue status failed: {data.get('error')}")
            else:
                logger.error(f"❌ Queue status request failed: {response.status_code}")
                logger.error(f"Response: {response.text}")
                
    except Exception as e:
        logger.error(f"❌ Error testing queue status: {str(e)}")

async def test_pagination_status():
    """Test the pagination status directly."""
    if not CONVEX_HTTP_URL:
        logger.error("CONVEX_HTTP_URL not set")
        return
    
    logger.info("🔍 Testing pagination status directly...")
    
    try:
        async with httpx.AsyncClient() as client:
            # Test the pagination endpoint directly
            response = await client.get(
                f"{CONVEX_HTTP_URL}/api/instagram/pagination/{TEST_USER_ID}/{TEST_INSTAGRAM_ACCOUNT_ID}"
            )
            
            logger.info(f"📊 Pagination response: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                logger.info(f"📊 Pagination data: {data}")
                
                if data.get("success"):
                    pagination = data.get("data", {})
                    logger.info(f"📊 Has more posts: {pagination.get('hasMorePosts')}")
                    logger.info(f"📊 Total posts fetched: {pagination.get('totalPostsFetched')}")
                    logger.info(f"📊 Next URL: {pagination.get('nextUrl', 'None')[:100]}...")
                else:
                    logger.error(f"❌ Pagination failed: {data.get('error')}")
            else:
                logger.error(f"❌ Pagination request failed: {response.status_code}")
                logger.error(f"Response: {response.text}")
                
    except Exception as e:
        logger.error(f"❌ Error testing pagination status: {str(e)}")

async def main():
    """Run all tests."""
    logger.info("🚀 Starting Instagram queue and pagination tests...")
    
    await test_queue_status()
    await test_pagination_status()
    
    logger.info("✅ Tests completed!")

if __name__ == "__main__":
    asyncio.run(main()) 