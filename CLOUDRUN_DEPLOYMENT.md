# Cloud Run Deployment Guide with Playwright

**Purpose:** Deploy backend with Playwright browsers to Google Cloud Run.

---

## Quick Start

```bash
# Build and deploy
gcloud builds submit --tag gcr.io/PROJECT_ID/backend
gcloud run deploy backend \
  --image gcr.io/PROJECT_ID/backend \
  --platform managed \
  --region us-central1 \
  --memory 2Gi \
  --cpu 2 \
  --timeout 300 \
  --max-instances 10
```

---

## Dockerfile Changes

The Dockerfile now includes:
1. **Playwright system dependencies** (required libraries)
2. **Playwright browser installation** (Chromium only for smaller image)
3. **Environment variables** for Playwright

### Image Size Optimization

**Current:** Chromium only (~130MB browsers)
- Faster builds
- Smaller image size
- Sufficient for most use cases

**If you need all browsers:**
```dockerfile
# Replace this line:
RUN playwright install chromium

# With this:
RUN playwright install --with-deps chromium firefox webkit
```

**Size impact:**
- Chromium only: ~130MB
- All browsers: ~370MB
- Cloud Run limit: 10GB (we're well under)

---

## Cloud Run Configuration

### Minimum Requirements

```bash
--memory 2Gi        # Playwright needs at least 1.5GB
--cpu 2             # Better performance for browser operations
--timeout 300        # 5 minutes (web crawling can be slow)
```

### Recommended Settings

```bash
--memory 4Gi        # More headroom for concurrent requests
--cpu 4             # Better for parallel crawling
--timeout 600        # 10 minutes for large crawls
--max-instances 10  # Limit concurrent instances
--min-instances 1   # Keep warm (optional, costs money)
```

### Environment Variables

Set these in Cloud Run (or via `.env`):

```bash
PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=0
```

---

## Build & Deploy Commands

### Build Image

```bash
# Build locally
docker build -t backend:latest .

# Build in Cloud Build
gcloud builds submit --tag gcr.io/PROJECT_ID/backend
```

### Deploy to Cloud Run

```bash
gcloud run deploy backend \
  --image gcr.io/PROJECT_ID/backend \
  --platform managed \
  --region us-central1 \
  --memory 2Gi \
  --cpu 2 \
  --timeout 300 \
  --max-instances 10 \
  --allow-unauthenticated  # Remove if you need auth
```

### Update Existing Service

```bash
gcloud run services update backend \
  --memory 4Gi \
  --cpu 4 \
  --timeout 600 \
  --region us-central1
```

---

## Troubleshooting

### Browser Not Found Error

**Symptom:** `BrowserType.launch: Executable doesn't exist`

**Fix:** Ensure Dockerfile includes:
```dockerfile
RUN playwright install chromium
```

### Out of Memory Errors

**Symptom:** Container killed during crawling

**Fix:** Increase memory:
```bash
gcloud run services update backend --memory 4Gi
```

### Timeout Errors

**Symptom:** Requests timeout during crawling

**Fix:** Increase timeout:
```bash
gcloud run services update backend --timeout 600
```

### Cold Start Performance

**Issue:** First request slow (browser initialization)

**Fix:** Use min-instances (costs money):
```bash
gcloud run services update backend --min-instances 1
```

---

## Cost Optimization

### Without Min Instances
- **Pay per request** (only when handling traffic)
- **Cold starts:** ~5-10 seconds first request
- **Cost:** ~$0.00002400 per request (2GB, 2 CPU)

### With Min Instances
- **Always running** (even with no traffic)
- **No cold starts**
- **Cost:** ~$0.0000025 per second (2GB, 2 CPU) = ~$6.48/month per instance

**Recommendation:** Start without min-instances, add if cold starts are problematic.

---

## Verification

After deployment, test Playwright:

```bash
# Test endpoint (if you have one)
curl https://YOUR-SERVICE-URL/api/test-crawl?url=https://example.com

# Check logs
gcloud run services logs read backend --limit 50
```

---

## Alternative: Headless Browser Service

If Playwright is too heavy, consider:
1. **Separate service** for crawling (dedicated Cloud Run service)
2. **Cloud Tasks** for async crawling (offload from main service)
3. **External API** (ScrapingBee, ScraperAPI) instead of self-hosted

---

## References

- [Playwright Docker Guide](https://playwright.dev/python/docs/docker)
- [Cloud Run Limits](https://cloud.google.com/run/quotas)
- [Cloud Run Pricing](https://cloud.google.com/run/pricing)

