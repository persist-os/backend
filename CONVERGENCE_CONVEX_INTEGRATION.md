# Convergence → Convex Integration

**✅ CONFIGURED - Generic bridge that routes Convergence optimization data to Convex backend.**

**Last Updated:** October 20, 2025  
**Status:** Production Ready

## Architecture

```
The Convergence Framework
   ↓ (uses StorageProtocol)
ConvexStorage (convergence/storage/convex.py)
   ↓ (calls)
Your Convex Client/Toolkit
   ↓ (HTTP calls)
Your Convex HTTP routes
   ↓ (mutations/queries)
Your Convex functions
   ↓ (writes to)
Convex Database Tables
```

## Usage Patterns

### Pattern 1: Auto-Import (Simplest) ✅ IN USE

For apps with standard backend structure (currently used by HeyContext):

```python
from convergence.storage import ConvexStorage
from convergence import ConvergenceSDK

# Auto-imports from app.convex_toolkit.api.convergence_storage_convex
storage = ConvexStorage()

# Initialize Convergence SDK
sdk = ConvergenceSDK(
    storage=storage,  # All data goes to Convex
    # ... other config
)

# Or configure via society config (preferred for optimization runs)
config = {
    "society": {
        "enabled": True,
        "storage": {
            "backend": "convex",  # Auto-discovers and uses ConvexStorage
            "path": "./data/convergence"  # Required by config but not used
        }
    },
    # ... optimization config
}
```

### Pattern 2: Client Injection (Most Flexible)

Use your own Convex client:

```python
from convergence.storage import ConvexStorage
from convergence import ConvergenceSDK
from my_app.convex import my_convex_client

# Inject your custom client
storage = ConvexStorage(client=my_convex_client)

# Initialize Convergence SDK
sdk = ConvergenceSDK(
    storage=storage,
    # ... other config
)
```

### Pattern 3: Function Injection (Maximum Control)

Pass custom async functions:

```python
from convergence.storage import ConvexStorage
from convergence import ConvergenceSDK

async def my_save_rl_data(**kwargs):
    # Your custom logic here
    await my_convex.save_rl_episode(**kwargs)
    return {"success": True}

async def my_save_experiment(**kwargs):
    # Your custom logic here
    await my_convex.save_experiment(**kwargs)
    return {"success": True}

storage = ConvexStorage(
    save_rl_data_fn=my_save_rl_data,
    save_experiment_fn=my_save_experiment,
    # ... other functions
)

sdk = ConvergenceSDK(storage=storage)
```

### Step 2: Run optimizations (data automatically saves to Convex)

```python
# Run optimization
results = await sdk.optimize(
    system_name="context_enrichment_mab",
    test_cases=test_cases,
    algorithm="mab_evolution",
    generations=5,
)

# Data automatically saved to Convex:
# ✅ Run metadata → convergence_optimization_runs
# ✅ All experiments → convergence_optimization_experiments  
# ✅ Winners → convergence_configs
# ✅ RL episodes (if using agents) → convergence_rl_training_data
```

### Step 3: Load configs in production

```python
from app.agents.shared_services.convergence_service import convergence_service

# Load optimized config (from Convex)
config = await convergence_service.load_optimized_config(
    system_name="context_enrichment_mab",
    rank=1  # Best config
)

# Use in production
threshold = config.get("threshold", 0.5)
limit = config.get("limit", 10)
```

## Data Flow

### During Optimization Run

1. **Start Run**
   ```python
   await storage.save("run:abc123", {
       "status": "started",
       "run_id": "abc123",
       "system_name": "context_enrichment",
       "algorithm_name": "mab_evolution"
   })
   ```
   → Saves to `convergence_optimization_runs`

2. **Each Experiment**
   ```python
   await storage.save("experiment:exp_001", {
       "experiment_id": "exp_001",
       "optimization_run_id": "abc123",
       "system_name": "context_enrichment",
       "tested_config": {"threshold": 0.75},
       "score": 0.92,
       "passed": True,
       ...
   })
   ```
   → Saves to `convergence_optimization_experiments`

3. **Complete Run**
   ```python
   await storage.save("run:abc123", {
       "status": "completed",
       "run_id": "abc123",
       "winning_config_id": "config_xyz",
       "winning_config": {...},
       ...
   })
   ```
   → Updates `convergence_optimization_runs`
   → Promotes winner to `convergence_configs`

4. **RL Episodes** (if using agents)
   ```python
   await storage.save("episode:agent_1:001", {
       "agent_id": "agent_1",
       "station": "web_playground",
       "reward": 0.85,
       "timestamp": 1234567890,
       ...
   })
   ```
   → Saves to `convergence_rl_training_data`

## Key Points

1. **Zero Configuration**: Uses backend's existing Convex toolkit
2. **Automatic Routing**: Key prefixes determine which table to use
3. **Type Safe**: Pydantic models ensure data consistency
4. **Backward Compatible**: Can still use legacy storage if needed
5. **Production Ready**: All optimization data in Convex for querying/dashboards

## Required Convex Functions

Your Convex client needs to implement these async functions:

