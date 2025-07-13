#!/usr/bin/env python3
"""
Simple script to run Instagram metric compatibility tests.
"""

import asyncio
import sys
import os
import logging
from typing import Dict, Any
from dotenv import load_dotenv

# Add the backend directory to the Python path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(backend_dir)

# Load environment variables
load_dotenv(os.path.join(backend_dir, '.env'))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from test_metric_compatibility import run_compatibility_test


async def main():
    """
    Run the metric compatibility test.
    """
    # Get credentials from environment variables
    TEST_ACCESS_TOKEN = os.getenv('TEST_ACCESS_TOKEN')
    
    if not TEST_ACCESS_TOKEN:
        print("Error: No TEST_ACCESS_TOKEN found in .env file")
        print("Please add TEST_ACCESS_TOKEN=your_instagram_access_token to your .env file")
        sys.exit(1)
    
    # Type assertion for mypy
    assert TEST_ACCESS_TOKEN is not None
    
    access_token = TEST_ACCESS_TOKEN.strip()
    
    if not access_token:
        print("Error: Empty access token in .env file")
        sys.exit(1)
    
    print("Starting Instagram metric compatibility test...")
    print("This will test all 25 metrics with various combinations of parameters.")
    print("The test may take 2-3 minutes to complete.")
    print()
    print(f"Using access token: {access_token[:20]}...")
    print()
    
    try:
        result = await run_compatibility_test(access_token)
        
        if "error" in result:
            print(f"Error occurred: {result['error']}")
            sys.exit(1)
        
        print("\n" + "="*60)
        print("TEST COMPLETED SUCCESSFULLY!")
        print("="*60)
        print()
        print("Results have been saved to:")
        print("- metric_compatibility_results.json (detailed results)")
        print("- metric_compatibility_final_list.txt (summary list)")
        print()
        print("Final compatibility list:")
        print("-" * 40)
        print(result["final_list"])
        
    except KeyboardInterrupt:
        print("\nTest interrupted by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\nUnexpected error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main()) 