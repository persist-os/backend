# Prompt Migration Guide

## One-Time Production Migration

This script migrates static .txt prompt files to Convex prompt blocks. **Run this ONCE** to move prompts to production.

### Step 1: Backup Current Prompts (Safety)

```bash
cd /Users/ariahan/Documents/persistos/backend
tar -czf prompts_backup_$(date +%Y%m%d).tar.gz app/prompts/
# Save this file somewhere safe
```

### Step 2: Point to Production Convex

Edit your `.env` file:

```bash
# Set to PRODUCTION Convex URL
CONVEX_HTTP_URL=https://your-production-convex.convex.cloud
```

Or run with environment override:

```bash
CONVEX_HTTP_URL=https://your-production-convex.convex.cloud \
python app/scripts/migrate_prompts_to_convex.py
```

### Step 3: Run Migration

```bash
cd /Users/ariahan/Documents/persistos/backend

# Dry run first (verify what will be migrated)
python app/scripts/migrate_prompts_to_convex.py --dry-run

# If dry run looks good, run actual migration
python app/scripts/migrate_prompts_to_convex.py

# Expected output:
# 🚀 Starting prompt migration...
# 📄 Found 83 .txt files
# ✅ Parsed 83 prompts, skipped 0
# 💾 Migrating in batches of 10...
# 🎉 MIGRATION COMPLETE
#    ✅ Migrated: 83
```

### Step 4: Verify Migration

```bash
# Check Convex dashboard
# Should see 83 prompts in the "prompts" table

# Or query programmatically:
python -c "
from app.convex_toolkit.api.base import call_convex_api
import asyncio

async def verify():
    response = await call_convex_api(
        path='api/prompts/query/tags',
        method='POST',
        args={'tags': ['platform'], 'limit': 100}
    )
    print(f'Found {len(response.get(\"data\", []))} prompts')

asyncio.run(verify())
"
```

### Step 5: Clean Up (Optional)

Once verified in production:

```bash
# Remove static .txt files from codebase
# (Keep the backup you made in Step 1!)
rm -rf app/prompts/*.txt

# Or move to archive
mkdir -p app/prompts_archive
mv app/prompts/*.txt app/prompts_archive/
```

## Deployment Impact

### ✅ What This Changes

- **Prompts are now data** (stored in Convex)
- **Backend queries Convex** for prompts (just like projects/notes)
- **Prompt updates don't require redeployment**
- **Learning loop can update effectiveness scores automatically**

### ✅ What Stays the Same

- **Backend deployment process** (Cloud Run unchanged)
- **Environment variables** (CONVEX_HTTP_URL already exists)
- **Prompt usage in agents** (Phase 3 will update agent_factory)

### ❌ What DOESN'T Deploy to Cloud Run

- This migration script (dev tool only)
- The .txt files (data is in Convex now)

## Future Updates

Once migrated, update prompts by:

1. **Via Convex Dashboard** (manual editing)
2. **Via Admin UI** (Phase 4 - coming soon)
3. **Via Learning Loop** (Phase 5 - automatic improvements)
4. **Via API calls** (for bulk updates)

```python
# Example: Update a prompt programmatically
from app.convex_toolkit.api.base import call_convex_api

await call_convex_api(
    path='api/prompts/update',
    method='POST',
    args={
        'promptId': 'j57abc123',
        'content': 'Updated prompt text',
        'version': '1.1.0'
    }
)
```

## Rollback Plan

If migration fails or prompts are wrong:

1. **You still have the backup** (`prompts_backup_YYYYMMDD.tar.gz`)
2. **Delete bad prompts from Convex** (via dashboard or script)
3. **Re-run migration with corrected script**

## FAQ

**Q: Does this script run in Cloud Run?**  
A: No. It's a one-time dev tool. Run locally or in CI/CD pointing to production.

**Q: What if I need to update a prompt after migration?**  
A: Update it in Convex (dashboard, API, or admin UI). No redeployment needed.

**Q: Can I run this multiple times?**  
A: Yes, but it will create duplicates. Better to delete old prompts first or add deduplication logic.

**Q: How do I sync prompts across dev/staging/prod?**  
A: Each environment has its own Convex deployment. Run migration once per environment. Or export/import via Convex API.

