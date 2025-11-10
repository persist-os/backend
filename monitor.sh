#!/bin/bash

# Quick monitoring script for Redis and application health

echo "=== Redis Status ==="
redis-cli PING 2>/dev/null && echo "✅ Redis is running" || echo "❌ Redis is not running"

echo -e "\n=== Redis Memory ==="
redis-cli INFO memory | grep -E "used_memory_human|used_memory_peak_human"

echo -e "\n=== Redis Keys (sample) ==="
redis-cli DBSIZE

echo -e "\n=== Application Health ==="
BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"
curl -s "${BACKEND_URL}/api/v1/background-jobs/health" | jq '.' 2>/dev/null || echo "Backend not responding or jq not installed"

echo -e "\n=== Background Jobs Stats ==="
curl -s "${BACKEND_URL}/api/v1/background-jobs/stats" | jq '.' 2>/dev/null || echo "Stats endpoint not available"

echo -e "\n=== Recent Log Errors (last 10) ==="
tail -n 100 backend.log 2>/dev/null | grep -i "error\|exception" | tail -n 10 || echo "No log file found"

