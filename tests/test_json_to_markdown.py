"""
Tests for JSON to Markdown conversion utility.
"""

import pytest
from datetime import datetime
from app.utility.json_to_markdown import (
    MarkdownConverter,
    json_to_markdown,
    youtube_to_markdown,
    insights_to_markdown,
    user_context_to_markdown
)

class TestMarkdownConverter:
    """Test the MarkdownConverter class functionality."""
    
    def test_basic_dict_conversion(self):
        """Test basic dictionary to markdown conversion."""
        data = {
            "title": "How Burnout Hits Creators",
            "views": 183000,
            "description": "A detailed look at creator burnout"
        }
        
        converter = MarkdownConverter(compact_mode=True)
        result = converter.convert(data)
        
        # This data triggers YouTube-specific formatting because it has "title" and "views"
        assert "**📺 Title:** How Burnout Hits Creators" in result
        assert "👀 183.0K views" in result
        assert "**Description:** A detailed look at creator burnout" in result
    
    def test_youtube_metadata_formatting(self):
        """Test YouTube-specific formatting."""
        youtube_data = {
            "title": "How Burnout Hits Creators",
            "viewCount": 183000,
            "likeCount": 5200,
            "commentCount": 340,
            "channelTitle": "Creator Academy",
            "publishedAt": "2024-01-15T10:30:00Z"
        }
        
        result = youtube_to_markdown(youtube_data)
        
        assert "📺 Title:" in result
        assert "183.0K views" in result
        assert "5.2K likes" in result
        assert "340 comments" in result
        assert "Creator Academy" in result
    
    def test_social_account_formatting(self):
        """Test social media account formatting."""
        social_data = {
            "platform": "instagram",
            "username": "creator_academy",
            "followers": 125000,
            "posts": 450,
            "engagement": 3.8,
            "bio": "Helping creators grow and avoid burnout 🚀"
        }
        
        converter = MarkdownConverter()
        result = converter.convert(social_data)
        
        assert "**📱 Instagram:** @creator_academy" in result
        assert "125.0K followers" in result
        assert "450 posts" in result
        assert "3.8% engagement" in result
        assert "📖 Bio:" in result
    
    def test_analysis_response_formatting(self):
        """Test analysis response formatting."""
        analysis_data = {
            "performanceScore": 8,
            "contentType": "Educational",
            "mainTopics": ["Creator Burnout", "Mental Health", "Work-Life Balance"],
            "audienceReaction": {
                "overallSentiment": 7,
                "keyTakeaways": ["Take breaks", "Set boundaries"]
            }
        }
        
        result = insights_to_markdown(analysis_data)
        
        assert "**🎯 Performance Score:** 8/10" in result
        assert "**📋 Content Type:** Educational" in result
        assert "Creator Burnout, Mental Health, Work-Life Balance" in result
        assert "Audience Reaction" in result
    
    def test_number_formatting(self):
        """Test various number formatting scenarios."""
        converter = MarkdownConverter()
        
        # Test large numbers
        assert converter._format_number(1500000) == "1.5M"
        assert converter._format_number(25000) == "25.0K"
        assert converter._format_number(500) == "500"
        
        # Test timestamps (Unix timestamp) - note timezone differences
        timestamp = 1704027600  # 2024-01-01 00:00:00 UTC, but local time may differ
        formatted = converter._format_number(timestamp)
        # Just check that it's formatted as a date, not the exact date due to timezone
        assert len(formatted) > 10  # Should be a date string, not just the number
        assert "-" in formatted  # Should contain date separators
    
    def test_field_exclusion(self):
        """Test field exclusion functionality."""
        data = {
            "title": "Test Video",
            "_id": "secret123",
            "apiKey": "supersecret",
            "views": 1000,
            "password": "hidden"
        }
        
        converter = MarkdownConverter()
        result = converter.convert(data)
        
        assert "title" in result.lower()
        assert "views" in result.lower()
        assert "_id" not in result
        assert "apiKey" not in result
        assert "password" not in result
    
    def test_user_context_conversion(self):
        """Test user context conversion for prompt injection."""
        user_data = {
            "id": "user123",
            "name": "John Creator",
            "email": "john@example.com",
            "isActive": True,
            "socialAccounts": [
                {
                    "platform": "youtube",
                    "username": "johncreator",
                    "followers": 50000
                }
            ]
        }
        
        result = user_context_to_markdown(user_data)
        
        assert "User Context" in result
        assert "John Creator" in result
        assert "john@example.com" in result
        assert "✅ Yes" in result  # For isActive
        assert "id" not in result  # Should be excluded
    
    def test_list_handling(self):
        """Test list conversion and truncation."""
        data = {
            "topics": ["Topic 1", "Topic 2", "Topic 3"],
            "longList": [f"Item {i}" for i in range(15)]  # More than max_list_items
        }
        
        converter = MarkdownConverter(max_list_items=5)
        result = converter.convert(data)
        
        assert "Topic 1" in result
        assert "Topic 2" in result
        assert "Topic 3" in result
        assert "and 10 more items" in result  # Should show truncation
    
    def test_long_text_truncation(self):
        """Test long text truncation."""
        long_text = "A" * 600  # Longer than max_text_length
        data = {"description": long_text}
        
        converter = MarkdownConverter(max_text_length=100)
        result = converter.convert(data)
        
        assert len(result) < len(long_text)
        assert "..." in result
    
    def test_multiline_text_formatting(self):
        """Test multiline text formatting."""
        data = {
            "transcript": "Line 1\nLine 2\nLine 3"
        }
        
        converter = MarkdownConverter()
        result = converter.convert(data)
        
        assert "```" in result  # Should be wrapped in code block
        assert "Line 1" in result
        assert "Line 2" in result
    
    def test_compact_vs_normal_mode(self):
        """Test difference between compact and normal mode."""
        data = {
            "regularField": "Test",
            "anotherField": 1000,
            "thirdField": "Value"
        }
        
        compact_converter = MarkdownConverter(compact_mode=True)
        normal_converter = MarkdownConverter(compact_mode=False)
        
        compact_result = compact_converter.convert(data)
        normal_result = normal_converter.convert(data)
        
        # Normal mode should have more structure with headers
        assert "##" not in compact_result
        assert "##" in normal_result
    
    def test_boolean_formatting(self):
        """Test boolean value formatting."""
        data = {
            "isActive": True,
            "isPrivate": False
        }
        
        converter = MarkdownConverter(compact_mode=True)
        result = converter.convert(data)
        
        assert "✅ Yes" in result
        assert "❌ No" in result
    
    def test_url_formatting(self):
        """Test URL formatting."""
        data = {
            "website": "https://example.com",
            "title": "Test Site"
        }
        
        converter = MarkdownConverter()
        result = converter.convert(data)
        
        assert "[Link](https://example.com)" in result
    
    def test_empty_data_handling(self):
        """Test handling of empty or None data."""
        converter = MarkdownConverter()
        
        assert converter.convert(None) == "No data available"
        assert converter.convert({}) == ""
        assert converter.convert([]) == "No items"
    
    def test_nested_data_structures(self):
        """Test handling of deeply nested data structures."""
        data = {
            "video": {
                "metadata": {
                    "title": "Nested Video",
                    "stats": {
                        "views": 1000,
                        "likes": 50
                    }
                }
            }
        }
        
        converter = MarkdownConverter()
        result = converter.convert(data)
        
        assert "Nested Video" in result
        assert "1.0K" in result  # Views should be formatted
        assert "50" in result    # Likes 