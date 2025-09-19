#!/usr/bin/env python3
"""
Test script to demonstrate the enhanced dam logging functionality.

This script shows how the new dam fullness logging captures detailed metrics
including percentages, token counts, word counts, and status indicators.
"""

import asyncio
import logging
import sys
import os

# Add the backend directory to the path
sys.path.append(os.path.join(os.path.dirname(__file__), 'app'))

from app.agents.persona_crystallization.crystal_dam.crystal_dam import (
    add_content, get_dam_status, log_dam_status, clear_user_dam
)
from app.models.crystal_dam_models import ContentSource

# Set up logging to see the dam logs
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def test_dam_logging():
    """Test the enhanced dam logging functionality."""
    test_user_id = "test_user_123"
    
    print("🧪 Testing Enhanced Dam Logging Functionality")
    print("=" * 60)
    
    # Clear any existing content
    print("\n1. Clearing any existing dam content...")
    clear_result = clear_user_dam(test_user_id)
    print(f"   Cleared: {clear_result}")
    
    # Test 1: Add small content and check status
    print("\n2. Adding small content...")
    small_content = "This is a small test message to see how the dam logging works."
    await add_content(test_user_id, small_content, ContentSource.CHAT, "test_conv_1")
    
    # Log current status
    print("\n3. Logging current dam status...")
    log_dam_status(test_user_id, "TEST_SMALL_CONTENT")
    
    # Test 2: Add more content to build up the dam
    print("\n4. Adding more content to build up the dam...")
    medium_content = """
    This is a longer piece of content that will help us see how the dam fullness
    metrics work. It contains multiple sentences and should contribute significantly
    to both the token count and word count. The dam logging should show us exactly
    how full the dam is getting with detailed percentages and ratios.
    
    We can see how the system tracks:
    - Token count and percentage
    - Word count and percentage  
    - Item count and percentage
    - Overall fullness status
    - Remaining capacity
    - Critical status indicators
    """
    
    await add_content(test_user_id, medium_content, ContentSource.NOTE, "test_note_1")
    log_dam_status(test_user_id, "TEST_MEDIUM_CONTENT")
    
    # Test 3: Add even more content to approach limits
    print("\n5. Adding more content to approach dam limits...")
    large_content = """
    This is an even larger piece of content designed to push the dam closer to its limits.
    The crystal dam system has configurable thresholds for tokens, words, and items.
    When any of these thresholds are reached, the dam will automatically process
    the accumulated content to generate persona shards.
    
    The enhanced logging system now provides:
    - Real-time fullness percentages
    - Detailed ratio calculations (0.0 to 1.0)
    - Remaining capacity tracking
    - Status indicators (MINIMAL, LOW, MODERATE, HIGH, CRITICAL, FULL)
    - Comprehensive progress strings
    - Critical state warnings
    
    This allows for much better monitoring and debugging of the dam system.
    We can see exactly how full the dam is at any point in time and understand
    when and why processing triggers occur.
    """
    
    await add_content(test_user_id, large_content, ContentSource.CHAT, "test_conv_2")
    log_dam_status(test_user_id, "TEST_LARGE_CONTENT")
    
    # Test 4: Get detailed status information
    print("\n6. Getting detailed dam status...")
    status = get_dam_status(test_user_id)
    
    print(f"\n📊 DETAILED DAM STATUS:")
    print(f"   User ID: {status['user_id']}")
    print(f"   Dam Size: {status['dam_size']} items")
    print(f"   Total Tokens: {status['total_tokens']}")
    print(f"   Total Words: {status['total_words']}")
    print(f"   Token Progress: {status['token_progress']}")
    print(f"   Word Progress: {status['word_progress']}")
    print(f"   Item Progress: {status['item_progress']}")
    print(f"   Overall Progress: {status['overall_progress']}")
    print(f"   Fullness Status: {status['fullness_status']}")
    print(f"   Is Critical: {status['is_critical']}")
    print(f"   Is High: {status['is_high']}")
    print(f"   Has Timer: {status['has_timer']}")
    print(f"   Processing: {status['processing']}")
    
    # Test 5: Manual status logging
    print("\n7. Manual status logging...")
    log_dam_status(test_user_id, "FINAL_TEST")
    
    print("\n✅ Dam logging test completed!")
    print("Check the logs above to see the detailed dam fullness information.")

if __name__ == "__main__":
    asyncio.run(test_dam_logging())

