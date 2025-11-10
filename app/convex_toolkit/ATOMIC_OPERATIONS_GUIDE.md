# Convex Toolkit Atomic Operations Guide

## Overview

The Convex Toolkit now includes **distributed locking** and **idempotency support** to prevent race conditions and duplicate operations across multiple backend instances.

## Features

### 1. **Distributed Locks**
- Prevents concurrent execution of critical sections
- Redis-backed with automatic fallback
- Automatic lock release (even on exceptions)
- Configurable timeouts

### 2. **Idempotency Keys**
- Prevents duplicate operations from retries
- 24-hour result caching by default
- Automatic key generation
- Redis-backed with graceful fallback

### 3. **Combined Atomic Operations**
- Lock + idempotency in single call
- Best for critical operations (payments, balances, etc.)

## Architecture

```
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│   Client    │  HTTP   │   Backend    │  Redis  │    Lock     │
│  (retry)    │ ──────> │  (instance)  │ <─────> │  Storage    │
└─────────────┘         └──────────────┘         └─────────────┘
      │                        │
      │                        ├─> Check idempotency key
      │                        ├─> Acquire distributed lock
      │                        ├─> Execute operation
      │                        ├─> Store result
      │                        └─> Release lock
      │
      └─> Retry (gets cached result)
```

## Usage Examples

### Basic Distributed Lock

```python
from app.convex_toolkit.core import ConvexToolkit

toolkit = ConvexToolkit()

# Protect critical section with distributed lock
async with toolkit.distributed_lock(f"user:{user_id}"):
    # Only one instance executes this at a time
    user = await get_user_by_id(user_id)
    user['balance'] += amount
    await update_user(user_id, balance=user['balance'])
```

### Idempotent Operations

```python
# Prevent duplicate operations from retries
result = await toolkit.call_with_idempotency(
    operation=lambda: create_payment(user_id, amount),
    idempotency_key=f"payment_{user_id}_{transaction_id}",
    ttl_seconds=86400  # 24 hours
)
```

### Combined Atomic Operations

```python
# Best for critical operations - combines lock + idempotency
result = await toolkit.call_with_lock_and_idempotency(
    operation=lambda: update_user_balance(user_id, amount),
    resource_key=f"user:{user_id}:balance",
    idempotency_key=f"balance_update_{user_id}_{request_id}",
    lock_timeout=30,      # Lock expires after 30 seconds
    cache_ttl=86400       # Result cached for 24 hours
)
```

## Real-World Examples

### Example 1: Crystal Formation (Long-Running AI Job)

```python
from app.convex_toolkit.api.crystal_convex import mutate_crystal

async def process_crystal_formation(user_id: str, crystal_data: dict):
    """
    Process crystal formation with distributed lock.
    Prevents multiple instances from processing same user's crystals.
    """
    toolkit = ConvexToolkit()
    
    # Use longer timeout for AI operations (5 minutes)
    async with toolkit.distributed_lock(
        resource_key=f"crystal_formation:{user_id}",
        timeout_seconds=300
    ):
        # Long-running AI processing
        result = await mutate_crystal(
            operation="create",
            data=crystal_data,
            user_id=user_id
        )
        
        return result
```

### Example 2: User Balance Updates (Financial Operation)

```python
from app.convex_toolkit.api.user_convex import update_user

async def charge_user_credits(user_id: str, credits: int, transaction_id: str):
    """
    Charge user credits with atomicity guarantees.
    Prevents duplicate charges and race conditions.
    """
    toolkit = ConvexToolkit()
    
    async def _charge_operation():
        # Get current balance (within lock)
        user = await get_user_by_id(user_id)
        new_balance = user['credits'] - credits
        
        if new_balance < 0:
            raise ValueError("Insufficient credits")
        
        # Update balance
        return await update_user(user_id, credits=new_balance)
    
    # Combine lock + idempotency for financial operation
    result = await toolkit.call_with_lock_and_idempotency(
        operation=_charge_operation,
        resource_key=f"user:{user_id}:credits",
        idempotency_key=f"charge_{transaction_id}",
        lock_timeout=10,   # Short timeout for balance updates
        cache_ttl=86400    # Cache for 24 hours (prevent duplicate charges)
    )
    
    return result
```

