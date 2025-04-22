#!/usr/bin/env python
"""
Simple script to test Redis connection
"""
import asyncio
import os
from dotenv import load_dotenv
import redis.asyncio as redis

async def test_redis_connection():
    # Load environment variables
    load_dotenv()
    
    # Get Redis connection details
    redis_host = os.getenv("REDIS_HOST")
    redis_port = int(os.getenv("REDIS_PORT", "6379"))
    
    print(f"Redis Host: {redis_host}")
    print(f"Redis Port: {redis_port}")
    
    if not redis_host:
        print("❌ Error: REDIS_HOST environment variable not set")
        return
    
    try:
        # Connect to Redis
        print(f"Connecting to Redis at {redis_host}:{redis_port}...")
        client = redis.Redis(
            host=redis_host,
            port=redis_port,
            socket_timeout=5,
            socket_connect_timeout=5,
            decode_responses=True
        )
        
        # Test connection with ping
        result = await client.ping()
        if result:
            print(f"✅ Successfully connected to Redis! (Ping response: {result})")
            
            # Try a simple set/get operation
            test_key = "connection_test"
            test_value = "success"
            
            print(f"Setting {test_key}={test_value}")
            await client.set(test_key, test_value)
            
            print(f"Getting {test_key}")
            retrieved = await client.get(test_key)
            
            print(f"Retrieved value: {retrieved}")
            
            if retrieved == test_value:
                print("✅ Redis operations working correctly!")
            else:
                print(f"❌ Value mismatch: expected '{test_value}', got '{retrieved}'")
                
            # Clean up
            await client.delete(test_key)
            print("Test key deleted")
        else:
            print("❌ Failed to ping Redis server")
    except Exception as e:
        print(f"❌ Redis connection error: {str(e)}")
        print("\nPossible causes:")
        print("  1. Redis server is not running")
        print("  2. Redis server is not accessible from your network")
        print("  3. Firewall is blocking the connection")
        print("  4. Incorrect host/port in environment variables")
    finally:
        # Close connection if it exists
        if 'client' in locals():
            await client.close()
            print("Redis connection closed")

if __name__ == "__main__":
    asyncio.run(test_redis_connection())
