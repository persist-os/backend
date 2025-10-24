"""
Test script to verify context usage tracking is working end-to-end.

Run: python test_context_tracking.py
"""

import asyncio
from app.services.context_usage_tracker import context_usage_tracker

async def test_tracking():
    """Test that tracking writes to Convex."""
    
    print("🔍 Testing context usage tracking...")
    
    # Mock enrichment result (as if from context_enrichment_service)
    mock_enrichment_result = {
        "vector_search_results": [
            {
                "_id": "test_note_123",
                "contentType": "note",
                "relevance_score": 0.85,
                "relevance_reason": "Highly relevant to user query"
            },
            {
                "_id": "test_crystal_456",
                "contentType": "crystal",
                "relevance_score": 0.72,
                "relevance_reason": "Matches user's behavioral pattern"
            }
        ],
        "shard_results": [
            {
                "_id": "test_shard_789",
                "relevance_score": 0.68,
                "relevance_reason": "Recent relevant insight"
            }
        ],
        "project_items": [],
        "enrichment_metadata": {
            "arm_id": "test_arm",
            "strategy_params": {
                "threshold": 0.35,
                "limit": 5,
                "content_types": ["note", "crystal", "conversation"]
            }
        }
    }
    
    # Test tracking
    print("📝 Calling track_context_usage...")
    success = await context_usage_tracker.track_context_usage(
        user_id="test_user_001",
        output_type="chat",
        output_id="test_conversation_001",
        enrichment_result=mock_enrichment_result,
        engagement_score=None
    )
    
    if success:
        print("✅ Tracking succeeded!")
        print("\n🔎 Check Convex Dashboard:")
        print("   1. Go to your Convex dashboard")
        print("   2. Navigate to 'context_usage_logs' table")
        print("   3. You should see a new entry with:")
        print("      - userId: test_user_001")
        print("      - outputType: chat")
        print("      - outputId: test_conversation_001")
        print("      - contextItemsUsed: 3 items (2 vector results + 1 shard)")
    else:
        print("❌ Tracking failed!")
        print("Check the logs above for errors.")

if __name__ == "__main__":
    asyncio.run(test_tracking())

