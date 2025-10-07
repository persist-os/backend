#!/usr/bin/env python3
"""
Real-time webhook monitoring dashboard

Displays live statistics and recent events for the webhook system.

Usage:
    python monitor_webhooks.py
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from app.convex_toolkit.api.webhook_events import (
    get_webhook_stats,
    get_failed_webhooks,
    get_webhook_history,
)


def clear_screen():
    """Clear terminal screen"""
    print("\033[2J\033[H", end="")


def format_time(iso_string):
    """Format ISO timestamp to readable time"""
    try:
        if not iso_string:
            return "Unknown"
        # Handle Unix timestamps
        if isinstance(iso_string, (int, float)):
            dt = datetime.fromtimestamp(iso_string / 1000)
            return dt.strftime("%H:%M:%S")
        # Try parsing ISO string
        dt = datetime.fromisoformat(iso_string.replace("Z", "+00:00"))
        return dt.strftime("%H:%M:%S")
    except:
        return str(iso_string)[:20]


async def display_dashboard():
    """Display the monitoring dashboard"""
    
    # Fetch data
    stats = await get_webhook_stats()
    failed = await get_failed_webhooks(limit=5)
    
    # Build dashboard
    clear_screen()
    
    print("╔" + "═" * 78 + "╗")
    print("║" + " " * 20 + "🎛️  WEBHOOK MONITORING DASHBOARD" + " " * 26 + "║")
    print("╚" + "═" * 78 + "╝")
    
    # Current time
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n⏰ Last Updated: {now}")
    
    # Statistics
    print("\n" + "─" * 80)
    print("📊 Overall Statistics")
    print("─" * 80)
    
    if isinstance(stats, dict):
        total = stats.get('total', 0)
        completed = stats.get('completed', 0)
        failed_count = stats.get('failed', 0)
        pending = stats.get('pending', 0)
        processing = stats.get('processing', 0)
        avg_time = stats.get('averageProcessingTime', 0)
        
        # Calculate success rate
        if total > 0:
            success_rate = (completed / total) * 100
        else:
            success_rate = 0
        
        print(f"""
   Total Events:       {total:>6}
   Completed:          {completed:>6}  ({success_rate:.1f}% success rate)
   Failed:             {failed_count:>6}
   Pending:            {pending:>6}
   Processing:         {processing:>6}
        """)
        
        if avg_time:
            print(f"   Avg Processing:     {avg_time:>6.0f}ms")
    else:
        print("\n   ⚠️  Unable to fetch statistics")
    
    # Recent failures
    print("\n" + "─" * 80)
    print("⚠️  Recent Failures")
    print("─" * 80)
    
    if isinstance(failed, list) and failed:
        for i, event in enumerate(failed[:5], 1):
            event_id = event.get('eventId', 'unknown')[:30]
            event_type = event.get('eventType', 'unknown')[:35]
            error = event.get('error', 'No error message')[:60]
            received_at = format_time(event.get('receivedAt'))
            
            print(f"\n   {i}. {event_type}")
            print(f"      ID: {event_id}")
            print(f"      Error: {error}")
            print(f"      Time: {received_at}")
    elif isinstance(failed, list):
        print("\n   ✅ No recent failures")
    else:
        print("\n   ⚠️  Unable to fetch failed webhooks")
    
    # Footer
    print("\n" + "─" * 80)
    print("Press Ctrl+C to stop monitoring")
    print("─" * 80)


async def monitor_loop(refresh_seconds=10):
    """Run monitoring loop"""
    try:
        while True:
            await display_dashboard()
            await asyncio.sleep(refresh_seconds)
    except KeyboardInterrupt:
        clear_screen()
        print("\n👋 Monitoring stopped\n")


async def display_recent_events(limit=10):
    """Display recent webhook events"""
    print("\n" + "=" * 80)
    print("📜 Recent Webhook Events")
    print("=" * 80)
    
    # Get recent events (without user filter to see all)
    history = await get_webhook_history(user_id=None, limit=limit)
    
    if isinstance(history, list) and history:
        for i, event in enumerate(history, 1):
            event_id = event.get('eventId', 'unknown')[:30]
            event_type = event.get('eventType', 'unknown')[:40]
            status = event.get('status', 'unknown')
            user_id = event.get('userId', 'N/A')[:20]
            received_at = format_time(event.get('receivedAt'))
            
            # Status emoji
            status_emoji = {
                'completed': '✅',
                'failed': '❌',
                'processing': '⏳',
                'pending': '⏸️'
            }.get(status, '❓')
            
            print(f"\n{i}. {status_emoji} {event_type}")
            print(f"   ID: {event_id}")
            print(f"   User: {user_id}")
            print(f"   Status: {status}")
            print(f"   Time: {received_at}")
            
            if event.get('processingDuration'):
                print(f"   Duration: {event['processingDuration']}ms")
    elif isinstance(history, list):
        print("\n   No events found")
    else:
        print("\n   ⚠️  Unable to fetch event history")
    
    print("\n" + "=" * 80 + "\n")


def print_usage():
    """Print usage information"""
    print("""
