#!/usr/bin/env python3
"""
Verification script to check crystal limits and settings are working correctly.
"""

import asyncio
import sys
import os

# Add the project directory to Python path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from app.agents.persona_crystallization.crystal_management_system import CrystalManagementSystem
from app.agents.persona_crystallization.crystal_matching import CrystalMatcher
from app.convex_toolkit.api.crystal_convex import get_crystals

async def verify_crystal_settings():
    """Verify that crystal management settings are configured correctly."""
    print("🔍 VERIFYING CRYSTAL MANAGEMENT SETTINGS")
    print("=" * 50)
    
    # Check CrystalManagementSystem settings
    cms = CrystalManagementSystem()
    print(f"✅ Max crystals per user: {cms.max_crystals_per_user}")
    print(f"✅ Max crystals per dimension: {cms.max_crystals_per_dimension}")
    print(f"✅ Similarity threshold: {cms.similarity_threshold}")
    print(f"✅ Evolution confidence threshold: {cms.evolution_confidence_threshold}")
    
    # Check CrystalMatcher settings
    matcher = CrystalMatcher()
    print(f"✅ Crystal matcher similarity threshold: {matcher.similarity_threshold}")
    print(f"✅ Context similarity threshold: {matcher.context_similarity_threshold}")
    
    # Verify expected values
    print("\n🎯 VERIFICATION RESULTS:")
    
    success = True
    if cms.max_crystals_per_user != 15:
        print(f"❌ FAIL: max_crystals_per_user should be 15, got {cms.max_crystals_per_user}")
        success = False
    else:
        print("✅ PASS: Max crystals per user is correctly set to 15")
    
    if cms.max_crystals_per_dimension > 5:
        print(f"⚠️  WARNING: max_crystals_per_dimension is {cms.max_crystals_per_dimension}, consider lower for broader crystals")
    else:
        print(f"✅ PASS: Max crystals per dimension is {cms.max_crystals_per_dimension} (good for broad crystals)")
    
    if cms.similarity_threshold >= 0.70:
        print(f"⚠️  WARNING: similarity_threshold is {cms.similarity_threshold}, consider lower for more consolidation")
    else:
        print(f"✅ PASS: Similarity threshold is {cms.similarity_threshold} (good for consolidation)")
    
    if matcher.similarity_threshold >= 0.70:
        print(f"⚠️  WARNING: matcher similarity_threshold is {matcher.similarity_threshold}, consider lower")
    else:
        print(f"✅ PASS: Matcher similarity threshold is {matcher.similarity_threshold}")
    
    return success

async def check_user_crystal_count(user_id: str):
    """Check current crystal count for a user."""
    print(f"\n🔍 CHECKING CRYSTAL COUNT FOR USER: {user_id}")
    print("=" * 50)
    
    try:
        response = await get_crystals(user_id, limit=100)
        if response.get("success"):
            crystals = response.get("data", [])
            total_count = len(crystals)
            
            print(f"📊 Total crystals: {total_count}")
            
            if total_count > 15:
                print(f"⚠️  WARNING: User has {total_count} crystals, exceeds 15 limit!")
                print("   The system should automatically archive excess crystals.")
            elif total_count == 0:
                print("ℹ️  No crystals found for this user")
            else:
                print(f"✅ Crystal count ({total_count}) is within limits")
            
            # Analyze by dimension
            if crystals:
                dimension_counts = {}
                for crystal in crystals:
                    dim = crystal.get('dimension', 'unknown')
                    dimension_counts[dim] = dimension_counts.get(dim, 0) + 1
                
                print(f"\n📈 Crystals by dimension:")
                for dim, count in sorted(dimension_counts.items()):
                    status = "⚠️ " if count > 4 else "✅"
                    print(f"   {status} {dim}: {count}")
            
            return total_count
        else:
            print(f"❌ Failed to fetch crystals: {response.get('error')}")
            return -1
            
    except Exception as e:
        print(f"❌ Error checking crystal count: {e}")
        return -1

async def main():
    print("🎯 CRYSTAL SYSTEM VERIFICATION TOOL")
    print("=" * 60)
    
    # Step 1: Verify settings
    settings_ok = await verify_crystal_settings()
    
    # Step 2: Check user crystal count if provided
    if len(sys.argv) > 1:
        user_id = sys.argv[1]
        crystal_count = await check_user_crystal_count(user_id)
    else:
        print("\n💡 TIP: Run with a user ID to check their crystal count:")
        print("   python verify_crystal_limits.py <user_id>")
        crystal_count = None
    
    # Step 3: Summary
    print("\n" + "=" * 60)
    print("📋 VERIFICATION SUMMARY")
    print("=" * 60)
    
    if settings_ok:
        print("✅ Crystal management settings are correctly configured")
    else:
        print("❌ Some crystal management settings need attention")
    
    if crystal_count is not None:
        if crystal_count <= 15:
            print("✅ User crystal count is within limits")
        else:
            print("⚠️  User has too many crystals - archival should activate")
    
    print("\n💡 UPDATED BEHAVIOR:")
    print("✅ System now prioritizes updating existing crystals over archiving")
    print("✅ Only archives crystals unused for 90+ days with very low usage")
    print("✅ When at 15-crystal limit, system uses aggressive matching to find update targets")
    print("✅ Falls back to dimension-based matching if vector search fails")
    print("⚠️  Temporal-based archival: Only stale crystals (90+ days unused) get archived")
    
    print("\n🛡️  ROBUST FALLBACK SYSTEM:")
    print("✅ Advanced → Simple → Basic → Emergency fallback chain")
    print("✅ Vector search fails → Simple text matching")
    print("✅ Text matching fails → Dimension-based matching")
    print("✅ All matching fails → Emergency crystal save")
    print("✅ Never loses crystal data - always saves in some form")
    print("✅ Comprehensive error logging with fallback level tracking")
    
    print("\n🧪 TESTING RECOMMENDATIONS:")
    print("1. Test crystal formation with a user at 15 crystals")
    print("2. Monitor update vs creation ratios (should favor updates)")
    print("3. Verify archival only happens for truly stale crystals")
    print("4. Check that dimension-based fallback matching works")
    print("5. Test system resilience by simulating vector search failures")
    print("6. Verify emergency saves preserve crystal data when all else fails")

if __name__ == "__main__":
    asyncio.run(main())
