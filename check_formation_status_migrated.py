#!/usr/bin/env python3
"""
Crystal Formation Status Checker - MIGRATED VERSION

This script demonstrates the new centralized ConvexClient approach.
Compare this to the old version to see the difference in response handling.
"""

import asyncio
import sys
import os
from datetime import datetime

# Add the app directory to the path
sys.path.append(os.path.join(os.path.dirname(__file__), 'app'))

# NEW: Single import for all Convex operations
from app.convex_toolkit.client import convex_client


async def check_formation_status(user_id: str):
    """Check the current formation status for a user."""
    
    print(f"🔍 Checking formation status for user: {user_id}")
    print("=" * 60)
    
    try:
        # Check formation eligibility
        print("\n1. FORMATION ELIGIBILITY CHECK")
        print("-" * 30)
        
        # NEW: Clean, consistent API call
        eligibility_response = await convex_client.check_formation_eligibility(
            user_id=user_id,
            min_shards=12,
            min_days_since_last_run=0.25
        )
        
        # NEW: Always the same response handling pattern
        if eligibility_response.success:
            eligibility_data = eligibility_response.data or {}
            print(f"✅ Eligible: {eligibility_data.get('eligible', False)}")
            print(f"📊 Shard Count: {eligibility_data.get('shardCount', 0)}")
            print(f"⏰ Days Since Last Run: {eligibility_data.get('daysSinceLastRun', 'N/A')}")
            print(f"🏃 Has Running Formation: {eligibility_data.get('hasRunningFormation', False)}")
            
            if not eligibility_data.get('eligible', False):
                reasons = eligibility_data.get('reasons', {})
                print(f"❌ Reasons: {reasons}")
        else:
            # NEW: Consistent error handling
            print(f"❌ Failed to check eligibility: {eligibility_response.error or 'Unknown error'}")
        
        # Check recent formation runs
        print("\n2. RECENT FORMATION RUNS")
        print("-" * 30)
        
        # NEW: Clean API call
        runs_response = await convex_client.get_formation_history(user_id, limit=5)
        
        # NEW: Same response handling pattern
        if runs_response.success:
            runs = runs_response.data or []
            if runs:
                for i, run in enumerate(runs, 1):
                    status = run.get('status', 'unknown')
                    trigger = run.get('trigger_type', 'unknown')
                    created = run.get('crystals_created', 0)
                    updated = run.get('crystals_updated', 0)
                    started = datetime.fromtimestamp(run.get('started_at', 0) / 1000).strftime('%Y-%m-%d %H:%M:%S')
                    
                    print(f"{i}. {status.upper()} - {trigger}")
                    print(f"   Started: {started}")
                    print(f"   Created: {created} crystals, Updated: {updated} crystals")
                    if run.get('error_message'):
                        print(f"   Error: {run['error_message']}")
                    print()
            else:
                print("No recent formation runs found")
        else:
            # NEW: Consistent error handling
            print(f"❌ Failed to get recent runs: {runs_response.error or 'Unknown error'}")
        
        # Check shard status
        print("\n3. SHARD STATUS")
        print("-" * 30)
        
        # NEW: Clean API call
        shards_response = await convex_client.get_user_shards(user_id)
        
        # NEW: Same response handling pattern
        if shards_response.success:
            shards = shards_response.data or []
            total_shards = len(shards)
            unprocessed = len([s for s in shards if s.get('status') == 'unprocessed'])
            used_for_crystal = len([s for s in shards if s.get('status') == 'used_for_crystal'])
            reserved = len([s for s in shards if s.get('status') == 'reserved'])
            
            print(f"📊 Total Shards: {total_shards}")
            print(f"🆕 Unprocessed: {unprocessed}")
            print(f"✅ Used for Crystals: {used_for_crystal}")
            print(f"⏳ Reserved: {reserved}")
        else:
            # NEW: Consistent error handling
            print(f"❌ Failed to get shard stats: {shards_response.error or 'Unknown error'}")
        
        print("\n" + "=" * 60)
        print("✅ Status check complete!")
        
    except Exception as e:
        print(f"❌ Error during status check: {str(e)}")


async def main():
    """Main function to run the status checker."""
    if len(sys.argv) != 2:
        print("Usage: python check_formation_status.py <user_id>")
        sys.exit(1)
    
    user_id = sys.argv[1]
    await check_formation_status(user_id)


if __name__ == "__main__":
    asyncio.run(main())
