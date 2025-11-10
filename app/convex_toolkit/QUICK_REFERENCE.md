# Convex Toolkit Atomic Operations - Quick Reference

## Import

```python
from app.convex_toolkit.core import ConvexToolkit

toolkit = ConvexToolkit()
```

## 1. Distributed Lock (Prevent Concurrent Execution)

```python
# Basic usage
async with toolkit.distributed_lock(f"user:{user_id}"):
    # Only one instance executes this at a time
    await perform_operation()

# With custom timeout
async with toolkit.distributed_lock(
    resource_key=f"crystal_formation:{user_id}",
    timeout_seconds=300  # 5 minutes for long AI jobs
):
    await long_running_ai_operation()
```

## 2. Idempotency (Prevent Duplicate Operations)

```python
# Prevent duplicate operations from retries
result = await toolkit.call_with_idempotency(
    operation=lambda: create_payment(user_id, amount),
    idempotency_key=f"payment_{transaction_id}",
    ttl_seconds=86400  # 24 hours
)
```

## 3. Combined Atomic Operations (Lock + Idempotency)

```python
# Best for critical operations (payments, balances, etc.)
result = await toolkit.call_with_lock_and_idempotency(
    operation=lambda: update_balance(user_id, amount),
    resource_key=f"user:{user_id}:balance",
    idempotency_key=f"balance_{transaction_id}",
    lock_timeout=30,
    cache_ttl=86400
)
```

## Common Patterns

### User Balance Update

```python
async def charge_credits(user_id: str, amount: int, tx_id: str):
    toolkit = ConvexToolkit()
    
    async def _charge():
        user = await get_user_by_id(user_id)
        new_balance = user['credits'] - amount
        if new_balance < 0:
            raise ValueError("Insufficient credits")
        return await update_user(user_id, credits=new_balance)
    
    return await toolkit.call_with_lock_and_idempotency(
        operation=_charge,
        resource_key=f"user:{user_id}:credits",
        idempotency_key=f"charge_{tx_id}"
    )
```

### Crystal Formation

```python
async def process_formation(user_id: str, data: dict):
    toolkit = ConvexToolkit()
    
    async with toolkit.distributed_lock(
        f"crystal_formation:{user_id}",
        timeout_seconds=300
    ):
        return await trigger_formation(user_id, data)
```

### Webhook Handler

```python
@router.post("/webhook/stripe")
async def stripe_webhook(event_id: str, data: dict):
    toolkit = ConvexToolkit()
    
    # Prevent duplicate webhook processing
    return await toolkit.call_with_idempotency(
        operation=lambda: process_stripe_event(data),
        idempotency_key=f"stripe_webhook_{event_id}",
        ttl_seconds=3600
    )
```

## Resource Key Patterns

```python
# User-level
f"user:{user_id}"

# User operation
f"user:{user_id}:balance"
f"user:{user_id}:subscription"

# Resource-level
f"crystal:{crystal_id}"
f"shard_extraction:{user_id}"

# Global
"global:analytics_processing"
```

## Idempotency Key Patterns

```python
# Transaction-based
f"payment_{transaction_id}"

# User + timestamp
f"operation_{user_id}_{timestamp}"

# Content hash (for batch operations)
content_hash = hashlib.sha256(json.dumps(data).encode()).hexdigest()[:16]
f"batch_{user_id}_{content_hash}"

# Request ID (from client)
f"request_{user_id}_{request_id}"
```

## Timeout Guidelines

```python
timeout_seconds=10    # Quick operations (< 5 seconds)
timeout_seconds=60    # Medium operations (5-30 seconds)
timeout_seconds=300   # Long AI operations (30s - 5 min)
timeout_seconds=600   # Very long operations (5-10 min)
```

## Error Handling

```python
try:
    async with toolkit.distributed_lock(f"user:{user_id}"):
        await critical_operation()
except RuntimeError as e:
    logger.error(f"Lock acquisition failed: {e}")
    # Implement fallback or retry logic
```

## When to Use What

| Scenario | Use |
|----------|-----|
| Long-running AI job for same user | `distributed_lock()` |
| Webhook processing | `call_with_idempotency()` |
| Financial transaction | `call_with_lock_and_idempotency()` |
| Read-only operation | Nothing (no lock needed) |
| Batch processing | `distributed_lock()` with hash-based key |
| API retries | `call_with_idempotency()` |

## Testing

```python
# Mock Redis for unit tests
with patch('app.rate_limiter.redis_client.get_redis_client') as mock:
    mock.return_value.set = AsyncMock(return_value=True)
    async with toolkit.distributed_lock("test"):
        # Test logic
        pass
```

## Monitoring

Look for these log messages:
```
[LOCK] Acquired: resource_key
[LOCK] Released: resource_key
[IDEMPOTENT] Cache hit: idempotency_key
[ATOMIC] Executing: resource_key
```

