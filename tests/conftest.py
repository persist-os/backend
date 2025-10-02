"""
Pytest configuration and comprehensive fixtures for crystal/shard system tests.

Provides:
- Session-level event loop
- Test user management
- Mock data factories
- Cleanup utilities
- Service availability checks
"""
import pytest
import asyncio
import sys
import os
import uuid
import time
from typing import Dict, List, Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.crystal_models import (
    CrystalShard, Crystal, CrystalShardAI,
    SourceType, ExtractionMethod, ShardStatus,
    ConfidenceLevel, LinguisticIntensity, EmotionalWeight, Specificity
)

# ==================== SESSION FIXTURES ====================

@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for the session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

# ==================== TEST USER FIXTURES ====================

@pytest.fixture
def test_user_id():
    """Generate unique test user ID for each test."""
    return f"test_user_{uuid.uuid4().hex[:8]}"

@pytest.fixture
def test_user_email(test_user_id):
    """Generate test user email."""
    return f"{test_user_id}@test.heycontent.ai"

@pytest.fixture
def test_formation_run_id():
    """Generate unique formation run ID."""
    return f"formation_run_{uuid.uuid4().hex[:8]}"

# ==================== SHARD FIXTURES ====================

@pytest.fixture
def mock_ai_shard():
    """Create a mock AI-generated shard."""
    return CrystalShardAI(
        exact_quote="I love solving complex programming challenges in the morning",
        what_it_reveals="Strong preference for challenging technical work during peak mental hours",
        why_significant="Indicates self-awareness of productivity patterns and cognitive optimization",
        situation_context="Discussion about work habits and optimal performance times",
        dimension="work_preferences",
        temporal_context="Morning hours, 6-9 AM",
        confidence_level=ConfidenceLevel.high,
        linguistic_intensity=LinguisticIntensity.strong,
        emotional_weight=EmotionalWeight.strong,
        specificity=Specificity.specific,
        connects_to=["productivity_patterns", "cognitive_awareness"],
        contradicts=[],
        reinforces=["self_optimization", "technical_engagement"]
    )

@pytest.fixture
def create_test_shard(test_user_id):
    """Factory function to create test shards."""
    def _create_shard(
        status: ShardStatus = ShardStatus.unprocessed,
        convex_id: Optional[str] = None,
        reserved_by: Optional[str] = None,
        used_in_crystal: Optional[str] = None,
        dimension: str = "test_dimension",
        quote: str = "Test quote"
    ) -> CrystalShard:
        """Create a test shard with customizable fields."""
        shard = CrystalShard(
            # AI fields
            exact_quote=quote,
            what_it_reveals=f"Test insight from {quote}",
            why_significant="Test significance",
            situation_context="Test context",
            dimension=dimension,
            temporal_context="Test temporal context",
            confidence_level=ConfidenceLevel.high,
            linguistic_intensity=LinguisticIntensity.moderate,
            emotional_weight=EmotionalWeight.mild,
            specificity=Specificity.specific,
            connects_to=["test_connection"],
            contradicts=[],
            reinforces=["test_reinforcement"],
            
            # Programmatic fields
            user_id=test_user_id,
            source_type=SourceType.conversation,
            extraction_method=ExtractionMethod.direct_quote,
            created_timestamp=int(time.time() * 1000),
            status=status,
            convex_id=convex_id or f"shard_{uuid.uuid4().hex[:8]}",
            source="test_conversation",
            source_ids=["test_source_1"]
        )
        
        # Set status-specific fields
        if status == ShardStatus.reserved and reserved_by:
            shard.reserved_by_formation = reserved_by
            shard.reserved_at = int(time.time() * 1000)
        
        if status == ShardStatus.used_for_crystal and used_in_crystal:
            shard.used_in_crystal_id = used_in_crystal
            shard.date_consumed = int(time.time() * 1000)
        
        return shard
    
    return _create_shard

@pytest.fixture
def create_test_shards(create_test_shard):
    """Factory to create multiple test shards."""
    def _create_shards(
        count: int = 5,
        status: ShardStatus = ShardStatus.unprocessed,
        **kwargs
    ) -> List[CrystalShard]:
        """Create multiple test shards."""
        return [
            create_test_shard(
                status=status,
                quote=f"Test quote {i}",
                dimension=f"dimension_{i % 3}",  # Vary dimensions
                **kwargs
            )
            for i in range(count)
        ]
    
    return _create_shards

