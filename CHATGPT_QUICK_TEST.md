# ChatGPT Integration - Quick Local Test (No Auth, No Deployment)

This guide shows how to test ChatGPT integration locally in 5 minutes without authentication or cloud deployment.

## Setup (5 minutes)

### Step 1: Start Server Locally (No Auth)

```bash
# Start the analytics server on localhost
dremio-mcp-server run --transport streamable-http --port 8000

# Server running at: http://localhost:8000
```

### Step 2: Expose Locally via ngrok (Free)

```bash
# Install ngrok (if not installed)
# Download from: https://ngrok.com/download

# Expose local port to internet
ngrok http 8000

# You'll get a public URL like:
# https://abc123.ngrok.io
```

**Copy the ngrok URL** - you'll use this in ChatGPT.

### Step 3: Test the Endpoint

```bash
# Test it works externally
curl https://YOUR-NGROK-URL.ngrok.io/analytics/health

# Should return:
{
  "status": "healthy",
  "version": "1.0.0",
  "components": {...}
}
```

### Step 4: Configure ChatGPT Custom GPT

1. Go to ChatGPT → **Explore GPTs** → **Create a GPT**
2. Name: "Dremio Analytics Test"
3. Description: "Query Dremio data with natural language"

**Actions Configuration:**

Click **"Create new action"** and paste:

```yaml
openapi: 3.0.0
info:
  title: Dremio Analytics API
  version: 1.0.0
paths:
  /analytics/query:
    post:
      operationId: queryAnalytics
      summary: Execute analytics query
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                query:
                  type: string
                  description: Natural language query
                response_format:
                  type: string
                  default: "mcp_standard"
              required:
                - query
      responses:
        '200':
          description: Query results
          content:
            application/json:
              schema:
                type: object
```

**Server URL:** `https://YOUR-NGROK-URL.ngrok.io`

**Authentication:** None (for quick test)

### Step 5: Test in ChatGPT

Open your custom GPT and try:

```
"Show me revenue by product category"
"Why did sales drop last month?"
"Compare Q1 to Q2"
```

ChatGPT will call your local server via ngrok!

---

## Even Simpler: Direct API Test

If you just want to see the flow without ChatGPT:

```bash
# Terminal 1: Start server
dremio-mcp-server run --transport streamable-http --port 8000

# Terminal 2: Test queries
curl -X POST http://localhost:8000/analytics/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Show me revenue by product category",
    "response_format": "chatgpt_enterprise"
  }'
```

---

## Alternative: Use ChatGPT Actions Without ngrok

If you have a public IP or can forward ports:

```bash
# Option 1: Port forwarding on your router
# Forward external port 8000 → internal IP:8000

# Option 2: Use your server's public IP
# http://YOUR_PUBLIC_IP:8000

# Option 3: Use localhost.run (ngrok alternative)
ssh -R 80:localhost:8000 localhost.run
```

---

## Limitations of This Quick Test

- ❌ No authentication (anyone with URL can query)
- ❌ No SSL/TLS (use for testing only)
- ❌ ngrok free tier has limitations (sessions expire)
- ❌ Not production-ready

**For production:** Follow `examples/chatgpt-integration.md` with Azure AD + EKS.

---

## What You'll See

**User asks in ChatGPT:**
> "Show me revenue by product category"

**ChatGPT calls your API:**
```json
POST /analytics/query
{
  "query": "Show me revenue by product category"
}
```

**Your server responds:**
```json
{
  "status": "success",
  "data": {
    "data": [...],
    "visualization": {
      "type": "bar_chart",
      "x": "product_category",
      "y": "revenue"
    }
  }
}
```

**ChatGPT shows the user:**
- Natural language answer
- Data visualization
- Option to see SQL

---

## Troubleshooting

### Issue: ngrok URL not accessible

**Solution:**
```bash
# Check ngrok is running
curl https://YOUR-NGROK-URL.ngrok.io/analytics/health

# Check firewall allows port 8000
sudo ufw allow 8000
```

### Issue: ChatGPT says "API error"

**Solution:**
1. Check server logs for errors
2. Verify OpenAPI schema is correct
3. Test endpoint directly with curl first

### Issue: Server crashes

**Solution:**
```bash
# Check logs
tail -f ~/.local/state/dremioai/logs/dremio-mcp-server.log

# Run with debug
dremio-mcp-server run --transport streamable-http --port 8000 --debug
```

---

## Next Steps After Testing

1. ✅ Verify it works locally
2. Add authentication (API key for now)
3. Deploy to cloud (EKS/ECS) when ready
4. Enable Azure AD for production

---

## Security Note

**DO NOT** use this setup for real data or production:
- No authentication = anyone can query
- ngrok URLs are public
- No audit logging
- No rate limiting

This is **ONLY** for feasibility testing!
