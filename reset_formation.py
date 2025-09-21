#!/usr/bin/env python3
"""
Quick script to reset stuck crystal formations for debugging.
"""

import asyncio
import sys
from app.convex_toolkit.api.crystal_convex import call_convex_api

async def reset_formations(user_id: str):
    """Reset all running formations for a user."""
    try:
        print(f"🔄 Resetting formations for user: {user_id}")
        
        response = await call_convex_api(
            "api/formation/mutate",
            method="POST",
            args={
                "operation": "force_reset",
                "userId": user_id,
                "reason": "Debug script reset - clearing stuck formations"
            }
        )
        
        if response.get("success"):
            data = response.get("data", {})
            reset_count = data.get("resetCount", 0)
            message = data.get("message", "Reset completed")
            print(f"✅ {message}")
            print(f"📊 Reset {reset_count} formations")
        else:
            error = response.get("error", "Unknown error")
            print(f"❌ Failed to reset formations: {error}")
            
    except Exception as e:
        print(f"❌ Error resetting formations: {str(e)}")

async def main():
    if len(sys.argv) != 2:
        print("Usage: python reset_formation.py <user_id>")
        print("Example: python reset_formation.py mZm2NGdLtLSeeFqdWgxKfUuruVi2")
        sys.exit(1)
    
    user_id = sys.argv[1]
    await reset_formations(user_id)

if __name__ == "__main__":
    asyncio.run(main())
