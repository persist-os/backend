"""
Reset Context Enrichment MAB Arms

This script resets the MAB arms in Convex to use the new two-pronged search strategy
(vector search + shard search as separate operations).

Run this after updating the CONTEXT_STRATEGY_ARMS definitions to ensure all users
get the new arm configurations.
"""

import asyncio
import sys
from app.background_jobs.context_enrichment_mab import CONTEXT_STRATEGY_ARMS
from app.convex_toolkit.api.context_enrichment_convex import initialize_user_arms


async def reset_arms_for_user(user_id: str, agent_type: str = "chat"):
    """
    Reset MAB arms for a specific user.
    
    Args:
        user_id: User ID
        agent_type: Agent type ("chat", "widget", "discovery")
    """
    print(f"Resetting arms for user {user_id}, agent type: {agent_type}")
    
    try:
        # Import delete function
        from app.convex_toolkit.api.context_enrichment_convex import delete_user_arms
        
        # Delete existing arms first
        print(f"  Deleting existing arms...")
        delete_result = await delete_user_arms(user_id, agent_type)
        deleted_count = delete_result.get("deletedCount", 0)
        print(f"  Deleted {deleted_count} old arms")
        
        # Initialize with new arm definitions
        print(f"  Creating {len(CONTEXT_STRATEGY_ARMS)} new arms...")
        result = await initialize_user_arms(user_id, agent_type, CONTEXT_STRATEGY_ARMS)
        print(f"✅ Successfully reset arms for {user_id}")
        return True
    except Exception as e:
        print(f"❌ Failed to reset arms for {user_id}: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """
    Main function - reset arms for specific users or all users.
    """
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python reset_context_mab_arms.py <user_id>           # Reset for one user")
        print("  python reset_context_mab_arms.py <user_id> <agent>   # Reset for specific agent type")
        print("")
        print("Example:")
        print("  python reset_context_mab_arms.py QgGObyH4nmTmgTCCyJWKMNVOPH43")
        print("  python reset_context_mab_arms.py QgGObyH4nmTmgTCCyJWKMNVOPH43 chat")
        return
    
    user_id = sys.argv[1]
    agent_type = sys.argv[2] if len(sys.argv) > 2 else "chat"
    
    print(f"🔄 Resetting Context Enrichment MAB arms...")
    print(f"   User: {user_id}")
    print(f"   Agent Type: {agent_type}")
    print(f"   New Arms: {len(CONTEXT_STRATEGY_ARMS)}")
    print("")
    
    success = await reset_arms_for_user(user_id, agent_type)
    
    if success:
        print("")
        print("✅ Reset complete!")
        print("")
        print("New arm configurations:")
        for arm in CONTEXT_STRATEGY_ARMS:
            print(f"  • {arm['arm_id']}: {arm['arm_name']}")
            shard_limit = arm['params'].get('shard_params', {}).get('limit', 0)
            vector_limit = arm['params'].get('limit', 0)
            print(f"    Vector: {vector_limit} items, Shards: {shard_limit} items")
    else:
        print("")
        print("❌ Reset failed. Check the error above.")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
