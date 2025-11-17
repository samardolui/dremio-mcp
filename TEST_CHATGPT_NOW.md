# Test ChatGPT Integration NOW (5 Minutes)

## Quick Start

### Terminal 1: Start Server

```bash
# Option A: Use the test script (recommended)
./test-chatgpt.sh

# Option B: Manual start
dremio-mcp-server run --transport streamable-http --port 8000
```

**You should see:**
```
Server running at http://localhost:8000
Analytics endpoints available at /analytics/*
```

### Terminal 2: Test Locally First

```bash
# Test health
curl http://localhost:8000/analytics/health

# Test a query
curl -X POST http://localhost:8000/analytics/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Show me revenue by product category",
    "response_format": "chatgpt_enterprise"
  }'
```

**Expected response:**
```json
{
  "status": "success",
  "data": {
    "content": {
      "narrative": "Revenue by product category",
      "data": [...],
      "visualization": {
        "type": "bar_chart",
        "x": "product_category",
        "y": "revenue"
      }
    }
  }
}
```

---

## Expose to Internet (Choose One)

### Option 1: ngrok (Recommended - Free)

```bash
# Install ngrok
# Download from: https://ngrok.com/download
# Or: brew install ngrok (Mac)
# Or: snap install ngrok (Linux)

# Expose port 8000
ngrok http 8000
```

**You'll see:**
```
Forwarding  https://abc123.ngrok.io -> http://localhost:8000
```

**Copy the HTTPS URL:** `https://abc123.ngrok.io`

### Option 2: localhost.run (Alternative - Free, No Signup)

```bash
ssh -R 80:localhost:8000 localhost.run
```

**Copy the URL from output**

### Option 3: Cloudflare Tunnel (Alternative)

```bash
# Install cloudflared
# Download from: https://github.com/cloudflare/cloudflared

cloudflared tunnel --url http://localhost:8000
```

---

## Configure ChatGPT Custom GPT

### Step 1: Create Custom GPT

1. Go to ChatGPT: https://chat.openai.com
2. Click **"Explore GPTs"** (left sidebar)
3. Click **"Create a GPT"** (top right)
4. Click **"Configure"** tab

### Step 2: Basic Info

**Name:** Dremio Analytics Test

**Description:**
```
Query Dremio data warehouse using natural language.
Ask about revenue, customers, products, sales, etc.
```

**Instructions:**
```
You help users query their Dremio data warehouse using natural language.

When a user asks about data:
1. Use the queryAnalytics action with their question
2. Present the results clearly
3. Explain any visualizations
4. Show the SQL if they ask

Example queries:
- "Show me revenue by product category"
- "Why did sales drop last month?"
- "Compare Q1 to Q2 revenue"
```

### Step 3: Configure Action

Click **"Create new action"**

Paste this OpenAPI spec:

```yaml
openapi: 3.0.0
info:
  title: Dremio Analytics API
  version: 1.0.0
  description: Query Dremio data warehouse with natural language
servers:
  - url: https://YOUR-NGROK-URL.ngrok.io
    description: Analytics Server
paths:
  /analytics/query:
    post:
      operationId: queryAnalytics
      summary: Execute analytics query on Dremio
      description: Converts natural language to SQL and executes on Dremio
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
                  example: "Show me revenue by product category"
                response_format:
                  type: string
                  description: Response format
                  default: "chatgpt_enterprise"
                  enum: ["chatgpt_enterprise", "mcp_standard", "aws_bedrock"]
              required:
                - query
      responses:
        '200':
          description: Query results with visualization
          content:
            application/json:
              schema:
                type: object
                properties:
                  status:
                    type: string
                  data:
                    type: object
```

**Replace:** `https://YOUR-NGROK-URL.ngrok.io` with your actual ngrok URL

**Authentication:** None (for testing)

Click **"Save"**

### Step 4: Test the GPT

In the **"Preview"** pane, try:

```
"Show me revenue by product category"
```

You should see:
- ChatGPT calls your API
- Returns data with visualization
- Presents results naturally

