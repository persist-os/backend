# 🧪 How to Test Convergence Integration

## Quick Start (5 minutes)

### 1. **Start Backend**
```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

### 2. **Run Simple Test** (Creates test data)
```bash
cd backend
python test_convergence_simple.py
```

**This will:**
- ✅ Create 3 test configs in `convergence_configs` table
- ✅ Show you what the data looks like
- ✅ Test the Convergence service
- ✅ Test MAB integration

### 3. **Check Results**
- **Convex Dashboard**: Look at `convergence_configs` table
- **Terminal Output**: See the test results
- **MAB System**: Now uses Convergence configs instead of hardcoded arms

---

## What You'll See

### **In convergence_configs table:**
```json
{
  "_id": "config_123",
  "system_name": "context_enrichment",
  "config_type": "mab_params",
  "params": {
    "threshold": 0.35,
    "limit": 15,
    "content_types": ["crystal", "note"],
    "shard_limit": 5,
    "shard_confidence": 0.8
  },
  "score": 0.87,
  "rank": 1,
  "status": "candidate",
  "algorithm_used": "mab_evolution",
  "optimization_run_id": "test_run_001",
  "test_cases_passed": 28,
  "test_cases_total": 30,
  "createdAt": 1734567890123
}
```

### **In Terminal:**
```
🧪 Creating Test Data in convergence_configs
==================================================

📝 Test 1: Create single config
------------------------------
✅ Created config: config_123

📝 Test 2: Create batch configs
------------------------------
✅ Batch created: {'success': True, 'config_ids': [...], 'count': 2}

📊 Test 3: Check created data
------------------------------
System stats: {
  'total_configs': 3,
  'active_configs': 0,
  'candidate_configs': 3,
  'best_score': 0.87,
  'avg_score': 0.827
}

Top 3 configs:
  Config 1:
    ID: config_123
    Score: 0.870
    Rank: 1
    Status: candidate
    Params: {'threshold': 0.35, 'limit': 15, ...}
    Algorithm: mab_evolution
    Test Cases: 28/30
```

---

## Advanced Testing (Full Optimization)

### **Run Full Integration Test**
```bash
cd backend
python test_convergence_integration.py
```

**This will:**
- ✅ Trigger actual Convergence optimization background job
- ✅ Run MAB + Evolution algorithm
- ✅ Save real optimization results
- ✅ Test complete end-to-end flow

**Requirements:**
- Backend running on port 8000
- Redis running (for background jobs)
- Convergence SDK installed

---

## What Each Test Does

### **Simple Test** (`test_convergence_simple.py`)
- **Purpose**: Show you what data looks like
- **Creates**: 3 mock configs with realistic parameters
- **Tests**: CRUD operations, service layer, MAB integration
- **Time**: 30 seconds
- **Dependencies**: Just backend + Convex

### **Full Test** (`test_convergence_integration.py`)
- **Purpose**: Test complete optimization flow
- **Creates**: Real optimization results via Convergence SDK
- **Tests**: Background jobs, optimization algorithms, end-to-end
- **Time**: 2-3 minutes
- **Dependencies**: Backend + Redis + Convergence SDK

---

## Troubleshooting

### **"Module not found" errors**
```bash
# Make sure you're in the backend directory
cd backend

# Check Python path
python -c "import sys; print(sys.path)"
```

### **"Convex connection failed"**
```bash
# Check Convex URL in backend/app/config.py
# Make sure CONVEX_URL is set correctly
```

### **"Background job failed"**
```bash
# Check Redis is running
redis-cli ping

# Check job queue
redis-cli llen "job_queue"
```

### **"Convergence SDK not found"**
```bash
# Install Convergence SDK
cd the-convergence
pip install -e .

# Verify installation
python -c "from convergence import run_optimization; print('✅ Ready!')"
```

---

## Expected Data Flow

```
1. Test Script
   ↓
2. convergence_convex.py (HTTP wrapper)
   ↓
3. Convex HTTP endpoints (http.ts)
   ↓
4. Convex mutations (convergenceMutations.ts)
   ↓
5. convergence_configs table
   ↓
6. Convergence service loads configs
   ↓
7. MAB system uses configs as arms
```

---

## Next Steps After Testing

### **1. Check Convex Dashboard**
- Go to your Convex dashboard
- Look at `convergence_configs` table
- See the 3 test configs we created

### **2. Test MAB Integration**
- The context enrichment MAB now loads from Convergence
- It falls back to hardcoded arms if no Convergence configs exist
- You can see this in the test output

### **3. Add More Systems**
- Copy the pattern to `crystal_thresholds_mab.py`
- Copy the pattern to `intelligence_bandit_controller.py`
- Each system gets ~20 lines of integration code

### **4. Run Real Optimization**
- Use the HeyContext examples in `the-convergence/examples/heycontext/`
- Run actual optimization with real test cases
- See real performance improvements

---

## What This Proves

✅ **Storage works** - Configs save to Convex  
✅ **Retrieval works** - Service loads configs  
✅ **Integration works** - MAB uses Convergence configs  
✅ **Fallback works** - Graceful degradation to hardcoded  
✅ **Pattern works** - Easy to extend to other systems  

**You now have a working foundation for the full PRD vision!**
