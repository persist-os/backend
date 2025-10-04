"""Test the job queue system"""
import asyncio
from app.background_jobs.job_triggers import trigger_shard_extraction

async def test():
    print("🧪 Testing job queue...")
    
    try:
        job_id = await trigger_shard_extraction(
            user_id="test_user_123",
            batch_content=["Test content 1", "Test content 2"]
        )
        print(f"✅ Job enqueued: {job_id}")
        print("\n💡 Check Redis for the job:")
        print("   redis-cli XREAD COUNT 1 STREAMS crystal:jobs:queue 0")
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    asyncio.run(test())
