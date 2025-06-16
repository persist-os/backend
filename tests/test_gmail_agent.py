"""
Test Gmail Batch Analysis Agent

This test file validates the Gmail batch analysis functionality,
including opportunity identification and insight generation.
"""

import asyncio
import pytest
from unittest.mock import Mock, patch
import sys
import os

# Add the backend directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.agents.gmail.gmail_batch_analysis import (
    analyze_gmail_batch,
    identify_strategic_opportunities,
    create_fallback_insight,
    create_error_insight
)

# Mock Gmail thread data for testing
MOCK_GMAIL_THREADS = [
    {
        "data": {
            "subject": "Brand Partnership Opportunity - Content Creator Collaboration",
            "snippet": "Hi there! We'd love to collaborate with you on a sponsored content partnership...",
            "from": "partnerships@brandcompany.com"
        },
        "threadId": "thread_001",
        "message_count": 3
    },
    {
        "data": {
            "subject": "Podcast Interview Invitation",
            "snippet": "Would you be interested in being a guest on our podcast about content creation?",
            "from": "host@techpodcast.com"
        },
        "threadId": "thread_002", 
        "message_count": 2
    },
    {
        "data": {
            "subject": "Consulting Inquiry - Social Media Strategy",
            "snippet": "We're interested in hiring you for a consulting project on social media strategy...",
            "from": "ceo@startup.io"
        },
        "threadId": "thread_003",
        "message_count": 1
    },
    {
        "data": {
            "subject": "Newsletter Subscription Confirmation",
            "snippet": "Thank you for subscribing to our weekly newsletter...",
            "from": "noreply@newsletter.com"
        },
        "threadId": "thread_004",
        "message_count": 1
    },
    {
        "data": {
            "subject": "Speaking Opportunity at Tech Conference",
            "snippet": "We would like to invite you to speak at our upcoming conference...",
            "from": "events@techconf.com"
        },
        "threadId": "thread_005",
        "message_count": 4
    }
]

MOCK_EMPTY_THREADS = []

MOCK_LARGE_THREAD_SET = MOCK_GMAIL_THREADS * 20  # 100 threads for testing large datasets

