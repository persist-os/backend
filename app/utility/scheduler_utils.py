"""
Scheduling utilities for calculating next run times and managing schedules.
"""
import time
from datetime import datetime, timedelta
from typing import Optional, Union, Dict, Any

def calculate_next_run(
    frequency: str, 
    current_time: Optional[float] = None,
    last_run: Optional[float] = None
) -> int:
    """
    Calculate the next run time based on frequency.
    
    Args:
        frequency: One of 'hourly', 'daily', 'weekly', 'monthly', '5min', '15min'
        current_time: Current timestamp (defaults to now)
        last_run: Timestamp of last run (defaults to now)
        
    Returns:
        Unix timestamp of next run
    """
    current_time = current_time or time.time()
    last_run = last_run or current_time
    
    # Convert to datetime for easier manipulation
    dt = datetime.fromtimestamp(last_run)
    
    if frequency == "5min":
        # Admin-only: Every 5 minutes
        next_run = dt + timedelta(minutes=5)
    elif frequency == "15min":
        # Admin-only: Every 15 minutes
        next_run = dt + timedelta(minutes=15)
    elif frequency == "hourly":
        # Next hour, at the same minute/second as last run
        next_run = dt + timedelta(hours=1)
    elif frequency == "daily":
        # Same time tomorrow
        next_run = dt + timedelta(days=1)
    elif frequency == "weekly":
        # Same time, same day next week
        next_run = dt + timedelta(weeks=1)
    elif frequency == "monthly":
        # Same day next month (handles month boundaries)
        if dt.month == 12:
            next_run = dt.replace(year=dt.year + 1, month=1)
        else:
            # Try to keep the same day, but handle months with fewer days
            next_month = dt.month + 1
            next_year = dt.year
            if next_month > 12:
                next_month = 1
                next_year += 1
            
            # Find the last day of next month
            if next_month == 12:
                last_day_next_month = 31
            else:
                last_day_next_month = (datetime(next_year, next_month + 1, 1) - timedelta(days=1)).day
            
            # Use the last day if the current day exceeds next month's days
            day = min(dt.day, last_day_next_month)
            next_run = dt.replace(year=next_year, month=next_month, day=day)
    else:
        # Default to daily if frequency is not recognized
        next_run = dt + timedelta(days=1)
    
    # Ensure next run is in the future
    next_run_ts = int(next_run.timestamp())
    current_ts = int(current_time)
    
    if next_run_ts <= current_ts:
        # If next run is in the past, add another interval
        return calculate_next_run(frequency, current_ts, next_run_ts)
    
    return next_run_ts

def format_next_run(timestamp: int) -> str:
    """
    Format a timestamp as a human-readable string.
    
    Args:
        timestamp: Unix timestamp
        
    Returns:
        Formatted date/time string
    """
    if not timestamp:
        return "Not scheduled"
    
    dt = datetime.fromtimestamp(timestamp)
    now = datetime.now()
    delta = dt - now
    
    if delta.days < 0:
        return "Overdue"
    elif delta.days == 0:
        if delta.seconds < 60:
            return "In a few seconds"
        elif delta.seconds < 3600:
            minutes = delta.seconds // 60
            return f"In {minutes} minute{'s' if minutes > 1 else ''}"
        else:
            hours = delta.seconds // 3600
            return f"In {hours} hour{'s' if hours > 1 else ''}"
    elif delta.days == 1:
        return "Tomorrow at " + dt.strftime("%I:%M %p")
    elif delta.days < 7:
        return dt.strftime("%A at %I:%M %p")
    else:
        return dt.strftime("%b %d at %I:%M %p")

def validate_schedule(
    frequency: str, 
    start_time: Optional[int] = None,
    timezone: str = "UTC",
    is_admin: bool = False
) -> Dict[str, Any]:
    """
    Validate a schedule configuration.
    
    Args:
        frequency: One of 'hourly', 'daily', 'weekly', 'monthly', '5min', '15min'
        start_time: Optional start time (Unix timestamp)
        timezone: Timezone for the schedule
        is_admin: Whether the user is an admin (required for admin-only frequencies)
        
    Returns:
        Dictionary with validation results
    """
    # Admin-only frequencies for testing
    ADMIN_ONLY_FREQUENCIES = ["5min", "15min"]
    
    # Standard frequencies available to all users
    STANDARD_FREQUENCIES = ["hourly", "daily", "weekly", "monthly"]
    
    # Check if frequency is admin-only
    if frequency in ADMIN_ONLY_FREQUENCIES:
        if not is_admin:
            return {
                "valid": False,
                "error": f"Frequency '{frequency}' requires admin privileges. Admin-only frequencies: {', '.join(ADMIN_ONLY_FREQUENCIES)}"
            }
    
    # Validate frequency is in allowed list
    all_frequencies = STANDARD_FREQUENCIES + ADMIN_ONLY_FREQUENCIES
    if frequency not in all_frequencies:
        return {
            "valid": False,
            "error": f"Invalid frequency: {frequency}. Must be one of: {', '.join(STANDARD_FREQUENCIES)}"
        }
    
    if start_time and start_time < time.time():
        return {
            "valid": False,
            "error": "Start time must be in the future"
        }
    
    return {"valid": True}
