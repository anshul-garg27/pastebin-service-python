#!/bin/bash
# load.sh: Run k6 load tests against the Pastebin API

set -e

API_BASE="${API_BASE:-http://localhost:8085}"
TEST_TYPE="${1:-read-heavy}"

echo "🚀 Running k6 load test: $TEST_TYPE"
echo "🎯 Target API: $API_BASE"

# Check if API is healthy
echo "🔍 Checking API health..."
if ! curl -sf "$API_BASE/healthz" > /dev/null; then
    echo "❌ API is not healthy at $API_BASE"
    echo "💡 Make sure the API is running: make api"
    exit 1
fi

echo "✅ API is healthy"

# Run the appropriate test
case $TEST_TYPE in
    "read-heavy")
        echo "📖 Running read-heavy test (90% reads, 10% creates)..."
        k6 run --env API_BASE="$API_BASE" load/k6-read-heavy.js
        ;;
    "mixed")
        echo "🔄 Running mixed CRUD test..."
        k6 run --env API_BASE="$API_BASE" load/k6-mixed.js
        ;;
    "stampede")
        echo "⚡ Running stampede test (singleflight validation)..."
        k6 run --env API_BASE="$API_BASE" load/k6-stampede.js
        ;;
    "all")
        echo "🎯 Running all tests sequentially..."
        
        echo -e "\n=== READ-HEAVY TEST ==="
        k6 run --env API_BASE="$API_BASE" load/k6-read-heavy.js
        
        echo -e "\n=== MIXED CRUD TEST ==="
        k6 run --env API_BASE="$API_BASE" load/k6-mixed.js
        
        echo -e "\n=== STAMPEDE TEST ==="
        k6 run --env API_BASE="$API_BASE" load/k6-stampede.js
        ;;
    *)
        echo "❌ Unknown test type: $TEST_TYPE"
        echo "💡 Usage: $0 [read-heavy|mixed|stampede|all]"
        exit 1
        ;;
esac

echo ""
echo "✅ Load test completed!"
echo "📊 Check metrics at: $API_BASE/metrics"
echo "📈 Check Grafana for visualizations"
