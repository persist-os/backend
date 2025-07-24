"""
Test suite for Gmail Pendulum integration.

Demonstrates the improved timezone-aware datetime handling for Gmail functionality.
"""

import pytest
import pendulum
from app.gmail_toolkit.time_utils import GmailTimeProcessor, extract_gmail_timestamp, create_sliding_window_query


class TestGmailPendulumIntegration:
    """Test the new Pendulum-based Gmail time processing."""
    
    def test_gmail_time_processor_init(self):
        """Test GmailTimeProcessor initialization with different timezones."""
        # Default UTC timezone
        processor_utc = GmailTimeProcessor()
        assert processor_utc.user_timezone == "UTC"
        
        # Custom timezone
        processor_ny = GmailTimeProcessor("America/New_York")
        assert processor_ny.user_timezone == "America/New_York"
    
    def test_extract_gmail_timestamp_with_internal_date(self):
        """Test timestamp extraction from Gmail internalDate field."""
        processor = GmailTimeProcessor()
        
        # Mock Gmail message with internalDate
        message = {
            "internalDate": "1640995200000"  # 2022-01-01 00:00:00 UTC in milliseconds
        }
        
        timestamp = processor.extract_gmail_timestamp(message)
        assert timestamp == 1640995200000
    
    def test_extract_gmail_timestamp_with_headers(self):
        """Test timestamp extraction from Gmail headers."""
        processor = GmailTimeProcessor()
        
        # Mock Gmail message with header date
        message = {
            "payload": {
                "headers": [
                    {"name": "Date", "value": "Sat, 1 Jan 2022 00:00:00 +0000"}
                ]
            }
        }
        
        timestamp = processor.extract_gmail_timestamp(message)
        
        # Convert back to verify
        expected_dt = pendulum.parse("2022-01-01T00:00:00+00:00")
        expected_timestamp = int(expected_dt.timestamp() * 1000)
        
        assert timestamp == expected_timestamp
    
    def test_create_sliding_window_query(self):
        """Test sliding window query generation."""
        processor = GmailTimeProcessor()
        
        # Test with recent timestamp (should use incremental)
        one_hour_ago = pendulum.now("UTC").subtract(hours=1)
        recent_timestamp = int(one_hour_ago.timestamp() * 1000)
        
        query = processor.create_sliding_window_query(recent_timestamp)
        
        # Should create a query with "after:" format
        assert query.startswith("after:")
        assert len(query) > len("after:")
    
    def test_create_sliding_window_query_stale_timestamp(self):
        """Test sliding window with stale timestamp (>20 days old)."""
        processor = GmailTimeProcessor()
        
        # Test with stale timestamp
        thirty_days_ago = pendulum.now("UTC").subtract(days=30)
        stale_timestamp = int(thirty_days_ago.timestamp() * 1000)
        
        query = processor.create_sliding_window_query(stale_timestamp)
        
        # Should fall back to 20-day window
        assert query.startswith("after:")
        
        # Extract date from query and verify it's approximately 20 days ago
        date_part = query.replace("after:", "")
        query_date = pendulum.parse(date_part, strict=False)
        twenty_days_ago = pendulum.now("UTC").subtract(days=20)
        
        # Allow 1-day tolerance for test timing
        assert abs((query_date - twenty_days_ago).total_seconds()) < 86400
    
    def test_format_email_timestamp_for_user(self):
        """Test formatting timestamps for user display."""
        # Test with New York timezone
        processor = GmailTimeProcessor("America/New_York")
        
        # Use a known timestamp: 2022-01-01 12:00:00 UTC
        timestamp = 1640995200000 + (12 * 60 * 60 * 1000)  # Add 12 hours
        
        formatted = processor.format_email_timestamp_for_user(timestamp)
        
        # Should be formatted in user's timezone
        assert "January" in formatted
        assert "2022" in formatted
        # Should show local time (7 AM in EST)
        assert "7:00 AM" in formatted or "7:00" in formatted
    
    def test_schedule_email_send_time(self):
        """Test email scheduling with timezone awareness."""
        processor = GmailTimeProcessor("America/New_York")
        
        # Test scheduling for optimal hour (9 AM)
        scheduled = processor.schedule_email_send_time()
        
        # Should be a Pendulum DateTime
        assert isinstance(scheduled, pendulum.DateTime)
        
        # Should be in user's timezone
        assert scheduled.timezone_name == "America/New_York"
        
        # Should be at 9 AM or next day 9 AM
        assert scheduled.hour == 9
        assert scheduled.minute == 0
    

    
    def test_analyze_email_timing_patterns(self):
        """Test email timing pattern analysis."""
        processor = GmailTimeProcessor("UTC")
        
        # Create mock email timestamps (various hours)
        base_time = pendulum.now("UTC").replace(hour=9, minute=0, second=0, microsecond=0)
        timestamps = [
            int(base_time.add(hours=0).timestamp() * 1000),  # 9 AM
            int(base_time.add(hours=1).timestamp() * 1000),  # 10 AM
            int(base_time.add(hours=0).add(days=1).timestamp() * 1000),  # 9 AM next day
            int(base_time.add(hours=3).timestamp() * 1000),  # 12 PM
        ]
        
        analysis = processor.analyze_email_timing_patterns(timestamps)
        
        # Should return analysis structure
        assert "peak_hours" in analysis
        assert "peak_days" in analysis
        assert "timezone" in analysis
        assert "total_emails" in analysis
        
        # Should identify 9 AM as peak hour (appears twice)
        peak_hours = analysis["peak_hours"]
        assert len(peak_hours) > 0
        assert peak_hours[0]["hour"] == 9
        assert peak_hours[0]["count"] == 2
    
    def test_backward_compatibility_functions(self):
        """Test that backward compatibility functions work."""
        # Test the module-level convenience functions
        
        # Mock Gmail message
        message = {"internalDate": "1640995200000"}
        
        # Test extract function
        timestamp = extract_gmail_timestamp(message, "UTC")
        assert timestamp == 1640995200000
        
        # Test sliding window function
        query = create_sliding_window_query(1640995200000)
        assert query.startswith("after:")