# ==================== CRYSTAL FIXTURES ====================

@pytest.fixture
def create_test_crystal(test_user_id):
    """Factory function to create test crystals."""
    def _create_crystal(
        name: str = "Test Crystal",
        pattern_type: str = "insight",
        shard_ids: Optional[List[str]] = None,
        crystal_id: Optional[str] = None
    ) -> Crystal:
        """Create a test crystal."""
        now = int(time.time() * 1000)
        
        return Crystal(
            crystal_id=crystal_id or f"crystal_{uuid.uuid4().hex[:8]}",
            user_id=test_user_id,
            name=name,
            description=f"Test crystal: {name}",
            pattern_type=pattern_type,
            confidence_score=0.85,
            shardIds=shard_ids or [],
            tags=["test", pattern_type],
            createdAt=now,
            updatedAt=now,
            last_used=now,
            last_evolution=now,
            usage_count=1,
            observation_count=len(shard_ids) if shard_ids else 0,
            evolution_history=[{
                "timestamp": now,
                "change_type": "created",
                "description": "Test crystal creation",
                "triggering_shard_id": shard_ids[0] if shard_ids else "test_shard"
            }]
        )
    
    return _create_crystal

# ==================== LOCK MANAGER FIXTURES ====================

@pytest.fixture
def mock_lock_manager():
    """Create a mock distributed lock manager."""
    manager = MagicMock()
    manager.instance_id = "test_lock_manager"
    manager.max_timeout_seconds = 300
    manager.max_retries = 10
    
    # Mock successful lock acquisition
    async def mock_acquire_lock(resource_key, timeout_seconds=60, owner_id=None):
        from app.agents.shared_services.distributed_lock_manager import LockInfo, LockStatus
        return LockInfo(
            lock_id=f"{resource_key}:test_lock",
            resource_key=resource_key,
            owner_id=owner_id or "test_owner",
            acquired_at=time.time(),
            expires_at=time.time() + timeout_seconds,
            timeout_seconds=timeout_seconds,
            status=LockStatus.ACQUIRED
        )
    
    async def mock_release_lock(lock_info):
        return True
    
    manager.acquire_lock = AsyncMock(side_effect=mock_acquire_lock)
    manager.release_lock = AsyncMock(side_effect=mock_release_lock)
    
    return manager

@pytest.fixture
def mock_lock_context(mock_lock_manager):
    """Create a mock lock context manager."""
    from contextlib import asynccontextmanager
    
    @asynccontextmanager
    async def mock_timed_lock(resource_key, timeout_seconds=60, owner_id=None, operation_name=None):
        lock_info = await mock_lock_manager.acquire_lock(resource_key, timeout_seconds, owner_id)
        try:
            yield lock_info
        finally:
            await mock_lock_manager.release_lock(lock_info)
    
    mock_lock_manager.timed_lock = mock_timed_lock
    return mock_lock_manager

# ==================== CONVEX API MOCKS ====================

@pytest.fixture
def mock_convex_api():
    """Mock Convex API responses."""
    mocks = MagicMock()
    
    # Success response helper
    def success_response(data, message="Success"):
        return {
            "success": True,
            "data": data,
            "message": message
        }
    
    # Error response helper
    def error_response(error, message="Error"):
        return {
            "success": False,
            "error": error,
            "message": message
        }
    
    mocks.success_response = success_response
    mocks.error_response = error_response
    
    # Mock reserve_shards
    async def mock_reserve_shards(shard_ids, formation_run_id):
        return success_response({
            "reservedCount": len(shard_ids),
            "alreadyReservedCount": 0,
            "errors": []
        })
    
    # Mock release_reserved_shards
    async def mock_release_shards(shard_ids, formation_run_id):
        return success_response({
            "releasedCount": len(shard_ids),
            "alreadyConsumedCount": 0,
            "errors": []
        })
    
    # Mock mark_shards_as_consumed
    async def mock_consume_shards(shard_ids, crystal_id):
        return success_response({
            "markedCount": len(shard_ids),
            "failedCount": 0,
            "errors": []
        })
    
    mocks.reserve_shards = AsyncMock(side_effect=mock_reserve_shards)
    mocks.release_reserved_shards = AsyncMock(side_effect=mock_release_shards)
    mocks.mark_shards_as_consumed = AsyncMock(side_effect=mock_consume_shards)
    
    return mocks

