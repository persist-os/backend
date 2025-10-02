#!/bin/bash

# Auto-detect Convex HTTP port and run tests
# This script finds the Convex dev server port and sets up environment

set -e

echo "🔍 Detecting Convex HTTP port..."

# Try to detect Convex port from process
CONVEX_PORT=$(lsof -iTCP -sTCP:LISTEN -n -P 2>/dev/null | grep "node" | grep -oE "127.0.0.1:[0-9]+" | grep -oE "[0-9]+$" | head -1)

if [ -z "$CONVEX_PORT" ]; then
    echo "⚠️  Could not auto-detect Convex port"
    echo "Please set CONVEX_HTTP_URL manually:"
    echo ""
    echo "  export CONVEX_HTTP_URL='http://127.0.0.1:YOUR_PORT'"
    echo ""
    echo "Or provide the port as an argument:"
    echo "  ./tests/run_tests.sh 3210"
    echo ""
    
    # Check if port provided as argument
    if [ -n "$1" ]; then
        CONVEX_PORT=$1
        echo "✅ Using provided port: $CONVEX_PORT"
    else
        exit 1
    fi
else
    echo "✅ Detected Convex at port: $CONVEX_PORT"
fi

# Set environment variables
export CONVEX_HTTP_URL="http://127.0.0.1:$CONVEX_PORT"
export BACKEND_URL="${BACKEND_URL:-http://localhost:8000}"

echo ""
echo "📡 Using services:"
echo "  Convex: $CONVEX_HTTP_URL"
echo "  Backend: $BACKEND_URL"
echo ""

# Check if services are accessible
echo "🔍 Checking services..."

# Check Convex
if curl -s -f "$CONVEX_HTTP_URL" > /dev/null 2>&1; then
    echo "✅ Convex is accessible"
else
    echo "❌ Convex not accessible at $CONVEX_HTTP_URL"
    echo "   Start with: cd heycontent-web && npx convex dev"
    exit 1
fi

# Check Backend
if curl -s -f "$BACKEND_URL/docs" > /dev/null 2>&1; then
    echo "✅ Backend is accessible"
else
    echo "❌ Backend not accessible at $BACKEND_URL"
    echo "   Start with: cd backend-new && uvicorn app.main:app --reload"
    exit 1
fi

echo ""
echo "🧪 Running tests..."
echo ""

# Run pytest
pytest tests/test_crystal_intelligence_e2e.py -v -s "$@"
