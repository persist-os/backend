#!/usr/bin/env python3
"""
Crystal Formation Status Checker

This script helps you understand and manage your crystal formation system.
Run this to see what's happening with your formations.
"""

import asyncio
import sys
import os
from datetime import datetime

# Add the app directory to the path
sys.path.append(os.path.join(os.path.dirname(__file__), 'app'))

from app.convex_toolkit.api.formation_convex import query_formation_data
from app.agents.persona_crystallization.formation_orchestrator import formation_orchestrator

async def check_formation_status(user_id: str):
    """Check the current formation status for a user."""
    
    print(f"🔍 Checking formation status for user: {user_id}")
    print("=" * 60)
    
    try:
        # Check formation eligibility
        print("\n1. FORMATION ELIGIBILITY CHECK")
        print("-" * 30)
        
        eligibility_response = await query_formation_data(
            user_id=user_id,
            operation="check_eligibility",
            minShards=12,
            minDaysSinceLastRun=0.25
        )
        
        if eligibility_response.get("success"):
            eligibility_data = eligibility_response.get("data", {})
            print(f"✅ Eligible: {eligibility_data.get('eligible', False)}")
            print(f"📊 Shard Count: {eligibility_data.get('shardCount', 0)}")
            print(f"⏰ Days Since Last Run: {eligibility_data.get('daysSinceLastRun', 'N/A')}")
            print(f"🏃 Has Running Formation: {eligibility_data.get('hasRunningFormation', False)}")
            
            if not eligibility_data.get('eligible', False):
                reasons = eligibility_data.get('reasons', {})
                print(f"❌ Reasons: {reasons}")
        else:
            print(f"❌ Failed to check eligibility: {eligibility_response.get('error', 'Unknown error')}")
        
        # Check recent formation runs
        print("\n2. RECENT FORMATION RUNS")
        print("-" * 30)
        
        runs_response = await query_formation_data(
            user_id=user_id,
            operation="get_recent_runs",
            limit=5
        )
        
        if runs_response.get("success"):
            runs = runs_response.get("data", [])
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
            print(f"❌ Failed to get recent runs: {runs_response.get('error', 'Unknown error')}")
        
        # Check shard status
        print("\n3. SHARD STATUS")
        print("-" * 30)
        
        shards_response = await query_formation_data(
            user_id=user_id,
            operation="get_shard_stats"
        )
        
        if shards_response.get("success"):
            shard_stats = shards_response.get("data", {})
            print(f"📊 Total Shards: {shard_stats.get('total', 0)}")
            print(f"🆕 Unprocessed: {shard_stats.get('unprocessed', 0)}")
            print(f"✅ Used for Crystals: {shard_stats.get('used_for_crystal', 0)}")
            print(f"⏳ Reserved: {shard_stats.get('reserved', 0)}")
        else:
            print(f"❌ Failed to get shard stats: {shards_response.get('error', 'Unknown error')}")
        
        print("\n" + "=" * 60)
        print("✅ Status check complete!")
        
    except Exception as e:
        print(f"❌ Error during status check: {str(e)}")
        import traceback
        traceback.print_exc()

async def main():
    """Main function."""
    if len(sys.argv) != 2:
        print("Usage: python check_formation_status.py <user_id>")
        print("Example: python check_formation_status.py j97ccja7xdmwnjjktj5k1rnwah7bsz4e")
        sys.exit(1)
    
    user_id = sys.argv[1]
    await check_formation_status(user_id)

if __name__ == "__main__":
    asyncio.run(main())