class TestGmailPendulumErrorHandling:
    """Test error handling in Pendulum Gmail integration."""
    
    def test_extract_timestamp_invalid_message(self):
        """Test handling of invalid Gmail messages."""
        processor = GmailTimeProcessor()
        
        # Empty message
        timestamp = processor.extract_gmail_timestamp({})
        
        # Should return current time (within last minute)
        now = pendulum.now("UTC").timestamp() * 1000
        assert abs(timestamp - now) < 60000  # Within 1 minute
    
    def test_sliding_window_invalid_timestamp(self):
        """Test sliding window with invalid timestamp."""
        processor = GmailTimeProcessor()
        
        # Invalid timestamp
        query = processor.create_sliding_window_query("invalid")
        
        # Should fall back to 20-day window
        assert query.startswith("after:")
    
    def test_format_timestamp_invalid_input(self):
        """Test formatting with invalid timestamp."""
        processor = GmailTimeProcessor()
        
        # Invalid timestamp
        formatted = processor.format_email_timestamp_for_user("invalid")
        
        # Should return error message
        assert formatted == "Unknown date"


# Integration test with realistic Gmail data
class TestGmailPendulumRealisticScenarios:
    """Test with realistic Gmail scenarios."""
    
    def test_creator_workflow_timezone_handling(self):
        """Test a realistic creator workflow with multiple timezones."""
        # Creator in Los Angeles
        la_processor = GmailTimeProcessor("America/Los_Angeles")
        
        # Brand email from London (sent at 10 AM London time)
        london_time = pendulum.now("Europe/London").replace(hour=10, minute=0)
        brand_email_timestamp = int(london_time.timestamp() * 1000)
        
        # Format for creator display
        formatted = la_processor.format_email_timestamp_for_user(brand_email_timestamp)
        
        # Should show LA time (2 AM due to 8-hour difference)
        assert "2:00 AM" in formatted or "2:00" in formatted
        
        # Schedule follow-up email for optimal time in creator's timezone
        followup_time = la_processor.schedule_email_send_time()
        
        # Should be 9 AM LA time
        assert followup_time.timezone_name == "America/Los_Angeles"
        assert followup_time.hour == 9
    
    def test_global_brand_collaboration_scheduling(self):
        """Test scheduling emails for global brand collaborations."""
        timezones = [
            "America/New_York",
            "Europe/London", 
            "Asia/Tokyo",
            "Australia/Sydney"
        ]
        
        optimal_times = []
        
        for tz in timezones:
            processor = GmailTimeProcessor(tz)
            scheduled = processor.schedule_email_send_time()
            optimal_times.append({
                "timezone": tz,
                "local_time": scheduled.format("HH:mm"),
                "utc_time": scheduled.in_timezone("UTC").format("HH:mm")
            })
        
        # Each should be scheduled for 9 AM local time
        for time_info in optimal_times:
            assert time_info["local_time"] == "09:00"
        
        # UTC times should be different due to timezone offsets
        utc_times = [t["utc_time"] for t in optimal_times]
        assert len(set(utc_times)) > 1  # Should have different UTC times 