### Example 3: Shard Extraction (Background Job)

```python
async def extract_shards_with_lock(user_id: str, content_ids: list):
    """
    Extract shards with distributed lock to prevent concurrent extraction.
    """
    toolkit = ConvexToolkit()
    
    # Generate idempotency key from content hash
    content_hash = hashlib.sha256(
        json.dumps(sorted(content_ids)).encode()
    ).hexdigest()[:16]
    
    result = await toolkit.call_with_lock_and_idempotency(
        operation=lambda: trigger_shard_extraction(user_id, content_ids),
        resource_key=f"shard_extraction:{user_id}",
        idempotency_key=f"extract_{user_id}_{content_hash}",
        lock_timeout=600,  # 10 minutes for extraction
        cache_ttl=3600     # 1 hour cache
    )
    
    return result
```

### Example 4: API Route Integration

```python
from fastapi import APIRouter, HTTPException

router = APIRouter()

@router.post("/user/{user_id}/purchase")
async def purchase_subscription(user_id: str, plan_id: str, request_id: str):
    """
    Purchase subscription with atomic guarantees.
    """
    toolkit = ConvexToolkit()
    
    try:
        async def _purchase_operation():
            # Create subscription in Stripe
            subscription = await create_stripe_subscription(user_id, plan_id)
            
            # Update user in Convex
            await update_user(
                user_id=user_id,
                subscription_id=subscription.id,
                subscription_status="active"
            )
            
            return {"subscription_id": subscription.id, "status": "active"}
        
        # Use idempotency for retry safety
        result = await toolkit.call_with_idempotency(
            operation=_purchase_operation,
            idempotency_key=f"subscription_{user_id}_{request_id}",
            ttl_seconds=3600  # 1 hour (short TTL for subscriptions)
        )
        
        return result
        
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
```

## Best Practices

### Lock Timeouts

Choose timeout based on operation duration:

```python
# Quick operations (< 5 seconds)
timeout_seconds=10

# Medium operations (5-30 seconds)  
timeout_seconds=60

# Long AI operations (30 seconds - 5 minutes)
timeout_seconds=300

# Very long operations (5-10 minutes)
timeout_seconds=600
```

### Idempotency Key Patterns

```python
# User-scoped operation
idempotency_key = f"operation_{user_id}_{timestamp}"

# Transaction-scoped (use external ID)
idempotency_key = f"payment_{transaction_id}"

# Content-hash-based (for batch operations)
content_hash = hashlib.sha256(json.dumps(data).encode()).hexdigest()[:16]
idempotency_key = f"batch_{user_id}_{content_hash}"

# Request-based (use request ID from client)
idempotency_key = f"request_{user_id}_{request_id}"
```

### Resource Key Patterns

```python
# User-level lock
resource_key = f"user:{user_id}"

# User operation lock
resource_key = f"user:{user_id}:balance"
resource_key = f"user:{user_id}:subscription"

# Resource-level lock
resource_key = f"crystal:{crystal_id}"
resource_key = f"shard_extraction:{user_id}"

# Global operation lock
resource_key = "global:analytics_processing"
```

## Error Handling

### Lock Acquisition Failure

```python
from app.convex_toolkit.core import ConvexToolkit

toolkit = ConvexToolkit()

try:
    async with toolkit.distributed_lock(f"user:{user_id}"):
        # Critical section
        pass
except RuntimeError as e:
    # Lock acquisition failed after retries
    logger.error(f"Failed to acquire lock: {e}")
    # Implement fallback or retry logic
```

### Graceful Degradation

```python
async def safe_operation_with_fallback(user_id: str):
    """
    Attempt locked operation, fall back to unlocked if Redis unavailable.
    """
    toolkit = ConvexToolkit()
    
    try:
        async with toolkit.distributed_lock(f"user:{user_id}", timeout_seconds=30):
            return await perform_critical_operation(user_id)
    except RuntimeError:
        logger.warning(f"Lock unavailable for user {user_id}, proceeding without lock")
        # Fallback: Proceed without lock (acceptable for non-critical operations)
        return await perform_critical_operation(user_id)
```