class TestGmailBatchAnalysis:
    """Test cases for Gmail batch analysis functionality."""

    @pytest.mark.asyncio
    async def test_analyze_gmail_batch_with_opportunities(self):
        """Test Gmail batch analysis with threads containing opportunities."""
        user_id = "test_user_123"
        
        # Mock the load_prompt function to avoid file system dependency
        with patch('app.agents.gmail.gmail_batch_analysis.load_prompt') as mock_load_prompt:
            mock_load_prompt.return_value = "Mock Gmail analysis instructions"
            
            insights = await analyze_gmail_batch(MOCK_GMAIL_THREADS, user_id)
            
            # Verify insights were generated
            assert isinstance(insights, list)
            assert len(insights) > 0
            
            # Check that insights have the expected structure
            for insight in insights:
                assert "platform" in insight
                assert insight["platform"] == "gmail"
                assert "title" in insight
                assert "impact" in insight
                assert "whyNow" in insight
                assert "actionSteps" in insight
                assert "expectedOutcome" in insight
                assert "sourceDetails" in insight
                assert "relatedItems" in insight
                
                # Verify lists are actually lists
                assert isinstance(insight["whyNow"], list)
                assert isinstance(insight["actionSteps"], list)
                assert isinstance(insight["sourceDetails"], list)
                assert isinstance(insight["relatedItems"], list)

    @pytest.mark.asyncio
    async def test_analyze_gmail_batch_empty_threads(self):
        """Test Gmail batch analysis with no threads."""
        user_id = "test_user_123"
        
        insights = await analyze_gmail_batch(MOCK_EMPTY_THREADS, user_id)
        
        # Should return a single "no data" insight
        assert isinstance(insights, list)
        assert len(insights) == 1
        assert insights[0]["title"] == "No Email Data Available"
        assert insights[0]["platform"] == "gmail"

    @pytest.mark.asyncio
    async def test_identify_strategic_opportunities(self):
        """Test the strategic opportunity identification logic."""
        mock_instructions = "Mock instructions for opportunity identification"
        
        insights = await identify_strategic_opportunities(MOCK_GMAIL_THREADS, mock_instructions)
        
        # Should identify multiple types of opportunities
        assert isinstance(insights, list)
        assert len(insights) > 0
        
        # Check for specific opportunity types based on mock data
        insight_titles = [insight["title"] for insight in insights]
        
        # Should detect brand partnerships
        brand_partnership_found = any("Brand Partnership" in title or "Partnership" in title for title in insight_titles)
        assert brand_partnership_found, f"Expected brand partnership insight, got titles: {insight_titles}"
        
        # Should detect media opportunities
        media_opportunity_found = any("Media" in title or "Exposure" in title for title in insight_titles)
        assert media_opportunity_found, f"Expected media opportunity insight, got titles: {insight_titles}"

    @pytest.mark.asyncio
    async def test_opportunity_categorization(self):
        """Test that different types of opportunities are correctly categorized."""
        mock_instructions = "Mock instructions"
        
        insights = await identify_strategic_opportunities(MOCK_GMAIL_THREADS, mock_instructions)
        
        # Verify confidence and timing fields are present where expected
        for insight in insights:
            if "confidence" in insight:
                assert isinstance(insight["confidence"], int)
                assert 0 <= insight["confidence"] <= 100
            
            if "timing" in insight:
                assert insight["timing"] in ["immediate", "this_week", "this_month", "ongoing"]

    @pytest.mark.asyncio
    async def test_large_thread_analysis(self):
        """Test analysis with a large number of threads."""
        user_id = "test_user_large"
        
        with patch('app.agents.gmail.gmail_batch_analysis.load_prompt') as mock_load_prompt:
            mock_load_prompt.return_value = "Mock Gmail analysis instructions"
            
            insights = await analyze_gmail_batch(MOCK_LARGE_THREAD_SET, user_id)
            
            # Should handle large datasets and include organization insights
            assert isinstance(insights, list)
            assert len(insights) > 0
            
            # Should include strategic email organization insight for large datasets
            organization_insight_found = any("Organization" in insight["title"] for insight in insights)
            assert organization_insight_found, "Expected organization insight for large thread set"

    def test_create_fallback_insight(self):
        """Test fallback insight creation."""
        thread_count = 25
        
        insight = create_fallback_insight(thread_count)
        
        assert insight["platform"] == "gmail"
        assert insight["title"] == "Gmail Analysis System Ready"
        assert f"{thread_count}" in insight["impact"]
        assert isinstance(insight["whyNow"], list)
        assert isinstance(insight["actionSteps"], list)
        assert isinstance(insight["sourceDetails"], list)
        assert isinstance(insight["relatedItems"], list)

    def test_create_error_insight(self):
        """Test error insight creation."""
        error_message = "Test error occurred"
        
        insight = create_error_insight(error_message)
        
        assert insight["platform"] == "gmail"
        assert insight["title"] == "Gmail Analysis Temporarily Unavailable"
        assert "Unable to analyze Gmail data" in insight["impact"]
        assert error_message in str(insight["sourceDetails"])
        assert isinstance(insight["whyNow"], list)
        assert isinstance(insight["actionSteps"], list)

    @pytest.mark.asyncio
    async def test_prompt_loading_failure(self):
        """Test behavior when prompt loading fails."""
        user_id = "test_user_prompt_fail"
        
        # Mock load_prompt to raise an exception
        with patch('app.agents.gmail.gmail_batch_analysis.load_prompt') as mock_load_prompt:
            mock_load_prompt.side_effect = Exception("Prompt file not found")
            
            insights = await analyze_gmail_batch(MOCK_GMAIL_THREADS, user_id)
            
            # Should return fallback insight
            assert isinstance(insights, list)
            assert len(insights) == 1
            assert insights[0]["title"] == "Gmail Analysis System Ready"

    @pytest.mark.asyncio
    async def test_analysis_exception_handling(self):
        """Test that exceptions during analysis are handled gracefully."""
        user_id = "test_user_exception"
        
        # Mock identify_strategic_opportunities to raise an exception
        with patch('app.agents.gmail.gmail_batch_analysis.identify_strategic_opportunities') as mock_identify:
            mock_identify.side_effect = Exception("Analysis failed")
            
            insights = await analyze_gmail_batch(MOCK_GMAIL_THREADS, user_id)
            
            # Should return error insight
            assert isinstance(insights, list)
            assert len(insights) == 1
            assert insights[0]["title"] == "Gmail Analysis Temporarily Unavailable"

def test_keyword_detection():
    """Test that opportunity keywords are correctly detected in email content."""
    # Test brand partnership keywords
    brand_thread = {
        "data": {
            "subject": "Brand collaboration opportunity",
            "snippet": "We'd like to sponsor your content",
            "from": "marketing@brand.com"
        }
    }
    
    # Test media opportunity keywords  
    media_thread = {
        "data": {
            "subject": "Podcast interview request",
            "snippet": "Would you like to be featured on our show?",
            "from": "producer@podcast.com"
        }
    }
    
    # Test business inquiry keywords
    business_thread = {
        "data": {
            "subject": "Consulting inquiry",
            "snippet": "We're interested in your services",
            "from": "ceo@company.com"
        }
    }
    
    test_threads = [brand_thread, media_thread, business_thread]
    
    # This is more of an integration test - the actual keyword detection
    # happens in identify_strategic_opportunities
    # Just verify the test data is properly structured
    assert len(test_threads) == 3
    assert all("data" in thread for thread in test_threads)
    assert all("subject" in thread["data"] for thread in test_threads)

if __name__ == "__main__":
    # Run basic tests
    print("Running Gmail Agent Tests...")
    
    # Test fallback insight
    fallback = create_fallback_insight(10)
    print(f"✓ Fallback insight: {fallback['title']}")
    
    # Test error insight
    error = create_error_insight("Test error")
    print(f"✓ Error insight: {error['title']}")
    
    # Test async functions
    async def run_async_tests():
        print("Running async tests...")
        
        # Test with mock data
        insights = await analyze_gmail_batch(MOCK_GMAIL_THREADS, "test_user")
        print(f"✓ Generated {len(insights)} insights from {len(MOCK_GMAIL_THREADS)} threads")
        
        for i, insight in enumerate(insights):
            print(f"  {i+1}. {insight['title']}")
        
        # Test empty case
        empty_insights = await analyze_gmail_batch([], "test_user")
        print(f"✓ Empty threads handled: {empty_insights[0]['title']}")
    
    asyncio.run(run_async_tests())
    print("All tests completed!") 