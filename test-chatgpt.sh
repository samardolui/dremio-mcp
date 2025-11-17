#!/bin/bash
# Quick ChatGPT Integration Test Script

echo "=================================================="
echo "ChatGPT Integration Quick Test"
echo "=================================================="
echo ""

# Check if server is already running
if lsof -Pi :8000 -sTCP:LISTEN -t >/dev/null 2>&1 ; then
    echo "⚠️  Port 8000 is already in use. Stopping existing process..."
    kill $(lsof -t -i:8000) 2>/dev/null || true
    sleep 2
fi

echo "Step 1: Starting Analytics Server on port 8000..."
echo ""

# Start server in background
dremio-mcp-server run --transport streamable-http --port 8000 &
SERVER_PID=$!

echo "✅ Server started (PID: $SERVER_PID)"
echo ""

# Wait for server to be ready
echo "Waiting for server to be ready..."
sleep 3

# Test health endpoint
echo ""
echo "Step 2: Testing health endpoint..."
HEALTH=$(curl -s http://localhost:8000/analytics/health)
echo "$HEALTH" | jq '.' 2>/dev/null || echo "$HEALTH"
echo ""

# Test analytics endpoint
echo "Step 3: Testing analytics query..."
curl -s -X POST http://localhost:8000/analytics/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Show me revenue by product category",
    "response_format": "chatgpt_enterprise"
  }' | jq '.data.visualization' 2>/dev/null
echo ""

echo "=================================================="
echo "Server is running at: http://localhost:8000"
echo "Server PID: $SERVER_PID"
echo ""
echo "Next steps:"
echo "  1. Install ngrok: https://ngrok.com/download"
echo "  2. In new terminal: ngrok http 8000"
echo "  3. Copy the ngrok URL (https://xxxx.ngrok.io)"
echo "  4. Follow CHATGPT_QUICK_TEST.md to configure Custom GPT"
echo ""
echo "To stop server: kill $SERVER_PID"
echo "=================================================="
echo ""

# Keep script running
wait $SERVER_PID