## Performance Considerations

### Redis Availability

- **Redis Available**: Full lock and idempotency protection
- **Redis Unavailable**: Operations proceed without locking (logged as warning)
- **Automatic Failover**: System degrades gracefully

### Lock Contention

```python
# HIGH CONTENTION (avoid)
async with toolkit.distributed_lock("global_lock"):
    # All requests blocked here - BAD
    pass

# LOW CONTENTION (good)
async with toolkit.distributed_lock(f"user:{user_id}"):
    # Only this user's requests blocked - GOOD
    pass
```

### Cache Hit Rates

Monitor idempotency cache hits:
```python
# High cache hit rate = many retries (investigate client)
# Low cache hit rate = normal operation
```

## Testing

### Unit Tests with Mocked Redis

```python
import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_distributed_lock():
    toolkit = ConvexToolkit()
    
    with patch('app.rate_limiter.redis_client.get_redis_client') as mock_redis:
        mock_redis.return_value.set = AsyncMock(return_value=True)
        mock_redis.return_value.eval = AsyncMock(return_value=1)
        
        async with toolkit.distributed_lock("test_resource"):
            # Test critical section
            assert True
```

### Integration Tests

```python
@pytest.mark.asyncio
@pytest.mark.integration
async def test_concurrent_updates():
    """Test that locks prevent race conditions"""
    toolkit = ConvexToolkit()
    user_id = "test_user_123"
    
    async def increment_balance():
        async with toolkit.distributed_lock(f"user:{user_id}:balance"):
            user = await get_user_by_id(user_id)
            await update_user(user_id, balance=user['balance'] + 1)
    
    # Run 10 concurrent updates
    await asyncio.gather(*[increment_balance() for _ in range(10)])
    
    # Verify balance increased by exactly 10 (no race conditions)
    user = await get_user_by_id(user_id)
    assert user['balance'] == initial_balance + 10
```

## Monitoring

### Key Metrics

```python
# Track in your monitoring system:
- convex_lock_acquisitions_total
- convex_lock_acquisition_duration_seconds
- convex_lock_timeouts_total
- convex_idempotency_cache_hits_total
- convex_idempotency_cache_misses_total
```

### Logging

```python
# Debug logs automatically included:
logger.debug(f"[LOCK] Acquired: {resource_key}")
logger.debug(f"[LOCK] Released: {resource_key}")
logger.debug(f"[IDEMPOTENT] Cache hit: {idempotency_key}")
logger.debug(f"[ATOMIC] Executing: {resource_key}")
```

## Migration Guide

### Before (Race Condition Risk)

```python
# ❌ NO PROTECTION - Race condition possible
user = await get_user_by_id(user_id)
user['balance'] += amount
await update_user(user_id, balance=user['balance'])
```

### After (Protected)

```python
# ✅ PROTECTED - Atomic operation
toolkit = ConvexToolkit()
async with toolkit.distributed_lock(f"user:{user_id}:balance"):
    user = await get_user_by_id(user_id)
    user['balance'] += amount
    await update_user(user_id, balance=user['balance'])
```

## FAQs

**Q: Do I need Redis for this to work?**
A: No. If Redis is unavailable, operations proceed without locking (with a warning logged).

**Q: What happens if a lock times out?**
A: The lock automatically expires and can be acquired by another instance. Your operation should complete before timeout.

**Q: Should I use locks for read-only operations?**
A: No. Only use locks for write operations that modify shared state.

**Q: How do I choose between lock, idempotency, or both?**
- **Lock only**: Prevent concurrent execution (e.g., long-running AI jobs)
- **Idempotency only**: Prevent duplicate operations (e.g., webhooks, retries)
- **Both**: Critical operations requiring both (e.g., payments, balance updates)

**Q: What if my operation takes longer than the lock timeout?**
A: Increase the timeout or break operation into smaller chunks. Default is 30s, max recommended is 600s (10 min).

## Support

For issues or questions:
1. Check logs for `[LOCK]`, `[IDEMPOTENT]`, or `[ATOMIC]` messages
2. Verify Redis connectivity
3. Check lock timeout settings
4. Review error messages for specific guidance

