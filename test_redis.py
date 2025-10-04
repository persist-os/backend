import asyncio
import sys
from app.rate_limiter.redis_client import get_redis_client

async def test_connection():
    print("🔍 Testing Redis connection...")
    try:
        client = await get_redis_client()
        if client:
            await client.ping()
            print("✅ Redis connection successful!")
            
            # Test basic operations
            await client.set("test_key", "hello_redis")
            value = await client.get("test_key")
            print(f"✅ Write/Read test: {value.decode() if value else 'None'}")
            await client.delete("test_key")
            
            # Test stream operations (for job queue)
            test_stream = "test:stream"
            msg_id = await client.xadd(test_stream, {"data": "test"})
            print(f"✅ Stream test: Message ID {msg_id}")
            await client.delete(test_stream)
            
            print("\n🎉 All Redis tests passed!")
            return True
        else:
            print("❌ Redis client is None - check configuration")
            return False
    except Exception as e:
        print(f"❌ Redis connection failed: {e}")
        return False

if __name__ == "__main__":
    result = asyncio.run(test_connection())
    sys.exit(0 if result else 1)