╔════════════════════════════════════════════════════════════════════════════╗
║                       Webhook Monitoring Tool                              ║
╚════════════════════════════════════════════════════════════════════════════╝

Usage:
    python monitor_webhooks.py [command] [options]

Commands:
    dashboard       Live monitoring dashboard (default)
    recent          Show recent webhook events
    failed          Show recent failed webhooks
    stats           Show current statistics

Options:
    --refresh N     Refresh interval in seconds (default: 10)
    --limit N       Number of events to show (default: 10)

Examples:
    python monitor_webhooks.py
    python monitor_webhooks.py dashboard --refresh 5
    python monitor_webhooks.py recent --limit 20
    python monitor_webhooks.py failed --limit 5

Requirements:
    - Backend server must be running
    - Convex must be deployed and accessible
    - Environment variables must be configured

""")


async def show_stats():
    """Show statistics only"""
    stats = await get_webhook_stats()
    
    print("\n" + "=" * 80)
    print("📊 Webhook Statistics")
    print("=" * 80)
    
    if isinstance(stats, dict):
        for key, value in stats.items():
            formatted_key = key.replace('_', ' ').title()
            if isinstance(value, float):
                print(f"   {formatted_key}: {value:.2f}")
            else:
                print(f"   {formatted_key}: {value}")
    else:
        print("\n   ⚠️  Unable to fetch statistics")
    
    print("\n" + "=" * 80 + "\n")


async def show_failed(limit=10):
    """Show failed webhooks"""
    failed = await get_failed_webhooks(limit=limit)
    
    print("\n" + "=" * 80)
    print("⚠️  Failed Webhook Events")
    print("=" * 80)
    
    if isinstance(failed, list) and failed:
        for i, event in enumerate(failed, 1):
            event_id = event.get('eventId', 'unknown')
            event_type = event.get('eventType', 'unknown')
            error = event.get('error', 'No error message')
            stack = event.get('errorStack', 'No stack trace')
            received_at = format_time(event.get('receivedAt'))
            
            print(f"\n{i}. {event_type}")
            print(f"   Event ID: {event_id}")
            print(f"   Error: {error}")
            print(f"   Time: {received_at}")
            
            if len(stack) > 200:
                print(f"   Stack: {stack[:200]}...")
            else:
                print(f"   Stack: {stack}")
    elif isinstance(failed, list):
        print("\n   ✅ No failed webhooks found")
    else:
        print("\n   ⚠️  Unable to fetch failed webhooks")
    
    print("\n" + "=" * 80 + "\n")


if __name__ == "__main__":
    args = sys.argv[1:]
    
    # Parse command
    command = "dashboard"
    refresh = 10
    limit = 10
    
    if args and not args[0].startswith("--"):
        command = args.pop(0)
    
    # Parse options
    i = 0
    while i < len(args):
        if args[i] == "--refresh" and i + 1 < len(args):
            refresh = int(args[i + 1])
            i += 2
        elif args[i] == "--limit" and i + 1 < len(args):
            limit = int(args[i + 1])
            i += 2
        elif args[i] in ["--help", "-h"]:
            print_usage()
            sys.exit(0)
        else:
            i += 1
    
    # Run command
    try:
        if command == "dashboard":
            print("\n🎛️  Starting webhook monitoring dashboard...")
            print(f"Refresh interval: {refresh} seconds\n")
            asyncio.run(monitor_loop(refresh_seconds=refresh))
        elif command == "recent":
            asyncio.run(display_recent_events(limit=limit))
        elif command == "failed":
            asyncio.run(show_failed(limit=limit))
        elif command == "stats":
            asyncio.run(show_stats())
        else:
            print(f"\n❌ Unknown command: {command}")
            print_usage()
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n\n👋 Goodbye!\n")
        sys.exit(0)
    except Exception as e:
        print(f"\n\n❌ Error: {str(e)}\n")
        import traceback
        traceback.print_exc()
        sys.exit(1)

