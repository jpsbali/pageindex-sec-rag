<p align="center">
  <h1 align="center">📊 SEC Financial RAG</h1>
  <p align="center">
    <strong>Vectorless RAG for SEC filings powered by PageIndex</strong>
  </p>
  <p align="center">
    Query 10-K and 10-Q filings using natural language — <em>no vector database, no chunking</em>
  </p>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12+-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/fastapi-0.136-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/docker-29.4-2496ED?logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/status-stable-brightgreen" alt="Status">
</p>

---

## 📖 Table of Contents

- [What is this?](#-what-is-this)
- [How It Works](#-how-it-works)
- [Architecture](#-architecture)
- [Features](#-features)
- [Directory Structure](#-directory-structure)
- [Prerequisites](#-prerequisites)
- [Environment Variables](#-environment-variables)
- [Quick Start](#-quick-start)
- [API Reference](#-api-reference)
- [Usage Examples](#-usage-examples)
- [Logging](#-logging)
- [Commands Reference](#-commands-reference)
- [Tech Stack](#-tech-stack)
- [FAQ](#-faq)
- [Contributing](#-contributing)

---

## 🤔 What is this?

**SEC Financial RAG** is a retrieval-augmented generation system that lets you ask natural language questions about SEC financial documents (10-K annual reports, 10-Q quarterly reports) and get accurate, sourced answers — without any vector database or document chunking.

It uses **[PageIndex](https://pageindex.ai)** — an open-source vectorless RAG framework that builds a hierarchical tree index from PDFs and uses LLM reasoning to navigate it, just like a human would scan a table of contents.

> 🎯 **Use case**: "What was Apple's revenue in Q2 2025?" → gets 2 recent 10-Q filings from SEC EDGAR → indexes them → retrieves the exact answer with page references.

---

## ⚙️ How It Works

```
┌──────────┐     ┌──────────────┐     ┌────────────────┐     ┌──────────────┐
│  SEC API │────▶│  HTML → PDF  │────▶│   PageIndex    │────▶│  Tree + Page │
│ (EDGAR)  │     │  (weasyprint)│     │  Tree Builder  │     │    Content   │
└──────────┘     └──────────────┘     └────────────────┘     └──────┬───────┘
                                                                     │
  ┌──────────┐     ┌──────────────┐     ┌────────────────┐           │
  │  Answer  │◀────│  LLM Answer  │◀────│  LLM Picks     │◀──────────┘
  │ + Pages  │     │  Generation  │     │  Relevant Pages│
  └──────────┘     └──────────────┘     └────────────────┘
```

1. **Ingest** — Fetch filings from SEC EDGAR via `sec-api`, convert HTML to PDF
2. **Index** — PageIndex builds a hierarchical tree structure from the PDF (TOC, sections, pages)
3. **Query** — Ask a question → LLM scans the tree → picks relevant pages → reads content → generates answer
4. **Retrieve** — Get answers with source page references, no hallucinations from chunk boundaries

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      Client / cURL                       │
└─────────────────────┬───────────────────────────────────┘
                      │  HTTP :8080
                      ▼
┌─────────────────────────────────────────────────────────┐
│               App Service (FastAPI)                      │
│                                                         │
│   POST /ingest/sec    ← Fetch + index SEC filings       │
│   POST /ingest/pdf    ← Upload + index local PDF        │
│   POST /retrieve      ← Natural language query          │
│   GET  /documents     ← List indexed documents          │
│   GET  /documents/id  ← Document metadata               │
│   DELETE /documents/id ← Remove document               │
└─────────────────────┬───────────────────────────────────┘
                      │  HTTP :8000
                      ▼
┌─────────────────────────────────────────────────────────┐
│            PageIndex Service (FastAPI)                   │
│                                                         │
│   POST /index      ← PDF → hierarchical tree            │
│   POST /retrieve   ← tree + query → reasoned answer     │
│   GET  /health     ← Liveness check                     │
└─────────────────────┬───────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────┐
│              Shared Volume: /data                        │
│                                                         │
│   /data/trees/{id}.json    ← PageIndex trees            │
│   /data/pdfs/{id}.pdf      ← Cached filing PDFs         │
│   /data/registry/registry.json ← Document metadata      │
└─────────────────────────────────────────────────────────┘
```

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔍 **Vectorless Retrieval** | No embeddings, no vector DB — reasoning-based retrieval over tree structures |
| 📄 **SEC EDGAR Integration** | Fetch 10-K and 10-Q filings directly via ticker symbol |
| 🗂️ **Multi-Quarter Support** | Ingest and query filings across multiple quarters |
| 🌲 **Hierarchical Tree Index** | Documents indexed as a structured table of contents |
| 🤖 **LLM-Powered Reasoning** | gpt-5.4-nano (or any LiteLLM model) navigates the tree to find answers |
| 📍 **Source Attribution** | Every answer includes the exact pages it came from |
| 🐳 **Dockerized** | Two containers, one command to start |
| 📝 **Structured Logging** | Loguru-based logging throughout — easily trace every request |
| 🔄 **Document Management** | List, inspect, and delete indexed documents via API |
| 🛡️ **No Hallucinations** | Answers grounded in actual document content, not chunk approximations |

---

## 📁 Directory Structure

```
pageindex-sec-rag/
│
├── pageindex-service/              # 🤖 PageIndex microservice
│   ├── server.py                   #    FastAPI wrapper: /index, /retrieve, /health
│   ├── Dockerfile                  #    Container build
│   ├── pyproject.toml              #    Python project metadata
│   ├── requirements-srv.txt        #    Python dependencies
│   ├── LICENSE
│   └── pageindex/                  #    Core PageIndex library
│       ├── page_index.py           #    Tree builder algorithm
│       ├── page_index_md.py        #    Markdown/text variant
│       ├── retrieve.py             #    Retrieval logic
│       ├── client.py               #    API client
│       ├── config.yaml             #    LLM model config (gpt-5.4-nano)
│       └── utils.py                #    LLM calls + rate limit handling
│
├── app/                            # 🚀 Main application
│   ├── Dockerfile                  #    Container build
│   ├── pyproject.toml              #    Python project metadata
│   ├── requirements.txt            #    Python dependencies
│   └── src/
│       ├── main.py                 #    FastAPI entrypoint (port 8080)
│       ├── config.py               #    pydantic-settings + loguru config
│       ├── routers/
│       │   ├── ingest.py           #    POST /ingest/sec, POST /ingest/pdf
│       │   └── retrieve.py         #    POST /retrieve, GET /documents, etc.
│       ├── services/
│       │   ├── pageindex_client.py #    httpx client for PageIndex Service
│       │   ├── sec_ingestion.py    #    sec-api SDK wrapper
│       │   └── registry.py         #    Document metadata store
│       └── models/
│           ├── ingest.py           #    Pydantic schemas (ingestion)
│           └── retrieve.py         #    Pydantic schemas (retrieval)
│
├── data/                           # 💾 Shared Docker volume (gitignored)
│   ├── trees/                      #    PageIndex JSON trees
│   ├── pdfs/                       #    Cached filing PDFs
│   └── registry/                   #    Document metadata
│
├── docker-compose.yml              # 🐳 Orchestration
├── .env.example                    # 🔑 Environment template
├── .env                            # 🔑 Your keys (gitignored)
├── .gitignore
├── README.md                       # 📖 You are here
├── project.md                      # 📐 Architecture blueprint
├── step-by-step.md                 # 🧪 Step-by-step testing guide
└── self-host-pageindex.md          # 📘 PageIndex self-hosting guide
```

---

## 📋 Prerequisites

| Tool | Version | Check |
|------|---------|-------|
| **Docker** | 24+ | `docker --version` |
| **Docker Compose** | v2+ | `docker compose version` |
| **OpenAI API Key** | — | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| **SEC API Key** | — | [sec-api.io](https://sec-api.io) (free tier works) |

---

## 🔑 Environment Variables

Create a `.env` file from the template:

```bash
cp .env.example .env
```

Then fill in your keys:

```dotenv
# 🔮 LLM — PageIndex uses this for tree building and retrieval
# Supports any LiteLLM provider (OpenAI, Anthropic, etc.)
OPENAI_API_KEY=sk-your-key-here

# 📊 SEC API — for fetching filings from EDGAR
# Get a free key at https://sec-api.io
SEC_API_KEY=your-sec-api-key-here

# 📡 PageIndex Service URL (set automatically by Docker Compose)
# PAGEINDEX_URL=http://pageindex:8000
```

| Variable | Required | Purpose |
|----------|:--------:|---------|
| `OPENAI_API_KEY` | ✅ Yes | LLM API key for reasoning |
| `SEC_API_KEY` | ✅ Yes | SEC EDGAR data access |
| `PAGEINDEX_URL` | ❌ Auto | Internal service URL |

---

## 🚀 Quick Start

### 1. Clone and setup

```bash
git clone https://github.com/sourangshupal/pageindex-sec-rag.git
cd pageindex-sec-rag
cp .env.example .env
# Edit .env with your API keys
```

### 2. Build and start

```bash
docker compose up --build
```

Wait for both services to show **healthy** status. You'll see:

```
✔ Container pageindex-finance-pageindex-1  Healthy
✔ Container pageindex-finance-app-1        Started
```

### 3. Verify

```bash
curl http://localhost:8080/health
# → {"status":"ok"}
```

---

## 🔌 API Reference

### Base URLs

| Service | URL |
|---------|-----|
| App | `http://localhost:8080` |
| PageIndex (debug) | `http://localhost:8000` |

---

### `GET /health`

Health check for both services.

```bash
curl http://localhost:8080/health
```

**Response** `200 OK`
```json
{ "status": "ok" }
```

---

### `POST /ingest/sec`

Fetch and index SEC filings by ticker symbol.

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{
    "ticker": "AAPL",
    "form_type": "10-Q",
    "date_from": "2025-01-01",
    "date_to": "2025-06-30",
    "limit": 2
  }'
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `ticker` | string | `"AAPL"` | Stock ticker symbol |
| `form_type` | string | `"10-Q"` | `"10-K"` or `"10-Q"` |
| `date_from` | string | `null` | Start date `YYYY-MM-DD` |
| `date_to` | string | `null` | End date `YYYY-MM-DD` |
| `limit` | int | `2` | Max filings (1-10) |

**Response** `200 OK`
```json
{
  "ingested": [
    {
      "doc_id": "01JVC4KXYZ...",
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

> ⏱️ **Note**: Indexing a 10-Q (~50 pages) takes 2-4 minutes. 10-K filings (~100+ pages) take 5-10 minutes. Summary generation is sequential to stay within OpenAI TPM rate limits.

---

### `POST /ingest/pdf`

Upload and index a local PDF file directly (no SEC API key needed).

```bash
curl -X POST http://localhost:8080/ingest/pdf \
  -F 'file=@/path/to/your-document.pdf'
```

**Response** `200 OK`
```json
{
  "doc_id": "01JVC4KXYZ...",
  "filename": "your-document.pdf",
  "nodes": 12,
  "pages": 30,
  "status": "indexed"
}
```

> ⏱️ **Note**: Indexing time depends on page count and number of sections. Same rate limit rules apply as `/ingest/sec`.

---

### `POST /retrieve`

Ask a natural language question about indexed documents.

```bash
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What was the total net sales for the quarter?",
    "ticker": "AAPL",
    "form_type": "10-Q"
  }'
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `query` | string | *(required)* | Natural language question |
| `doc_id` | string | `null` | Query specific document |
| `ticker` | string | `null` | Auto-select by ticker |
| `form_type` | string | `null` | Auto-select by form type |

> 💡 If no `doc_id` is given, the system picks the most recent matching document by `ticker` and/or `form_type`. If none specified, it uses the most recently indexed document.

**Response** `200 OK`
```json
{
  "query": "What was the total net sales for the quarter?",
  "doc_id": "01JVC4KXYZ...",
  "ticker": "AAPL",
  "form_type": "10-Q",
  "answer": "Based on the document, total net sales for the quarter ended March 29, 2025 were $95.3 billion, compared to $90.8 billion in the same quarter last year.",
  "source_pages": "5-7"
}
```

---

### `GET /documents`

List all indexed documents, with optional filters.

```bash
curl http://localhost:8080/documents
curl "http://localhost:8080/documents?ticker=AAPL&form_type=10-Q"
```

**Response** `200 OK`
```json
{
  "total": 2,
  "documents": [
    {
      "doc_id": "01JVC4KXYZ...",
      "filename": "AAPL-10-Q-2025-05-01.pdf",
      "ticker": "AAPL",
      "form_type": "10-Q",
      "period_of_report": "2025-03-29",
      "filed_at": "2025-05-01",
      "source": "sec_api",
      "created_at": "2026-05-14T08:30:00Z"
    }
  ]
}
```

---

### `GET /documents/{doc_id}`

Get metadata for a specific document.

```bash
curl http://localhost:8080/documents/01JVC4KXYZ...
```

---

### `DELETE /documents/{doc_id}`

Remove a document and its index.

```bash
curl -X DELETE http://localhost:8080/documents/01JVC4KXYZ...
```

**Response** `200 OK`
```json
{ "status": "deleted", "doc_id": "01JVC4KXYZ..." }
```

---

## 📖 Usage Examples

### Complete workflow

```bash
# 1️⃣  Ingest Apple's Q1 and Q2 2025 10-Q filings
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","form_type":"10-Q","limit":2}'

# 2️⃣  Check what we have
curl http://localhost:8080/documents

# 3️⃣  Ask about revenue
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What was the total revenue and net income?","ticker":"AAPL"}'

# 4️⃣  Ask about risk factors
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What are the key risk factors mentioned?","ticker":"AAPL"}'

# 5️⃣  Ask about a specific quarter
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What was the operating income for the Products segment?","ticker":"AAPL","form_type":"10-Q"}'
```

### Ingest a 10-K annual report

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{
    "ticker": "MSFT",
    "form_type": "10-K",
    "date_from": "2024-01-01",
    "date_to": "2024-12-31",
    "limit": 1
  }'
```

### Clean up

```bash
# Remove a specific document
curl -X DELETE http://localhost:8080/documents/01JVC4KXYZ...

# Reset everything
docker compose down -v
```

---

## 📝 Logging

The application uses **Loguru** for structured, colorful logging. Every request, API call, and error is tracked.

### View logs in real-time

```bash
# All services
docker compose logs -f

# Just the app
docker compose logs -f app

# Just PageIndex
docker compose logs -f pageindex

# Last 100 lines
docker compose logs --tail 100 app
```

### Log format

```
2026-05-14 03:26:03.724 | WARNING  | src.routers.retrieve:retrieve:47 | Retrieve called but no documents indexed
2026-05-14 03:26:03.706 | INFO     | src.main:log_requests:20 | Completed GET /documents → 200
2026-05-14 03:25:39.811 | INFO     | src.config:<module>:41 | Loading application configuration
```

### Log destinations

| Location | Level | Purpose |
|----------|-------|---------|
| `stderr` (docker logs) | INFO | Real-time monitoring |
| `/tmp/pageindex/service.log` | DEBUG | PageIndex detailed logs |
| `/data/app.log` | DEBUG | App detailed logs |

> 💡 Log files rotate at 10 MB and are kept for 3-5 days.

---

## 🖥️ Commands Reference

```bash
# ── Build ──────────────────────────────────────────────

docker compose build              # Build both images
docker compose build pageindex    # Build PageIndex only
docker compose build app          # Build app only

# ── Start / Stop ───────────────────────────────────────

docker compose up                 # Start (attached, see logs)
docker compose up -d              # Start (detached)
docker compose up --build         # Rebuild and start
docker compose down               # Stop containers, keep data
docker compose down -v            # Stop + delete all data

# ── Logs ───────────────────────────────────────────────

docker compose logs -f            # Tail all logs
docker compose logs -f app        # Tail app logs
docker compose logs --tail 50 app # Last 50 lines

# ── Health ─────────────────────────────────────────────

curl http://localhost:8080/health # App health
curl http://localhost:8000/health # PageIndex health

# ── Services ───────────────────────────────────────────

docker compose ps                 # List running containers
docker compose restart app        # Restart app service
docker compose exec app /bin/bash # Shell into app container
```

---

## 🧰 Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Framework** | FastAPI 0.136 | HTTP API (both services) |
| **Server** | Uvicorn 0.46 | ASGI server |
| **RAG Engine** | PageIndex (OSS) | Tree-based document indexing & retrieval |
| **LLM Proxy** | LiteLLM 1.83 | Multi-provider LLM calls |
| **SEC Data** | sec-api 1.0 | EDGAR search + filing download |
| **PDF Gen** | WeasyPrint 68 | HTML → PDF conversion |
| **Container** | Docker + Compose | Multi-service orchestration |
| **Lang** | Python 3.12 | Core language |
| **Config** | pydantic-settings | `.env` configuration |
| **HTTP** | httpx | Async service-to-service calls |
| **Logging** | Loguru 0.7 | Structured application logging |
| **IDs** | python-ulid | Collision-safe document IDs |

---

## ❓ FAQ

<details>
<summary><strong>How long does ingestion take?</strong></summary>
A 10-Q (~50 pages) takes 2-4 minutes. A 10-K (~100+ pages) takes 5-10 minutes. Summary generation is fully sequential (one node at a time) to stay within OpenAI TPM rate limits — this is intentional, not a bug.
</details>

<details>
<summary><strong>What if a filing is HTML instead of PDF?</strong></summary>
The app detects HTML content and automatically converts it to PDF using WeasyPrint before sending to PageIndex. Both `text/html` and older SEC HTML formats are handled.
</details>

<details>
<summary><strong>Can I use Anthropic Claude instead of OpenAI?</strong></summary>
Yes. PageIndex uses LiteLLM under the hood. Set `ANTHROPIC_API_KEY` in your `.env` and the system auto-detects the provider. See `pageindex-service/pageindex/config.yaml` to change the model.
</details>

<details>
<summary><strong>How is this different from traditional RAG?</strong></summary>
Traditional RAG chunks documents and uses vector similarity. PageIndex builds a hierarchical tree (like a table of contents) and uses LLM reasoning to decide which sections to read — more accurate for structured documents, fully explainable, and no embeddings needed.
</details>

<details>
<summary><strong>Where is the data stored?</strong></summary>
Everything lives on the local filesystem via a Docker volume. Trees are at `/data/trees/`, PDFs at `/data/pdfs/`, and metadata at `/data/registry/registry.json`. No database required.
</details>

<details>
<summary><strong>How do I reset everything?</strong></summary>
```bash
docker compose down -v   # Stops containers + deletes the data volume
docker compose up --build # Fresh start
```
</details>

<details>
<summary><strong>Can I query across multiple documents at once?</strong></summary>
Currently, each query targets one document. To compare across quarters, query each separately and compare results. Multi-document retrieval is on the roadmap.
</details>

<details>
<summary><strong>What form types work best?</strong></summary>
Use <code>8-K</code> for the smallest filings (2-5 pages, fastest to index — good for testing). Use <code>10-Q</code> for quarterly reports (~50-80 pages). Use <code>10-K</code> for annual reports (100+ pages, slowest).
</details>

<details>
<summary><strong>Can I upload my own PDFs without using the SEC API?</strong></summary>
Yes. Use <code>POST /ingest/pdf</code> at <code>http://localhost:8080/docs</code> to upload any PDF directly. No SEC API key needed for manual uploads.
</details>

---

## 🤝 Contributing

This project is designed as a teaching tool for beginners and intermediate developers learning about RAG systems.

### Ways to contribute

- 🐛 **Report bugs** via GitHub Issues
- 💡 **Suggest features** — what SEC filing types or companies would be useful?
- 📝 **Improve docs** — typos, clarifications, examples
- 🔧 **Submit PRs** — keep it simple and well-tested

### Before submitting

1. Ensure `docker compose build` succeeds
2. Test with `docker compose up` and a quick curl to `/health`
3. Follow the existing code style (type annotations, 100-char lines)

---

<p align="center">
  <sub>Built with ❤️ using Python, FastAPI, Docker & PageIndex</sub>
</p>