# ==================== CLEANUP FIXTURES ====================

@pytest.fixture
def cleanup_tracker():
    """Track resources to cleanup after test."""
    resources = {
        "shard_ids": [],
        "crystal_ids": [],
        "formation_run_ids": [],
        "user_ids": []
    }
    
    yield resources
    
    # Cleanup would happen here if we had real Convex connection
    # For now, just log what would be cleaned up
    import logging
    logger = logging.getLogger(__name__)
    
    if any(resources.values()):
        logger.info(f"Test cleanup: {sum(len(v) for v in resources.values())} resources tracked")

@pytest.fixture(autouse=True)
async def cleanup_after_test():
    """Automatic cleanup after each test."""
    yield
    # Cleanup code runs after test
    await asyncio.sleep(0)  # Allow any pending tasks to complete

# ==================== SERVICE AVAILABILITY ====================

@pytest.fixture
def check_redis_available():
    """Check if Redis is available for tests."""
    def _check():
        try:
            from app.rate_limiter.redis_client import get_redis_client
            # Try to get a client - if it fails, Redis is not available
            return True
        except Exception:
            return False
    return _check

@pytest.fixture
def skip_if_no_redis(check_redis_available):
    """Skip test if Redis is not available."""
    if not check_redis_available():
        pytest.skip("Redis not available - skipping test requiring Redis")

# ==================== ASSERTION HELPERS ====================

@pytest.fixture
def assert_shard_status():
    """Helper to assert shard status with detailed error messages."""
    def _assert(shard: CrystalShard, expected_status: ShardStatus, message: str = ""):
        assert shard.status == expected_status, (
            f"{message}\n"
            f"Expected status: {expected_status}\n"
            f"Actual status: {shard.status}\n"
            f"Shard ID: {shard.convex_id}"
        )
    return _assert

@pytest.fixture
def assert_shard_reserved():
    """Helper to assert shard is properly reserved."""
    def _assert(shard: CrystalShard, formation_run_id: str):
        assert shard.status == ShardStatus.reserved, f"Shard not reserved: {shard.status}"
        assert shard.reserved_by_formation == formation_run_id, (
            f"Shard reserved by wrong formation: {shard.reserved_by_formation}"
        )
        assert shard.reserved_at is not None, "Shard missing reserved_at timestamp"
    return _assert

@pytest.fixture
def assert_shard_consumed():
    """Helper to assert shard is properly consumed."""
    def _assert(shard: CrystalShard, crystal_id: str):
        assert shard.status == ShardStatus.used_for_crystal, f"Shard not consumed: {shard.status}"
        assert shard.used_in_crystal_id == crystal_id, (
            f"Shard consumed by wrong crystal: {shard.used_in_crystal_id}"
        )
        assert shard.date_consumed is not None, "Shard missing date_consumed timestamp"
    return _assert

# ==================== TIMING HELPERS ====================

@pytest.fixture
def wait_for_condition():
    """Helper to wait for a condition to become true."""
    async def _wait(
        condition_func,
        timeout_seconds: float = 5.0,
        check_interval: float = 0.1,
        error_message: str = "Condition not met within timeout"
    ):
        """Wait for condition to become true."""
        start_time = time.time()
        while time.time() - start_time < timeout_seconds:
            if await condition_func() if asyncio.iscoroutinefunction(condition_func) else condition_func():
                return True
            await asyncio.sleep(check_interval)
        
        raise TimeoutError(error_message)
    
    return _wait

# ==================== PERFORMANCE MONITORING ====================

@pytest.fixture
def performance_timer():
    """Helper to measure test performance."""
    class Timer:
        def __init__(self):
            self.start_time = None
            self.end_time = None
            self.duration = None
        
        def __enter__(self):
            self.start_time = time.time()
            return self
        
        def __exit__(self, *args):
            self.end_time = time.time()
            self.duration = self.end_time - self.start_time
        
        def get_duration(self):
            return self.duration
    
    return Timer
