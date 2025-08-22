#!/usr/bin/env python3
"""
Test script to debug save_subscription_to_db function
"""
import asyncio
import sys
import os

# Add the app directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

async def test_save_subscription():
    try:
        print("Testing import...")
        from app.convex_toolkit.api.stripe_convex import save_subscription_to_db
        print("✅ Import successful")
        
        print("Testing function call...")
        result = await save_subscription_to_db(
            user_id="test_user_123",
            stripe_subscription_id="sub_test123",
            stripe_customer_id="cus_test123",
            status="active",
            current_period_start=1755900194,
            current_period_end=1758578594,
            cancel_at_period_end=False,
            plan_id="monthly_free",
            interval="month",
            price_id="price_test123",
            included_requests=50,
            used_requests=0,
            subscription_item_id=None
        )
        print(f"✅ Function call successful: {result}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_save_subscription())
