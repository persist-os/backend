#!/usr/bin/env python3

import asyncio
import os
import sys
import logging
from dotenv import load_dotenv

# Add the parent directory to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.convex_toolkit.api.insta_convex import get_instagram_account, get_instagram_account_pagination

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Test credentials
TEST_USER_ID = os.getenv("TEST_USER_ID")
TEST_INSTAGRAM_ACCOUNT_ID = "24018288987851598"

async def debug_pagination():
    """Debug the pagination query issue"""
    
    if not TEST_USER_ID:
        logger.error("❌ TEST_USER_ID not found in environment variables")
        return
    
    logger.info(f"🔍 DEBUGGING PAGINATION ISSUE")
    logger.info(f"TEST_USER_ID: {TEST_USER_ID}")
    logger.info(f"TEST_INSTAGRAM_ACCOUNT_ID: {TEST_INSTAGRAM_ACCOUNT_ID}")
    
    # 1. Test direct account retrieval
    logger.info(f"\n📋 STEP 1: Testing direct account retrieval...")
    account_response = await get_instagram_account(TEST_USER_ID)
    if account_response and account_response.get("success"):
        account_data = account_response["data"]["account"]
        pagination_in_account = account_data.get("pagination", {})
        logger.info(f"✅ Direct account query - Pagination found: {pagination_in_account}")
        logger.info(f"   hasMorePosts: {pagination_in_account.get('hasMorePosts')}")
        logger.info(f"   nextUrl exists: {bool(pagination_in_account.get('nextUrl'))}")
        logger.info(f"   totalPostsFetched: {pagination_in_account.get('totalPostsFetched')}")
    else:
        logger.error(f"❌ Direct account query failed")
        return

    # 2. Test pagination-specific query
    logger.info(f"\n🔍 STEP 2: Testing pagination-specific query...")
    pagination_response = await get_instagram_account_pagination(TEST_USER_ID, TEST_INSTAGRAM_ACCOUNT_ID)
    logger.info(f"Pagination query response: {pagination_response}")
    
    if pagination_response:
        logger.info(f"✅ Pagination query returned data: {pagination_response}")
    else:
        logger.error(f"❌ Pagination query returned null/empty")

if __name__ == "__main__":
    asyncio.run(debug_pagination()) 