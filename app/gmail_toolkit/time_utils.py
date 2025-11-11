"""
Gmail Time Utilities using Pendulum 3

Provides timezone-aware datetime operations specifically for Gmail functionality.
Replaces fragile datetime operations with robust Pendulum-based alternatives.
"""

import logging
from typing import Optional, Union, Dict, Any
import pendulum
from pendulum import DateTime
from email.utils import parsedate_to_datetime

logger = logging.getLogger(__name__)

# Default timezone for Gmail operations (most emails are in sender's local time)
DEFAULT_TIMEZONE = "UTC"


class GmailTimeProcessor:
    """Handles all Gmail timestamp processing with timezone awareness."""
    
    def __init__(self, user_timezone: Optional[str] = None):
        """
        Initialize with optional user timezone.
        
        Args:
            user_timezone: User's preferred timezone (e.g., "America/New_York")
        """
        self.user_timezone = user_timezone or DEFAULT_TIMEZONE
        
    def extract_gmail_timestamp(self, message: Dict[str, Any]) -> int:
        """
        Extract timestamp from Gmail message with timezone awareness.
        
        Args:
            message: Gmail message dictionary
            
        Returns:
            Unix timestamp in milliseconds (Convex format)
        """
        try:
            # Try internalDate first (most reliable)
            if 'internalDate' in message:
                # Gmail's internalDate is Unix timestamp in milliseconds
                return int(message['internalDate'])
            
            # Try headers Date field
            payload = message.get('payload', {})
            headers = payload.get('headers', [])
            
            if isinstance(headers, list):
                for header in headers:
                    if header.get('name', '').lower() == 'date' and header.get('value'):
                        try:
                            # Parse email date header with timezone awareness
                            email_dt = parsedate_to_datetime(header['value'])
                            
                            # Convert to Pendulum for timezone handling
                            if email_dt.tzinfo is None:
                                # Naive datetime - assume UTC
                                pdt = pendulum.instance(email_dt, tz="UTC")
                            else:
                                # Timezone-aware datetime
                                pdt = pendulum.instance(email_dt)
                            
                            # Return as milliseconds timestamp
                            return int(pdt.timestamp() * 1000)
                            
                        except (ValueError, TypeError) as e:
                            logger.warning(f"Failed to parse email date '{header['value']}': {e}")
                            continue
            
            # Fallback to current time
            logger.warning(f"No valid timestamp found in message, using current time")
            return int(pendulum.now("UTC").timestamp() * 1000)
            
        except Exception as e:
            logger.error(f"Error extracting Gmail timestamp: {e}")
            return int(pendulum.now("UTC").timestamp() * 1000)
    
    def create_sliding_window_query(self, last_fetch_timestamp: Optional[int] = None) -> str:
        """
        Create Gmail API query for time-based sliding window with timezone awareness.
        
        Args:
            last_fetch_timestamp: Last fetch timestamp in milliseconds
            
        Returns:
            Gmail API query string with date filter
        """
        try:
            if last_fetch_timestamp and isinstance(last_fetch_timestamp, (int, float)):
                # Convert to Pendulum datetime
                last_fetch = pendulum.from_timestamp(last_fetch_timestamp / 1000, tz="UTC")
                
                # Check if timestamp is stale (older than 20 days)
                twenty_days_ago = pendulum.now("UTC").subtract(days=20)
                
                if last_fetch < twenty_days_ago:
                    # Stale timestamp - use 20-day window
                    since_date = twenty_days_ago
                    logger.info(f"Stale timestamp detected, using 20-day window")
                else:
                    # Add 1-hour buffer to avoid missing recent emails
                    since_date = last_fetch.subtract(hours=1)
                    logger.info(f"Using incremental fetch since {since_date}")
            else:
                # No timestamp - use 20-day window for first connection
                since_date = pendulum.now("UTC").subtract(days=20)
                logger.info(f"No timestamp found, using 20-day window")
            
            # Format for Gmail API (YYYY/MM/DD)
            date_filter = f"after:{since_date.format('YYYY/MM/DD')}"
            return date_filter
            
        except Exception as e:
            logger.error(f"Error creating sliding window query: {e}")
            # Fallback to 20-day window
            fallback_date = pendulum.now("UTC").subtract(days=20)
            return f"after:{fallback_date.format('YYYY/MM/DD')}"
    
    def format_email_timestamp_for_user(self, timestamp_ms: int) -> str:
        """
        Format timestamp for user display in their timezone.
        
        Args:
            timestamp_ms: Unix timestamp in milliseconds
            
        Returns:
            Human-readable timestamp string
        """
        try:
            dt = pendulum.from_timestamp(timestamp_ms / 1000, tz=self.user_timezone)
            return dt.format('MMMM Do, YYYY [at] h:mm A')
        except Exception as e:
            logger.error(f"Error formatting timestamp: {e}")
            return "Unknown date"
    
    def schedule_email_send_time(
        self, 
        send_at: Union[DateTime, None] = None,
        optimal_hour: int = 9
    ) -> DateTime:
        """
        Schedule optimal email send time in user's timezone.
        
        Args:
            send_at: Specific send time (DateTime) or None for optimal scheduling
            optimal_hour: Optimal hour in user's timezone (default 9 AM)
            
        Returns:
            Pendulum DateTime for scheduled send
        """
        try:
            if send_at and isinstance(send_at, DateTime):
                return send_at.in_timezone(self.user_timezone)
            
            # Default to next optimal hour in user's timezone
            now = pendulum.now(self.user_timezone)
            
            if now.hour < optimal_hour:
                # Schedule for today at optimal hour
                return now.replace(hour=optimal_hour, minute=0, second=0, microsecond=0)
            else:
                # Schedule for tomorrow at optimal hour
                return now.add(days=1).replace(hour=optimal_hour, minute=0, second=0, microsecond=0)
                
        except Exception as e:
            logger.error(f"Error scheduling email send time: {e}")
            # Fallback to immediate send
            return pendulum.now(self.user_timezone)
    
    def analyze_email_timing_patterns(self, email_timestamps: list) -> Dict[str, Any]:
        """
        Analyze email timing patterns to find optimal engagement windows.
        
        Args:
            email_timestamps: List of timestamp milliseconds
            
        Returns:
            Dictionary with timing insights
        """
        try:
            if not email_timestamps:
                return {"peak_hours": [], "timezone": self.user_timezone}
            
            # Convert to Pendulum objects in user timezone
            emails = [
                pendulum.from_timestamp(ts / 1000, tz=self.user_timezone) 
                for ts in email_timestamps
            ]
            
            # Analyze hourly patterns
            hour_counts = {}
            day_counts = {}
            
            for email_dt in emails:
                hour = email_dt.hour
                day = email_dt.day_of_week  # 1=Monday, 7=Sunday
                
                hour_counts[hour] = hour_counts.get(hour, 0) + 1
                day_counts[day] = day_counts.get(day, 0) + 1
            
            # Find peak hours (top 3)
            peak_hours = sorted(hour_counts.items(), key=lambda x: x[1], reverse=True)[:3]
            peak_hours = [{"hour": hour, "count": count} for hour, count in peak_hours]
            
            # Find peak days
            peak_days = sorted(day_counts.items(), key=lambda x: x[1], reverse=True)[:3]
            day_names = ["", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            peak_days = [{"day": day_names[day], "count": count} for day, count in peak_days]
            
            return {
                "peak_hours": peak_hours,
                "peak_days": peak_days,
                "timezone": self.user_timezone,
                "total_emails": len(emails),
                "date_range": {
                    "start": min(emails).format('YYYY-MM-DD') if emails else None,
                    "end": max(emails).format('YYYY-MM-DD') if emails else None
                }
            }
            
        except Exception as e:
            logger.error(f"Error analyzing email timing patterns: {e}")
            return {"peak_hours": [], "timezone": self.user_timezone}


# Convenience functions for backward compatibility
def extract_gmail_timestamp(message: Dict[str, Any], user_timezone: str = "UTC") -> int:
    """Extract timestamp from Gmail message (backward compatible)."""
    processor = GmailTimeProcessor(user_timezone)
    return processor.extract_gmail_timestamp(message)


def create_sliding_window_query(last_fetch_timestamp: Optional[int] = None) -> str:
    """Create sliding window query (backward compatible)."""
    processor = GmailTimeProcessor()
    return processor.create_sliding_window_query(last_fetch_timestamp)


def format_email_timestamp(timestamp_ms: int, user_timezone: str = "UTC") -> str:
    """Format timestamp for user display (backward compatible)."""
    processor = GmailTimeProcessor(user_timezone)
    return processor.format_email_timestamp_for_user(timestamp_ms) 