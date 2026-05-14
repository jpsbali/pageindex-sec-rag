# 🧪 Step-by-Step Testing Guide

> **Audience**: Students, developers, and anyone testing the SEC Financial RAG application for the first time.
>
> **Goal**: Go from zero to querying SEC filings in ~10 minutes.

---

## 📋 Table of Contents

1. [What You'll Need](#1-what-youll-need)
2. [Get Your API Keys](#2-get-your-api-keys)
3. [Clone & Navigate](#3-clone--navigate)
4. [Configure Environment](#4-configure-environment)
5. [Build the Application](#5-build-the-application)
6. [Start the Services](#6-start-the-services)
7. [Verify Everything is Running](#7-verify-everything-is-running)
8. [Ingest SEC Filings](#8-ingest-sec-filings)
9. [Query Your Documents](#9-query-your-documents)
10. [Manage Documents](#10-manage-documents)
11. [View Logs & Debug](#11-view-logs--debug)
12. [Stop & Clean Up](#12-stop--clean-up)
13. [Full Reset](#13-full-reset)
14. [Common Issues & Fixes](#14-common-issues--fixes)
15. [Quick Reference Card](#15-quick-reference-card)

---

## 1. What You'll Need

| Item | Why | Where |
|------|-----|-------|
| 💻 Computer with Docker installed | Runs the application | [docker.com](https://docker.com) |
| 🔑 OpenAI API key | Powers the LLM reasoning | [platform.openai.com](https://platform.openai.com/api-keys) |
| 🔑 SEC API key | Fetches SEC filings | [sec-api.io](https://sec-api.io) |
| 🌐 Internet connection | API calls, Docker image pulls | — |
| ⏱️ ~15 minutes | Setup + first query | — |

### Check Docker is installed

```bash
docker --version
# Expected: Docker version 24.x.x or higher

docker compose version
# Expected: Docker Compose version v2.x.x or higher
```

> ⚠️ **macOS users**: Make sure Docker Desktop is running (you'll see the whale icon in the menu bar).

---

## 2. Get Your API Keys

### OpenAI API Key

1. Go to [platform.openai.com/api-keys](https://platform.openai.com/api-keys)
2. Click **"+ Create new secret key"**
3. Give it a name (e.g., `pageindex-test`)
4. Copy the key — it starts with `sk-...`

> 💰 **Cost**: Each 10-Q ingestion costs roughly $0.10-0.30 in API calls. A 10-K costs $0.50-1.00. Test with 10-Q filings first.

### SEC API Key

1. Go to [sec-api.io](https://sec-api.io)
2. Click **"Sign Up"** (free tier works for testing)
3. Verify your email
4. Copy your API key from the dashboard

> 🆓 **Free tier**: Includes limited requests — enough for testing a few filings.

---

## 3. Clone & Navigate

```bash
# Clone the repository
git clone <your-repo-url> pageindex-finance-test

# Navigate into the project
cd pageindex-finance-test
```

### Verify the project structure

```bash
# You should see these directories and files
ls -la
```

Expected output:
```
├── app/
├── pageindex-service/
├── data/
├── docker-compose.yml
├── .env.example
├── README.md
├── project.md
├── self-host-pageindex.md
└── step-by-step.md          ← This file!
```

---

## 4. Configure Environment

### Step 1: Create your .env file

```bash
cp .env.example .env
```

### Step 2: Edit .env with your keys

```bash
# Option A: Use any text editor
vim .env
nano .env
code .env

# Option B: Use echo (replace with your actual keys)
echo 'OPENAI_API_KEY=sk-your-openai-key-here' > .env
echo 'SEC_API_KEY=your-sec-api-key-here' >> .env
```

Your `.env` should look like this:

```dotenv
OPENAI_API_KEY=sk-proj-abc123...
SEC_API_KEY=abc123def456...
```

### Step 3: Verify .env is correct

```bash
cat .env
```

> 🔒 **Important**: Never commit `.env` to git. It's already in `.gitignore`.

---

## 5. Build the Application

This step builds both Docker images. It downloads dependencies and creates the containers.

```bash
docker compose build
```

### What you'll see

```
[+] Building...
[+] pageindex-service  Built
[+] app                Built
```

### Build time

| Machine | Approx Time |
|---------|-------------|
| First build | 3-5 minutes (downloads dependencies) |
| Subsequent builds | 30-60 seconds (uses cache) |

### Build individual services (optional)

```bash
docker compose build pageindex    # Build PageIndex only
docker compose build app          # Build app only
```

---

## 6. Start the Services

```bash
docker compose up -d
```

### What happens

1. Creates a Docker network for the services
2. Creates a shared `data` volume
3. Starts **PageIndex Service** on port `8000`
4. Waits for PageIndex to be healthy
5. Starts **App Service** on port `8080`

### Expected output

```
✔ Container pageindex-finance-pageindex-1  Healthy
✔ Container pageindex-finance-app-1        Started
```

### Watch startup logs (optional)

```bash
# Start in attached mode to see startup logs
docker compose up
# Press Ctrl+C to stop
```

---

## 7. Verify Everything is Running

### Check 1: Container status

```bash
docker compose ps
```

Both services should show `Up` and `healthy`:

```
NAME                            STATUS
pageindex-finance-pageindex-1   Up (healthy)
pageindex-finance-app-1         Up (healthy)
```

### Check 2: App health endpoint

```bash
curl http://localhost:8080/health
```

Expected:
```json
{"status":"ok"}
```

### Check 3: PageIndex health endpoint

```bash
curl http://localhost:8000/health
```

Expected:
```json
{"status":"ok"}
```

### Check 4: Documents list (should be empty)

```bash
curl http://localhost:8080/documents
```

Expected:
```json
{"total":0,"documents":[]}
```

> ✅ **All checks passed?** Your application is running and ready!

---

## 8. Ingest SEC Filings

Now the fun part — fetch real SEC filings and index them.

### Step 1: Ingest Apple Q1 2025 10-Q filing

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{
    "ticker": "AAPL",
    "form_type": "10-Q",
    "limit": 1
  }'
```

> ⏱️ **This takes 60-120 seconds.** The system is:
> 1. Searching SEC EDGAR for the latest 10-Q
> 2. Downloading the filing (HTML)
> 3. Converting HTML to PDF
> 4. Sending PDF to PageIndex to build the tree
> 5. Saving the tree and metadata

### Expected response (after processing)

```json
{
  "ingested": [
    {
      "doc_id": "01JVDA3BMN...",
      "ticker": "AAPL",
      "form_type": "10-Q",
      "period_of_report": "2025-03-29",
      "filed_at": "2025-05-01",
      "accession_no": "0000320193-25-000050",
      "status": "indexed"
    }
  ],
  "errors": []
}
```

> 📝 **Save the `doc_id`** — you'll need it for queries!

### Step 2: Ingest another quarter for comparison

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{
    "ticker": "AAPL",
    "form_type": "10-Q",
    "limit": 2
  }'
```

This fetches 2 most recent 10-Q filings in one call.

### Step 3: Ingest a different company (optional)

```bash
# Microsoft 10-Q
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"MSFT","form_type":"10-Q","limit":1}'

# Tesla 10-Q
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"TSLA","form_type":"10-Q","limit":1}'

# Google 10-Q
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"GOOGL","form_type":"10-Q","limit":1}'
```

### Step 4: Ingest with date range filter

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{
    "ticker": "AAPL",
    "form_type": "10-Q",
    "date_from": "2024-01-01",
    "date_to": "2024-06-30",
    "limit": 2
  }'
```

### Step 5: Verify ingested documents

```bash
curl http://localhost:8080/documents
```

Should now show your indexed documents:

```json
{
  "total": 1,
  "documents": [
    {
      "doc_id": "01JVDA3BMN...",
      "filename": "AAPL-10-Q-2025-05-01.pdf",
      "ticker": "AAPL",
      "form_type": "10-Q",
      "filed_at": "2025-05-01",
      ...
    }
  ]
}
```

---

## 9. Query Your Documents

Once documents are indexed, you can ask natural language questions.

### Query by specific doc_id

```bash
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What was the total revenue for the quarter?",
    "doc_id": "01JVDA3BMN..."
  }'
```

> 📝 Replace `01JVDA3BMN...` with your actual doc_id from ingestion.

### Expected response

```json
{
  "query": "What was the total revenue for the quarter?",
  "doc_id": "01JVDA3BMN...",
  "ticker": "AAPL",
  "form_type": "10-Q",
  "answer": "Based on the document, total net sales for the quarter ended March 29, 2025 were $95.3 billion...",
  "source_pages": "5-7"
}
```

### Query by ticker (auto-selects most recent)

```bash
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is the net income?",
    "ticker": "AAPL"
  }'
```

### Query by ticker + form type

```bash
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What are the key risk factors mentioned?",
    "ticker": "AAPL",
    "form_type": "10-Q"
  }'
```

### Try these queries

```bash
# Financial metrics
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What was the operating income breakdown by segment?","ticker":"AAPL"}'

# Risk factors
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What risks related to international operations are disclosed?","ticker":"AAPL"}'

# Cash flow
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"How much cash was spent on share buybacks?","ticker":"AAPL"}'

# Balance sheet
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What is the total assets and total liabilities?","ticker":"AAPL"}'

# Management discussion
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What does management say about future outlook?","ticker":"AAPL"}'
```

### Query with no matching documents (error case)

```bash
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What was the revenue?",
    "ticker": "NONEXISTENT"
  }'
```

Expected:
```json
{"detail":"No matching documents found"}
```

---

## 10. Manage Documents

### List all documents

```bash
curl http://localhost:8080/documents
```

### Filter by ticker

```bash
curl "http://localhost:8080/documents?ticker=AAPL"
```

### Filter by form type

```bash
curl "http://localhost:8080/documents?form_type=10-Q"
```

### Filter by both

```bash
curl "http://localhost:8080/documents?ticker=AAPL&form_type=10-Q"
```

### Get document metadata

```bash
curl http://localhost:8080/documents/01JVDA3BMN...
# Shows: filename, ticker, form_type, filed_at, period_of_report, etc.
```

### Delete a document

```bash
curl -X DELETE http://localhost:8080/documents/01JVDA3BMN...
```

Expected:
```json
{"status":"deleted","doc_id":"01JVDA3BMN..."}
```

### Verify deletion

```bash
curl http://localhost:8080/documents
# Document should be gone
```

---

## 11. View Logs & Debug

The application uses **Loguru** for structured logging. Every request and operation is logged.

### Real-time log tail

```bash
# All services
docker compose logs -f

# Just the app
docker compose logs -f app

# Just PageIndex
docker compose logs -f pageindex
```

### View recent logs

```bash
# Last 50 lines of app logs
docker compose logs --tail 50 app

# Last 100 lines from both
docker compose logs --tail 100
```

### Log timestamps (filter by time)

```bash
# Since last 5 minutes
docker compose logs --since 5m app

# Since a specific time
docker compose logs --since 2026-05-14T10:00:00 app
```

### Understanding log output

```
2026-05-14 03:26:03.706 | INFO     | src.routers.ingest:ingest_sec:___ | Ingestion request: ticker=AAPL
2026-05-14 03:26:03.724 | WARNING  | src.routers.retrieve:retrieve:47 | Retrieve called but no documents indexed
2026-05-14 03:26:45.112 | ERROR    | src.services.sec_ingestion:___:___ | SEC API search failed
```

| Part | Meaning |
|------|---------|
| `2026-05-14 03:26:03.706` | When it happened |
| `INFO` / `WARNING` / `ERROR` | Severity level |
| `src.routers.ingest:ingest_sec` | File and function |
| Text after `\|` | The log message |

### What to look for during ingestion

```
INFO  | Ingestion request: ticker=AAPL, form_type=10-Q    ← Started
INFO  | Searching SEC EDGAR                                ← API call
INFO  | SEC search returned 2 filings                      ← Results
INFO  | Processing filing 1/2: accession=...               ← Per filing
INFO  | Filing ... is HTML — converting to PDF             ← Conversion
INFO  | Sending PDF to PageIndex: ... (.pdf bytes)         ← Indexing
INFO  | PageIndex tree built: 47 top-level nodes           ← Done!
INFO  | Document registered: doc_id=01JV...                ← Saved
```

### What to look for during retrieval

```
INFO  | Retrieve request: query='What was the revenue?'    ← Question
INFO  | Looking up document by ticker=AAPL                 ← Doc lookup
INFO  | Auto-selected document: 01JV...                    ← Which doc
INFO  | Sending retrieval request                          ← To PageIndex
INFO  | LLM selected pages: 5-7                            ← Relevant pages
INFO  | Generated answer: Based on the document...         ← Answer!
```

---

## 12. Stop & Clean Up

### Stop the containers (keep data)

```bash
docker compose down
```

This stops and removes containers but **keeps**:
- Your indexed documents in the Docker volume
- The Docker images (no rebuild needed next time)

### Start again later

```bash
docker compose up -d
# All your previous documents are still there
```

---

## 13. Full Reset

### Remove everything (fresh start)

```bash
# Stop containers + delete the data volume
docker compose down -v
```

This removes:
- Running containers
- The Docker network
- **All indexed documents** (the data volume)
- Docker images are kept (faster rebuild)

### Rebuild from scratch

```bash
docker compose down -v        # Nuke everything
docker compose build --no-cache # Fresh build
docker compose up -d           # Start fresh
```

---

## 14. Common Issues & Fixes

### "Cannot connect to Docker daemon"

```bash
# macOS: Start Docker Desktop
open -a Docker

# Linux: Start Docker service
sudo systemctl start docker
```

### "SEC_API_KEY not configured"

Your `.env` file is missing or has an invalid key. Check:

```bash
cat .env
# Should show: SEC_API_KEY=your-actual-key
```

### "No filings found for AAPL"

The SEC API might be rate-limited or the ticker is wrong. Try:

```bash
# Check with a different ticker
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"MSFT","form_type":"10-Q","limit":1}'

# Check without date filters
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","form_type":"10-Q","limit":1}'
```

### "Port 8080 already in use"

```bash
# Find what's using the port
lsof -i :8080

# Kill the process, or change the port in docker-compose.yml
```

### "No documents indexed" on retrieve

Run ingestion first:

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","form_type":"10-Q","limit":1}'

# Wait ~60-120 seconds, then query
```

### Ingestion is taking too long

This is normal for large filings. Check progress:

```bash
# Watch the logs in another terminal
docker compose logs -f app

# Look for these indicators:
# "Searching SEC EDGAR" → API is working
# "Filing ... is HTML — converting to PDF" → conversion done
# "Sending PDF to PageIndex" → tree building
# "PageIndex tree built: N top-level nodes" → done!
```

### Docker build fails with "exec format error"

You might need to rebuild on Apple Silicon:

```bash
docker compose build --no-cache
```

### PageIndex service not healthy

```bash
# Check PageIndex logs
docker compose logs pageindex

# Restart PageIndex
docker compose restart pageindex
```

---

## 15. Quick Reference Card

### Complete workflow (copy-paste)

```bash
# 1. Setup
cp .env.example .env
# → Edit .env with your keys

# 2. Build & start
docker compose up -d --build

# 3. Verify
curl http://localhost:8080/health

# 4. Ingest AAPL quarterly filings
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","form_type":"10-Q","limit":2}'

# 5. Wait ~2 minutes, then check documents
curl http://localhost:8080/documents

# 6. Query!
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What was the total revenue?","ticker":"AAPL"}'

# 7. Stop when done
docker compose down
```

### Essential commands

```bash
docker compose up -d              # Start
docker compose down               # Stop (keep data)
docker compose down -v            # Stop + delete data
docker compose logs -f app        # Watch app logs
docker compose ps                 # Check status
docker compose restart app        # Restart app
curl http://localhost:8080/health # Health check
```

### Endpoints at a glance

```
GET    /health              → Service status
POST   /ingest/sec           → Fetch + index filings
POST   /retrieve             → Query documents
GET    /documents            → List all documents
GET    /documents/{id}       → Document metadata
DELETE /documents/{id}       → Remove document
```

---

<p align="center">
  <sub>Happy querying! 🎉</sub>
</p>


### TEST

```bash
# Step 1: Get your actual doc_ids first (IDs are unique per run)
curl http://localhost:8080/documents

# Step 2: List all indexed tree files inside the container
docker compose exec app ls /data/trees/

# Step 3: View a tree JSON (replace DOC_ID with your actual id from Step 1)
docker compose exec app cat /data/trees/DOC_ID.json | python3 -m json.tool | head -100

# Step 4: Copy tree JSON to your host machine for inspection
docker compose cp app:/data/trees/DOC_ID.json ./my_tree.json

# Step 5: Test retrieval — just pass the query, auto-selects latest indexed doc
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query": "What financial results did Apple report for Q2 fiscal 2026?"}'

# Step 6: Upload a local PDF manually (alternative to SEC API)
curl -X POST http://localhost:8080/ingest/pdf \
  -F 'file=@/path/to/your.pdf'
```

1. What financial results did Apple report for Q2 fiscal 2026?
2. When did Apple issue its Q2 fiscal 2026 earnings press release?
3. What period does Apple's second fiscal quarter cover?
4. Who signed the 8-K on behalf of Apple, and what was the signing date?
5. Under which item of Form 8-K did Apple report its results of operations?
6. What exhibits were filed with this 8-K?
7. What is Apple's principal executive office address as listed in this filing?
8. What is Apple's SEC file number and employer identification number?
9. Are the financial results in this filing considered "filed" or "furnished" under the Securities Exchange Act?
10. What exchange act requirements were cited in the signature block of this filing?


1. What percentage of total revenues came from US sales in fiscal 2025, and how does that compare to fiscal 2024 and 2023?
2. How many total retail stores does NIKE operate in the United States, broken down by store type?
3. Which three countries manufactured the most NIKE Brand footwear in fiscal 2025, and what were their respective production percentages?
4. How many strategic Tier 2 suppliers did NIKE have as of May 31, 2025?
5. Who are NIKE's major competitors in the global athletic footwear and apparel industry?
6. In how many jurisdictions worldwide has NIKE registered its NIKE and Swoosh Design trademarks?
7. How many employees did NIKE have worldwide as of May 31, 2025, and what is their union representation status?
8. What is NIKE's military leave benefit policy for employees?
9. What percentage of non-US revenues came from NIKE's three largest international customers in fiscal 2025?
10. What are the principal materials used in NIKE's footwear products, and who supplies the Air-Sole cushioning components?