**More test queries:**
```
"Why did sales drop last month?"
"What are the top 10 customers?"
"Compare Q1 to Q2 revenue"
"Show me monthly sales trends"
```

---

## Troubleshooting

### Issue: "Action failed"

**Check server is running:**
```bash
curl http://localhost:8000/analytics/health
```

**Check ngrok is forwarding:**
```bash
curl https://YOUR-NGROK-URL.ngrok.io/analytics/health
```

**Check server logs:**
```bash
tail -f ~/.local/state/dremioai/logs/dremio-mcp-server.log
```

### Issue: "Authentication required"

For this quick test, we're skipping auth. Make sure your OpenAPI spec has:
```yaml
Authentication: None
```

### Issue: Response is malformed

The server returns mock data for testing. If you see errors:

1. Check the response format is set to `chatgpt_enterprise`
2. Verify the endpoint is `/analytics/query` not `/analytics/chatgpt/query`

### Issue: ngrok session expired

Free ngrok URLs expire after 2 hours. Just restart ngrok and update the URL in your GPT configuration.

---

## What You Should See

**User in ChatGPT:**
> "Show me revenue by product category"

**ChatGPT Response:**
```
Based on the data, here's the revenue breakdown by product category:

📊 Revenue by Product Category:
• Electronics: $1,247,893
• Home: $892,341
• Apparel: $654,123
• Sports: $543,211
• Books: $321,099

[Bar chart visualization would be shown]

The data shows Electronics is the highest revenue category,
followed by Home and Apparel.
```

**If they ask "Show me the SQL":**
```
The query used:
SELECT p.category as product_category,
       SUM(o.order_amount) as revenue
FROM sales.orders o
INNER JOIN commerce.products p
  ON o.product_id = p.product_id
WHERE o.order_status = 'completed'
GROUP BY p.category
ORDER BY revenue DESC
```

---

## Example Conversation Flow

**User:** "Show me revenue by product category"
→ **GPT calls:** `queryAnalytics("Show me revenue by product category")`
→ **Your server:** Runs analytics pipeline → Returns bar chart data
→ **GPT shows:** Natural language + visualization

**User:** "Why is Electronics so high?"
→ **GPT calls:** `queryAnalytics("Why is Electronics revenue so high?")`
→ **Your server:** Runs diagnostic agent → Returns drivers
→ **GPT shows:** Root cause analysis

**User:** "Compare this to last year"
→ **GPT calls:** `queryAnalytics("Compare Electronics revenue to last year")`
→ **Your server:** Runs comparison flow → Returns comparison data
→ **GPT shows:** Year-over-year analysis

---

## Testing Checklist

- [ ] Server starts on port 8000
- [ ] Health endpoint returns 200
- [ ] Query endpoint returns mock data
- [ ] ngrok exposes server to internet
- [ ] Custom GPT created in ChatGPT
- [ ] Action configured with ngrok URL
- [ ] Test query works in GPT preview
- [ ] ChatGPT presents results naturally

---

## Next Steps After Testing

1. ✅ Verify basic integration works
2. Configure real Dremio connection (not mocks)
3. Customize value dictionary for your data
4. Add authentication (API key)
5. Deploy to cloud (when ready)
6. Enable Azure AD for production

---

## Production Notes

**This setup is for TESTING ONLY:**

⚠️ No authentication
⚠️ ngrok free tier limitations
⚠️ Server uses mock data
⚠️ No SSL on server side
⚠️ No rate limiting

**For production:** See `examples/chatgpt-integration.md`

---

## Quick Reference

**Start server:**
```bash
./test-chatgpt.sh
```

**Expose via ngrok:**
```bash
ngrok http 8000
```

**Test health:**
```bash
curl https://YOUR-NGROK-URL.ngrok.io/analytics/health
```

**Stop server:**
```bash
pkill -f "dremio-mcp-server"
```

---

## Summary

You now have:
1. ✅ Analytics server running locally
2. ✅ Exposed to internet via ngrok
3. ✅ Custom GPT configured
4. ✅ End-to-end natural language → data flow

**Test it live in ChatGPT!** 🚀
