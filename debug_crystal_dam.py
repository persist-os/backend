#!/usr/bin/env python3
"""
Debug script for Crystal Dam issues.
Run this to check the current state of the crystal dam.
"""

import asyncio
import sys
import os

# Add the project directory to Python path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from app.agents.persona_crystallization.crystal_dam.crystal_dam import debug_dam_status, clear_user_dam, force_process_user

async def main():
    print("=== CRYSTAL DAM DEBUG TOOL ===\n")
    
    # Get user ID
    user_id = input("Enter user ID (or press Enter to use 'QgGObyH4nmTmgTCCyJWKMNVOPH43'): ").strip()
    if not user_id:
        user_id = "QgGObyH4nmTmgTCCyJWKMNVOPH43"
    
    print(f"\nChecking dam status for user: {user_id}")
    
    # Check current status
    status = debug_dam_status(user_id)
    
    if status.get('error'):
        print(f"Error: {status['error']}")
        return
    
    # If dam has items, offer actions
    if status['dam_size'] > 0:
        print(f"\nDam has {status['dam_size']} items. What would you like to do?")
        print("1. Force process the dam")
        print("2. Clear the dam")
        print("3. Show system stats")
        print("4. Exit")
        
        choice = input("\nChoice (1-4): ").strip()
        
        if choice == "1":
            print("\nForcing dam processing...")
            try:
                result = await force_process_user(user_id)
                if result:
                    print("✅ Dam processed successfully!")
                    # Check status again
                    debug_dam_status(user_id)
                else:
                    print("❌ Dam was empty or couldn't be processed")
            except Exception as e:
                print(f"❌ Error processing dam: {e}")
                
        elif choice == "2":
            print("\nClearing dam...")
            try:
                cleared_count = clear_user_dam(user_id)
                print(f"✅ Cleared {cleared_count} items from dam")
            except Exception as e:
                print(f"❌ Error clearing dam: {e}")
                
        elif choice == "3":
            print("\nSystem stats:")
            debug_dam_status()  # No user_id = system stats
            
    else:
        print("✅ Dam is empty!")
        print("\nShowing system stats:")
        debug_dam_status()  # No user_id = system stats


if __name__ == "__main__":
    asyncio.run(main())
