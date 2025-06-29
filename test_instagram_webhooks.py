#!/usr/bin/env python3
"""
Test script for Instagram webhooks implementation.
Run this after setting up webhooks in Meta App Dashboard.
"""

import asyncio
import httpx
import json
import os
import time
from typing import Dict, Any

# Your backend URL
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

async def test_webhook_verification():
    """Test the webhook verification endpoint."""
    print("🔍 Testing webhook verification...")
    
    async with httpx.AsyncClient() as client:
        # Test with correct token
        response = await client.get(
            f"{BACKEND_URL}/instagram/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "your_verify_token_here",  # Should match your env var
                "hub.challenge": "test_challenge_123"
            }
        )
        
        if response.status_code == 200 and response.text == "test_challenge_123":
            print("✅ Webhook verification successful")
        else:
            print(f"❌ Webhook verification failed: {response.status_code} - {response.text}")
        
        # Test with wrong token
        response = await client.get(
            f"{BACKEND_URL}/instagram/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "wrong_token",
                "hub.challenge": "test_challenge_123"
            }
        )
        
        if response.status_code == 403:
            print("✅ Webhook verification correctly rejects wrong token")
        else:
            print(f"❌ Webhook verification should reject wrong token: {response.status_code}")

async def test_webhook_subscription(api_key: str):
    """Test webhook subscription endpoints."""
    print("🔗 Testing webhook subscription...")
    
    headers = {"Authorization": f"Bearer {api_key}"}
    
    async with httpx.AsyncClient() as client:
        # Test subscribing to webhooks
        response = await client.post(
            f"{BACKEND_URL}/api/v1/instagram/webhook/subscribe",
            headers=headers,
            json=["comments", "messages"]
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Webhook subscription successful: {result}")
        else:
            print(f"❌ Webhook subscription failed: {response.status_code} - {response.text}")
        
        # Test getting webhook status
        response = await client.get(
            f"{BACKEND_URL}/api/v1/instagram/webhook/status",
            headers=headers
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Webhook status retrieved: {json.dumps(result, indent=2)}")
        else:
            print(f"❌ Webhook status failed: {response.status_code} - {response.text}")

async def simulate_webhook_event():
    """Simulate a webhook event for testing."""
    print("📨 Simulating webhook event...")
    
    # Sample webhook payload
    webhook_payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "your_instagram_account_id",
                "time": 1234567890,
                "changes": [
                    {
                        "field": "comments",
                        "value": {
                            "media_id": "test_media_id",
                            "comment_id": "test_comment_id",
                            "text": "This is a test comment!",
                            "from": {
                                "id": "test_user_id",
                                "username": "test_user"
                            }
                        }
                    }
                ]
            }
        ]
    }
    
    # Note: This would normally require proper signature
    # For testing, you might want to temporarily disable signature verification
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BACKEND_URL}/instagram/webhook",
            json=webhook_payload,
            headers={
                "X-Hub-Signature-256": "sha256=test_signature"  # This would fail signature verification
            }
        )
        
        print(f"Webhook simulation response: {response.status_code} - {response.text}")

async def test_story_insights_webhook():
    """Test story insights webhook processing."""
    print("📊 Testing story insights webhook...")
    
    # Sample story insights webhook payload
    story_insights_payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "instagram_account_id_123",
                "time": int(time.time()),
                "changes": [
                    {
                        "field": "story_insights",
                        "value": {
                            "media_id": "story_media_id_456",
                            "impressions": 1250,
                            "reach": 1100,
                            "replies": 8,
                            "taps_forward": 75,
                            "taps_back": 12,
                            "exits": 35,
                            "profile_visits": 15,
                            "website_clicks": 3,
                            "follows": 2,
                            "shares": 5,
                            "saves": 1
                        }
                    }
                ]
            }
        ]
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BACKEND_URL}/instagram/webhook",
            json=story_insights_payload,
            headers={"X-Hub-Signature-256": "sha256=test_signature"}  # In real use, generate proper signature
        )
        
        print(f"   Status: {response.status_code}")
        print(f"   Response: {response.text}")
        
        if response.status_code == 200:
            print("   ✅ Story insights webhook processed successfully!")
        else:
            print("   ❌ Story insights webhook failed")

