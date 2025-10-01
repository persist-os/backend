#!/usr/bin/env python3
"""
Quick Intelligence System Test

Simple standalone script to verify Crystal Intelligence System is working.
No pytest required - just run it directly.

Usage:
    python tests/quick_intelligence_test.py

Requirements:
    - Convex dev server running (port 3210)
    - Backend FastAPI running (port 8000)
"""

import asyncio
import httpx
import time
import sys
from typing import Dict, Any

# Service URLs
import os
CONVEX_URL = "https://combative-lark-727.convex.cloud"
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

# Colors for output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'


def print_step(emoji: str, message: str):
    """Print colored step message."""
    print(f"{BLUE}{emoji} {message}{RESET}")


def print_success(message: str):
    """Print success message."""
    print(f"{GREEN}✅ {message}{RESET}")


def print_error(message: str):
    """Print error message."""
    print(f"{RED}❌ {message}{RESET}")


def print_info(message: str):
    """Print info message."""
    print(f"{YELLOW}ℹ️  {message}{RESET}")


async def check_services():
    """Check if required services are running."""
    print_step("🔍", "Checking services...")
    
    async with httpx.AsyncClient(timeout=5.0) as client:
        # Check Convex
        try:
            response = await client.get(f"{CONVEX_URL}")
            print_success(f"Convex running at {CONVEX_URL}")
        except Exception as e:
            print_error(f"Convex not reachable at {CONVEX_URL}")
            print_info("Start with: cd heycontent-web && npx convex dev")
            return False
        
        # Check Backend
        try:
            response = await client.get(f"{BACKEND_URL}/docs")
            print_success(f"Backend running at {BACKEND_URL}")
        except Exception as e:
            print_error(f"Backend not reachable at {BACKEND_URL}")
            print_info("Start with: cd backend-new && uvicorn app.main:app --reload")
            return False
    
    return True


async def test_trigger_endpoint():
    """Test 1: Trigger endpoint."""
    print_step("🎯", "Testing trigger endpoint...")
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{CONVEX_URL}/api/crystal_intelligence/trigger",
            json={
                "userId": "quick_test_user",
                "event_type": "chat"
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success"):
                print_success("Trigger endpoint working")
                return True
            else:
                print_error(f"Trigger failed: {data.get('message')}")
                return False
        else:
            print_error(f"Trigger returned {response.status_code}")
            return False


async def test_config_endpoint():
    """Test 2: Config endpoint."""
    print_step("⚙️ ", "Testing config endpoint...")
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{CONVEX_URL}/api/crystal_intelligence/config",
            json={"userId": "quick_test_user"}
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success"):
                config = data.get("data", {})
                print_success("Config endpoint working")
                print_info(f"  Thresholds: chat={config.get('triggers', {}).get('chat_messages', '?')}, "
                          f"notes={config.get('triggers', {}).get('smart_notes', '?')}")
                return True
            else:
                print_error("Config fetch failed")
                return False
        else:
            print_error(f"Config returned {response.status_code}")
            return False


async def test_analyzer_endpoint():
    """Test 3: Analyzer endpoint."""
    print_step("🧠", "Testing analyzer endpoint...")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{BACKEND_URL}/api/v1/crystal_intelligence/analyze",
            json={
                "userId": "quick_test_user",
                "jobId": "quick_test_job",
                "jobType": "quick_update",
                "scope": {"analyze_all": True, "analysis_depth": "quick"},
                "analysisDepth": "quick"
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success"):
                results = data.get("data", {})
                print_success("Analyzer endpoint working")
                print_info(f"  Analyzed: {results.get('crystals_analyzed', 0)} crystals")
                return True
            else:
                print_error(f"Analysis failed: {data.get('error')}")
                return False
        else:
            print_error(f"Analyzer returned {response.status_code}: {response.text}")
            return False


async def test_full_flow():
    """Test 4: Full flow (create user, trigger activity, verify)."""
    print_step("🔄", "Testing full flow...")
    
    test_user = f"flow_test_user_{int(time.time())}"
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        # Create user
        print_info("  Creating test user...")
        response = await client.post(
            f"{CONVEX_URL}/api/users/create",
            json={
                "name": "Flow Test User",
                "email": f"{test_user}@test.com",
                "userId": test_user,
                "username": "flow_test"
            }
        )
        
        if response.status_code != 200:
            print_error("Failed to create user")
            return False
        
        print_success("  User created")
        
        # Trigger activity
        print_info("  Triggering 5 activities...")
        for i in range(5):
            await client.post(
                f"{CONVEX_URL}/api/crystal_intelligence/trigger",
                json={"userId": test_user, "event_type": "chat"}
            )
            await asyncio.sleep(0.1)
        
        print_success("  Activities triggered")
        
        # Check config exists
        print_info("  Verifying config...")
        response = await client.post(
            f"{CONVEX_URL}/api/crystal_intelligence/config",
            json={"userId": test_user}
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success") and data.get("data"):
                print_success("Full flow working")
                return True
        
        print_error("Config not found for new user")
        return False


async def main():
    """Run all tests."""
    print("\n" + "="*70)
    print(f"{BLUE}🧪 CRYSTAL INTELLIGENCE SYSTEM - QUICK TEST{RESET}")
    print("="*70 + "\n")
    
    # Check services
    if not await check_services():
        print_error("\nServices not running. Please start Convex and Backend first.")
        return 1
    
    print()
    
    # Run tests
    tests = [
        ("Trigger Endpoint", test_trigger_endpoint),
        ("Config Endpoint", test_config_endpoint),
        ("Analyzer Endpoint", test_analyzer_endpoint),
        ("Full Flow", test_full_flow),
    ]
    
    results = []
    for test_name, test_func in tests:
        try:
            result = await test_func()
            results.append((test_name, result))
        except Exception as e:
            print_error(f"Test '{test_name}' crashed: {str(e)}")
            results.append((test_name, False))
        print()
    
    # Summary
    print("="*70)
    print(f"{BLUE}📊 TEST SUMMARY{RESET}")
    print("="*70 + "\n")
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = f"{GREEN}✅ PASS{RESET}" if result else f"{RED}❌ FAIL{RESET}"
        print(f"  {status}  {test_name}")
    
    print()
    print(f"Results: {passed}/{total} tests passed")
    
    if passed == total:
        print(f"\n{GREEN}🎉 All tests passed! Crystal Intelligence System is working!{RESET}\n")
        return 0
    else:
        print(f"\n{RED}⚠️  Some tests failed. Check the output above for details.{RESET}\n")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