```python
# RL Training Data
await client.save_rl_data(
    rl_key: str,
    rl_record_type: str,  # "episode" | "trajectory" | "agent_legacy" | "training_run"
    agent_id: str,
    episode_timestamp: float,
    rl_episode_data: dict,
    civilization_id: Optional[str] = None,
    station: Optional[str] = None,
    reward_score: Optional[float] = None,
    fitness_score: Optional[float] = None,
    success: Optional[bool] = None,
) -> dict  # {"success": bool, ...}

await client.get_rl_data_by_key(rl_key: str) -> dict

# Optimization Experiments
await client.save_experiment(
    experiment_id: str,
    optimization_run_id: str,
    system_name: str,
    algorithm_name: str,
    test_case_id: str,
    tested_config: dict,
    experiment_score: float,
    test_passed: bool,
    experiment_timestamp: float,
    generation_number: Optional[int] = None,
    latency_ms: Optional[float] = None,
    cost_usd: Optional[float] = None,
    full_metrics: Optional[dict] = None,
    session_id: Optional[str] = None,
) -> dict

# Optimization Runs
await client.start_optimization_run(
    run_id: str,
    system_name: str,
    algorithm_name: str,
) -> dict

await client.complete_optimization_run(
    run_id: str,
    winning_config_id: Optional[str] = None,
    winning_config_snapshot: Optional[dict] = None,
    total_generations: Optional[int] = None,
    convergence_achieved: Optional[bool] = None,
) -> dict

await client.get_optimization_run(run_id: str) -> dict
```

## Example Implementations

### Example 1: Direct Convex HTTP Client

```python
import httpx
from convergence.storage import ConvexStorage

class MyConvexClient:
    def __init__(self, convex_url: str, api_key: str):
        self.base_url = convex_url
        self.headers = {"Authorization": f"Bearer {api_key}"}
    
    async def save_rl_data(self, **kwargs):
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/api/convergence/storage/rl-data",
                json=kwargs,
                headers=self.headers
            )
            return response.json()
    
    # ... implement other methods

# Use it
convex_client = MyConvexClient(
    convex_url="https://your-convex.convex.cloud",
    api_key="your-api-key"
)
storage = ConvexStorage(client=convex_client)
```

### Example 2: Convex Python SDK Wrapper

```python
from convex import ConvexClient
from convergence.storage import ConvexStorage

class ConvexSDKWrapper:
    def __init__(self, convex_client: ConvexClient):
        self.client = convex_client
    
    async def save_rl_data(self, **kwargs):
        result = await self.client.mutation("saveRLData", kwargs)
        return {"success": True, "data": result}
    
    # ... implement other methods

# Use it
from convex import ConvexClient
convex = ConvexClient(deployment_url="...")
wrapper = ConvexSDKWrapper(convex)
storage = ConvexStorage(client=wrapper)
```

### Example 3: Our Backend (Reference Implementation)

```python
# backend/app/agents/shared_services/convergence_storage_setup.py
from convergence.storage import ConvexStorage

def get_convergence_storage():
    """Auto-imports from app.convex_toolkit.api"""
    storage = ConvexStorage()  # Uses existing backend toolkit
    return storage
```

## Switching Between Storage Backends

```python
# Option 1: Convex (recommended)
storage = ConvexStorage()

# Option 2: Convex with custom client
storage = ConvexStorage(client=my_client)

# Option 3: Legacy (SQLite + File)
from convergence.storage import get_legacy_storage
storage = get_legacy_storage()

# Option 4: Dual-write (Convex + File for backup)
from convergence.storage import MultiBackendStorage
storage = MultiBackendStorage(backends=["convex", "file"])
```

## Files Created

**Frontend (Convex)**
- `convex/types/convergenceStorage.ts` - Type definitions
- `convex/convergenceStorageMutations.ts` - Write operations
- `convex/convergenceStorageQueries.ts` - Read operations
- `convex/http.ts` - HTTP routes (15+ new endpoints)

**Backend**
- `app/models/convergence_storage.py` - Pydantic models
- `app/convex_toolkit/api/convergence_storage_convex.py` - API toolkit
- `app/agents/shared_services/convergence_storage_setup.py` - Setup helper

**The Convergence**
- `convergence/storage/convex.py` - Storage backend implementation

## What Changed from Legacy

**Before:**
```
Convergence → SQLite + Files
            → Hard to query
            → Manual sync to Convex
```

**After:**
```
Convergence → Convex
            → Real-time queries
            → Automatic dashboards
            → Single source of truth
```

## Next Steps

1. ✅ Schema created in Convex
2. ✅ Mutations/queries implemented
3. ✅ HTTP routes exposed
4. ✅ Backend toolkit created
5. ✅ Storage backend bridged
6. 🔲 Update optimization scripts to use Convex storage
7. 🔲 Build dashboards using new queries
8. 🔲 Migrate existing legacy data (optional)

## Minimal Code Example

**That's it! Everything else is automatic.**

```python
# backend/app/background_jobs/run_optimization.py
from app.agents.shared_services.convergence_storage_setup import get_convergence_storage
from convergence import ConvergenceSDK

async def run_optimization():
    # 1. Get storage
    storage = get_convergence_storage()
    
    # 2. Run optimization
    sdk = ConvergenceSDK(storage=storage)
    await sdk.optimize("context_enrichment", test_cases)
    
    # 3. Data now in Convex! 🎉
```

Total integration: **~15 lines of actual code changes.**