async def test_comment_webhook():
    """Test comment webhook processing."""
    print("💬 Testing comment webhook...")
    
    # Sample comment webhook payload
    comment_payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "instagram_account_id_123",
                "time": int(time.time()),
                "changes": [
                    {
                        "field": "comments",
                        "value": {
                            "media_id": "post_media_id_789",
                            "comment_id": "comment_id_101112",
                            "text": "Great post! Love the content 🔥",
                            "from": {
                                "id": "commenter_user_id_131415",
                                "username": "happy_follower"
                            }
                        }
                    }
                ]
            }
        ]
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BACKEND_URL}/instagram/webhook",
            json=comment_payload,
            headers={"X-Hub-Signature-256": "sha256=test_signature"}  # In real use, generate proper signature
        )
        
        print(f"   Status: {response.status_code}")
        print(f"   Response: {response.text}")
        
        if response.status_code == 200:
            print("   ✅ Comment webhook processed successfully!")
        else:
            print("   ❌ Comment webhook failed")

async def test_webhook_subscription():
    """Test webhook subscription management."""
    print("🔗 Testing webhook subscription...")
    
    # Test subscribing to webhooks (requires authentication)
    subscription_payload = [
        "comments",
        "story_insights",
        "messages"
    ]
    
    async with httpx.AsyncClient() as client:
        # This would require authentication in real use
        response = await client.post(
            f"{BACKEND_URL}/api/v1/instagram/webhook/subscribe",
            json=subscription_payload,
            headers={"Authorization": "Bearer YOUR_ACCESS_TOKEN"}  # Replace with real token
        )
        
        print(f"   Status: {response.status_code}")
        if response.status_code == 200:
            print("   ✅ Webhook subscription successful!")
            print(f"   Response: {response.json()}")
        else:
            print("   ❌ Webhook subscription failed (expected without auth)")
            print(f"   Response: {response.text}")

async def test_engagement_summary():
    """Test engagement summary endpoint."""
    print("📈 Testing engagement summary...")
    
    async with httpx.AsyncClient() as client:
        # This would require authentication in real use
        response = await client.get(
            f"{BACKEND_URL}/api/v1/instagram/webhook/engagement-summary?days=7",
            headers={"Authorization": "Bearer YOUR_ACCESS_TOKEN"}  # Replace with real token
        )
        
        print(f"   Status: {response.status_code}")
        if response.status_code == 200:
            print("   ✅ Engagement summary retrieved!")
            data = response.json()
            print(f"   Comments: {data.get('data', {}).get('totalComments', 0)}")
            print(f"   Stories: {data.get('data', {}).get('totalStories', 0)}")
            print(f"   Story Impressions: {data.get('data', {}).get('totalStoryImpressions', 0)}")
        else:
            print("   ❌ Engagement summary failed (expected without auth)")

async def test_story_insights_endpoint():
    """Test story insights endpoint."""
    print("📊 Testing story insights endpoint...")
    
    async with httpx.AsyncClient() as client:
        # This would require authentication in real use
        response = await client.get(
            f"{BACKEND_URL}/api/v1/instagram/story-insights?limit=10",
            headers={"Authorization": "Bearer YOUR_ACCESS_TOKEN"}  # Replace with real token
        )
        
        print(f"   Status: {response.status_code}")
        if response.status_code == 200:
            print("   ✅ Story insights retrieved!")
            data = response.json()
            insights = data.get('data', [])
            print(f"   Retrieved {len(insights)} story insights")
        else:
            print("   ❌ Story insights failed (expected without auth)")

async def main():
    """Run all webhook tests."""
    print("🚀 Starting Instagram Webhook Tests...")
    print("=" * 50)
    
    await test_webhook_verification()
    print()
    
    await test_story_insights_webhook()
    print()
    
    await test_comment_webhook()
    print()
    
    await test_webhook_subscription()
    print()
    
    await test_engagement_summary()
    print()
    
    await test_story_insights_endpoint()
    print()
    
    print("=" * 50)
    print("🏁 Webhook tests completed!")
    print()
    print("📋 Next Steps:")
    print("1. Set up webhooks in Meta App Dashboard")
    print("2. Subscribe to: comments, story_insights, messages")
    print("3. Test with real Instagram account")
    print("4. Monitor webhook events in your dashboard")
    print("5. Check story insights and engagement summaries")

if __name__ == "__main__":
    asyncio.run(main()) 