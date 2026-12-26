<p align="center">
  <h1 align="center">📊 SEC Financial RAG</h1>
  <p align="center">
    <strong>Vectorless RAG for SEC filings powered by PageIndex</strong>
  </p>
  <p align="center">
    Query 10-K, 10-Q and 8-K filings using natural language — <em>no vector database, no chunking</em>
  </p>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12+-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/fastapi-0.168-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/streamlit-1.69-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/docker-29.4-2496ED?logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/status-stable-brightgreen" alt="Status">
</p>

---

## 📖 Table of Contents

- [What is this?](#-what-is-this)
- [How It Works](#-how-it-works)
- [Architecture](#-architecture)
- [Student Walkthrough: Zero to First Answer](#-student-walkthrough-zero-to-first-answer)
- [The Web UI (Streamlit)](#-the-web-ui-streamlit)
- [API Reference](#-api-reference)
- [Directory Structure](#-directory-structure)
- [Prerequisites](#-prerequisites)
- [Environment Variables](#-environment-variables)
- [Usage Examples (cURL)](#-usage-examples-curl)
- [Logging](#-logging)
- [Commands Reference](#-commands-reference)
- [Troubleshooting](#-troubleshooting)
- [Tech Stack](#-tech-stack)
- [FAQ](#-faq)

---

## 🤔 What is this?

**SEC Financial RAG** is a retrieval-augmented generation system that lets you ask natural language questions about SEC financial documents (10-K annual reports, 10-Q quarterly reports, 8-K current reports) and get accurate, sourced answers — without any vector database or document chunking. 

Use Doc https://s1.q4cdn.com/806093406/files/doc_financials/2025/ar/Nike-Inc-2025_10K.pdf for testing PageIndex.

It uses **[PageIndex](https://pageindex.ai)** — an open-source vectorless RAG framework that builds a hierarchical tree index from a PDF (like a table of contents, with an LLM-written summary per section) and uses LLM reasoning to navigate it, just like a human would scan a document.

> 🎯 **Use case**: "What was Microsoft's revenue last quarter?" → fetches the latest 10-Q from SEC EDGAR → indexes it → the LLM scans the tree, reads the right pages, and answers with page references.

Built as a **teaching tool**: every layer is small enough to read, and the included Streamlit UI lets you *see* the tree the LLM reasons over.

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

1. **Ingest** — Fetch filings from SEC EDGAR via `sec-api` (or upload a PDF), convert HTML to PDF if needed.
2. **Index** — PageIndex reads the PDF and builds a hierarchical tree: sections, page ranges, and a one-paragraph LLM summary per node.
3. **Query** — Your question goes to the LLM twice: first it looks at the tree and *decides which pages to read*, then it reads those pages and writes the answer.
4. **Retrieve** — Answer + exact source pages. No hallucinated chunk boundaries.

---

## 🏗️ Architecture

Three containers, one command:

```
                        ┌──────────────────────────────┐
                        │   Browser — Streamlit UI      │
                        │   http://localhost:8501       │
                        └──────────────┬───────────────┘
                                       │ HTTP :8080
                                       ▼
┌─────────────────────────────────────────────────────────┐
│               App Service (FastAPI)                      │
│                                                         │
│   POST /ingest/sec        ← Fetch + index SEC filings   │
│   POST /ingest/pdf        ← Upload + index local PDF    │
│   POST /retrieve          ← Natural language query      │
│   GET  /documents         ← List indexed documents      │
│   GET  /documents/id      ← Document metadata           │
│   GET  /documents/id/tree ← PageIndex tree + page text  │
│   DELETE /documents/id    ← Remove document             │
└─────────────────────────────┬───────────────────────────┘
                              │ HTTP :8000
                              ▼
┌─────────────────────────────────────────────────────────┐
│            PageIndex Service (FastAPI)                   │
│                                                         │
│   POST /index      ← PDF → hierarchical tree            │
│   POST /retrieve   ← tree + query → reasoned answer     │
│   GET  /health     ← Liveness check                     │
└─────────────────────────────┬───────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────┐
│              Shared Volume: /data                        │
│                                                         │
│   /data/trees/{id}.json       ← PageIndex trees         │
│   /data/pdfs/{id}.pdf         ← Cached filing PDFs      │
│   /data/registry/registry.json ← Document metadata      │
└─────────────────────────────────────────────────────────┘
```

The UI and cURL are just two different clients of the same App API — everything you can do in the UI, you can script.

---

## 🎓 Student Walkthrough: Zero to First Answer

> Goal: go from a fresh clone to a sourced answer in about 15 minutes of *your* time
> (the pipeline itself needs 1–15 minutes per document — indexing is LLM-bound).

### Step 0 — Prerequisites

| Tool | Check |
|------|-------|
| Docker 24+ | `docker --version` |
| Docker Compose v2+ | `docker compose version` |
| OpenAI API key | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| SEC API key (free tier is fine) | [sec-api.io](https://sec-api.io) |

### Step 1 — Configure

```bash
git clone https://github.com/sourangshupal/pageindex-sec-rag.git
cd pageindex-sec-rag
cp .env.example .env
# Edit .env and paste your two keys:
#   OPENAI_API_KEY=sk-...
#   SEC_API_KEY=...
```

### Step 2 — Build and start

```bash
docker compose up --build -d
docker compose ps          # all three services should be Up (healthy)
```

### Step 3 — Health check

```bash
curl http://localhost:8080/health     # → {"status":"ok"}
curl http://localhost:8000/health     # → {"status":"ok"}
curl http://localhost:8501/_stcore/health   # → 200 (blank body)
```

### Step 4 — Ingest your first filing (start with an 8-K — smallest and fastest)

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","form_type":"8-K","limit":1}'
```

⏱ **~1 minute.** You should get `"status":"indexed"` and a `doc_id`. If you get an error, see [Troubleshooting](#-troubleshooting).

### Step 5 — See what's indexed

```bash
curl http://localhost:8080/documents
```

### Step 6 — Ask a question

```bash
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"Who signed the 8-K and on what date?","ticker":"AAPL","form_type":"8-K"}'
```

→ An answer plus `"source_pages"` — the exact pages it came from. Open the PDF in
`/data/pdfs/` (via `docker compose cp app:/data/pdfs/<file> .`) and check: the
answer is really there.

### Step 7 — See the tree (the interesting part)

```bash
DOC_ID=$(curl -s http://localhost:8080/documents | python3 -c "import json,sys; print(json.load(sys.stdin)['documents'][0]['doc_id'])")
curl -s http://localhost:8080/documents/$DOC_ID/tree | python3 -m json.tool | head -50
```

Each node has a `title`, `start_index`/`end_index` (page range), and an LLM-written
`summary`. That is the entire "index" — no embeddings anywhere.

### Step 8 — Open the web UI

Open **http://localhost:8501** — ingest, ask questions, and explore the tree
interactively. Then continue to a 10-Q (⏱ 8–15 min) or 10-K (⏱ 15–30 min):

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"MSFT","form_type":"10-Q","limit":1}'
```

---

## 🖥️ The Web UI (Streamlit)

The UI (`ui/`) is a teaching companion around the same API:

1. **Ingest** — SEC tab (ticker + form type) or PDF upload. Long ingestions show a
   spinner; timings are displayed up front so nobody thinks it hung.
2. **Document picker** — select any indexed document; metadata shown at a glance.
3. **Ask a question** — rendered answer with its source-page citation.
4. **Tree explorer** — the PageIndex tree as collapsible nodes: title, page range,
   and the LLM summary per section. Every node can expand to show the **raw text of
   the pages it covers** — students can verify exactly what content backs each node.
   A raw-JSON view is included for inspection.

Run it with everything else via `docker compose up`, or standalone against a
locally running app:

```bash
cd ui
APP_URL=http://localhost:8080 uv run streamlit run app.py
```

---

## 🔌 API Reference

### Base URLs

| Service | URL |
|---------|-----|
| App | `http://localhost:8080` |
| PageIndex (debug) | `http://localhost:8000` |
| Streamlit UI | `http://localhost:8501` |

### `GET /health`

```bash
curl http://localhost:8080/health        # → {"status":"ok"}
```

### `POST /ingest/sec`

Fetch and index SEC filings by ticker.

```bash
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","form_type":"10-Q","date_from":"2025-01-01","date_to":"2025-06-30","limit":2}'
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `ticker` | string | `"AAPL"` | Stock ticker symbol |
| `form_type` | string | `"10-Q"` | `"10-K"`, `"10-Q"` or `"8-K"` |
| `date_from` | string | `null` | Start date `YYYY-MM-DD` |
| `date_to` | string | `null` | End date `YYYY-MM-DD` |
| `limit` | int | `2` | Max filings (1–10) |

**Response** `200 OK`
```json
{
  "ingested": [
    {
      "doc_id": "01MAS53DA...",
      "ticker": "MSFT",
      "form_type": "10-Q",
      "period_of_report": "2026-09-30",
      "filed_at": "2026-10-28T16:07:39-04:00",
      "accession_no": "0001193125-26-436133",
      "status": "indexed"
    }
  ],
  "errors": []
}
```

> ⏱ **Indexing time** (LLM-bound, one node summary at a time to respect rate limits):
> 8-K ≈ 1 min · 10-Q ≈ 8–15 min · 10-K ≈ 15–30 min. The HTTP call stays open the
> whole time (app-side timeout is 40 min); watch `docker compose logs -f app` for progress.

### `POST /ingest/pdf`

Upload and index a local PDF (no SEC API key needed).

```bash
curl -X POST http://localhost:8080/ingest/pdf \
  -F 'file=@/path/to/your-document.pdf'
```

**Response** `200 OK`
```json
{"doc_id":"01MAS2BE...","filename":"your-document.pdf","nodes":2,"pages":10,"status":"indexed"}
```

### `POST /retrieve`

Ask a natural language question.

```bash
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What was the total revenue and net income?","ticker":"AAPL","form_type":"8-K"}'
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `query` | string | *(required)* | Natural language question |
| `doc_id` | string | `null` | Query a specific document |
| `ticker` | string | `null` | Auto-select most recent matching document |
| `form_type` | string | `null` | Combine with `ticker` |

**Response** `200 OK`
```json
{
  "query": "What was the total revenue and net income?",
  "doc_id": "01MAS53DA...",
  "ticker": "MSFT",
  "form_type": "10-Q",
  "answer": "For the quarter ended September 30, 2026, Microsoft reported total revenue of $92,279 million and net income of $36,629 million.",
  "source_pages": "4-5"
}
```

### `GET /documents`

```bash
curl "http://localhost:8080/documents"                 # all
curl "http://localhost:8080/documents?ticker=AAPL"     # filtered
```

**Response** `200 OK`
```json
{
  "total": 1,
  "documents": [
    {
      "doc_id": "01MAS53DA...",
      "filename": "MSFT-10-Q-2026-10-28T16:07:39-04:00.pdf",
      "ticker": "MSFT",
      "form_type": "10-Q",
      "period_of_report": "2026-09-30",
      "filed_at": "2026-10-28T16:07:39-04:00",
      "source": "sec_api",
      "created_at": "2026-12-26T12:34:43.243105+00:00"
    }
  ]
}
```

### `GET /documents/{doc_id}`

Metadata for one document.

### `GET /documents/{doc_id}/tree`

The full PageIndex tree (titles, page ranges, per-node summaries) plus the
extracted text of every page. This is exactly the payload the retrieval LLM reasons
over — and what the UI's tree explorer renders.

```bash
curl http://localhost:8080/documents/01MAS53DA.../tree
```

**Response** `200 OK`
```json
{
  "doc_id": "01MAS53DA...",
  "tree": [
    {
      "title": "UNITED STATES SECURITIES AND EXCHANGE COMMISSION ...",
      "node_id": "0000",
      "start_index": 1,
      "end_index": 5,
      "summary": "The document is a Form 10-Q quarterly report filed by Microsoft ...",
      "nodes": [ ... ]
    }
  ],
  "pages": [{"page": 1, "content": "..."}]
}
```

### `DELETE /documents/{doc_id}`

Remove a document, its tree, and its cached PDF.

```bash
curl -X DELETE http://localhost:8080/documents/01MAS53DA...
# → {"status":"deleted","doc_id":"01MAS53DA..."}
```

---

## 📁 Directory Structure

```
pageindex-sec-rag/
│
├── pageindex-service/              # 🤖 PageIndex microservice
│   ├── server.py                   #    FastAPI wrapper: /index, /retrieve, /health
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── requirements-srv.txt
│   └── pageindex/                  #    Core PageIndex library (from VectifyAI/PageIndex)
│       ├── page_index.py           #    Tree builder (uses PyMuPDF for text extraction)
│       ├── retrieve.py
│       ├── utils.py                #    LLM calls + rate-limit-safe retries
│       └── config.yaml             #    LLM model config (gpt-5.4-nano)
│
├── app/                            # 🚀 Main application (FastAPI, port 8080)
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── src/
│       ├── main.py
│       ├── config.py               #    pydantic-settings + loguru
│       ├── routers/
│       │   ├── ingest.py           #    POST /ingest/sec, POST /ingest/pdf
│       │   └── retrieve.py         #    POST /retrieve, GET /documents, /tree, DELETE
│       ├── services/
│       │   ├── pageindex_client.py #    httpx client for PageIndex Service
│       │   ├── sec_ingestion.py    #    sec-api SDK wrapper
│       │   └── registry.py         #    JSON document registry
│       └── models/                 #    Pydantic schemas
│
├── ui/                             # 🖥️ Streamlit teaching UI (port 8501)
│   ├── app.py                      #    Ingest, query, tree explorer
│   ├── Dockerfile
│   └── requirements.txt
│
├── data/                           # 💾 Shared Docker volume (gitignored)
│   ├── trees/  ·  pdfs/  ·  registry/
│
├── docker-compose.yml              # 🐳 Three services, one command
├── .env.example
├── .gitignore
├── README.md                       # 📖 You are here
├── project.md                      # 📐 Architecture blueprint
├── step-by-step.md                 # 🧪 Extended testing guide (10-Q/10-K question banks)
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

Create `.env` from the template and fill in your keys:

```bash
cp .env.example .env
```

```dotenv
# 🔮 LLM — PageIndex uses this for tree building and retrieval
# Supports any LiteLLM provider (OpenAI, Anthropic, etc.)
OPENAI_API_KEY=sk-your-key-here

# 📊 SEC API — for fetching filings from EDGAR
SEC_API_KEY=your-sec-api-key-here
```

| Variable | Required | Purpose |
|----------|:--------:|---------|
| `OPENAI_API_KEY` | ✅ Yes | LLM API key for reasoning |
| `SEC_API_KEY` | ✅ Yes | SEC EDGAR data access (not needed for `/ingest/pdf`) |
| `PAGEINDEX_URL` | ❌ Auto | Internal service URL, set by Docker Compose |
| `APP_URL` | ❌ Auto | App URL for the UI, set by Docker Compose |

To use Anthropic instead of OpenAI, set `ANTHROPIC_API_KEY` in `.env` and change
`model:` in `pageindex-service/pageindex/config.yaml` (e.g. `anthropic/claude-sonnet-4-6`).

---

## 📖 Usage Examples (cURL)

### Complete workflow

```bash
# 1️⃣  Ingest Apple's latest 8-K (fast — good first document)
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","form_type":"8-K","limit":1}'

# 2️⃣  Ingest Microsoft's latest 10-Q (slow — 8–15 min, run in background)
curl -X POST http://localhost:8080/ingest/sec \
  -H "Content-Type: application/json" \
  -d '{"ticker":"MSFT","form_type":"10-Q","limit":1}'

# 3️⃣  Check what's indexed
curl http://localhost:8080/documents

# 4️⃣  Ask about revenue
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What was the total revenue and net income?","ticker":"MSFT","form_type":"10-Q"}'

# 5️⃣  Ask about risk factors
curl -X POST http://localhost:8080/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"What are the key risk factors mentioned?","ticker":"MSFT"}'

# 6️⃣  Pull the tree and pretty-print the first two levels
DOC_ID=$(curl -s http://localhost:8080/documents | python3 -c "import json,sys; print(json.load(sys.stdin)['documents'][0]['doc_id'])")
curl -s http://localhost:8080/documents/$DOC_ID/tree | python3 -m json.tool | head -80
```

### Upload your own PDF (no SEC key needed)

```bash
curl -X POST http://localhost:8080/ingest/pdf \
  -F 'file=@/path/to/annual-report.pdf'
```

### Clean up

```bash
curl -X DELETE http://localhost:8080/documents/01MAS53DA...   # one document
docker compose down                  # stop containers, keep data
docker compose down -v               # stop + delete all indexed data
```

---

## 📝 Logging

Structured, colorful logs via **Loguru** on every request.

```bash
docker compose logs -f              # all services
docker compose logs -f app          # app only
docker compose logs -f pageindex    # PageIndex only
docker compose logs --tail 100 app  # last 100 lines
```

Log format:

```
2026-12-26 12:25:56.703 | INFO  | server:index_pdf:79 | Tree built: 1 top-level nodes
2026-12-26 12:26:03.706 | INFO  | src.main:log_requests:20 | Completed GET /documents → 200
```

During ingestion, watch for: `Searching SEC EDGAR` → `Downloaded filing` →
`HTML to PDF conversion successful` → `Tree built: N top-level nodes` →
`Document registered`. During retrieval: `LLM selected pages: 4-5` →
`Retrieval complete`.

---

## 🖥️ Commands Reference

```bash
# ── Build ──────────────────────────────────────────────
docker compose build              # build all three images
docker compose build app          # rebuild one service

# ── Start / Stop ───────────────────────────────────────
docker compose up -d              # start everything (detached)
docker compose up --build         # rebuild and start
docker compose down               # stop, keep data
docker compose down -v            # stop + delete all data

# ── Logs / Status ──────────────────────────────────────
docker compose logs -f            # tail all logs
docker compose ps                 # service status

# ── Health ─────────────────────────────────────────────
curl http://localhost:8080/health
curl http://localhost:8000/health
curl http://localhost:8501/_stcore/health

# ── Shell access ───────────────────────────────────────
docker compose exec app /bin/bash
docker compose exec pageindex /bin/bash
```

---

## 🩺 Troubleshooting

| Symptom | Cause / Fix |
|---------|-------------|
| `"Incorrect API key provided"` in pageindex logs | `OPENAI_API_KEY` in `.env` is invalid or expired — replace it, then `docker compose up -d --force-recreate` |
| `SEC_API_KEY not configured` | `.env` missing or key not filled in |
| `/ingest/sec` returns `"Failed to process filing"` after ~15–40 min | Usually an OpenAI rate limit or transient failure — retry; check `docker compose logs pageindex` |
| `No matching documents found` on retrieve | Nothing ingested yet, or wrong ticker filter |
| Ingestion seems stuck | It's not — 10-Q/10-K indexing is LLM-bound. Check progress: `docker compose logs -f pageindex` and look for `Tree built` |
| UI shows "Cannot reach the app service" | App container not healthy: `docker compose ps` and `docker compose logs app` |
| Port already in use | `lsof -i :8080` (or `:8000`/`:8501`) and stop the conflicting process |
| "Cannot connect to Docker daemon" | Start Docker Desktop (`open -a Docker` on macOS) |
| Full reset | `docker compose down -v && docker compose up --build -d` |

---

## 🧰 Tech Stack

Versions pinned as of December 2026.

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Framework** | FastAPI 0.168 | HTTP API (app + PageIndex service) |
| **Server** | Uvicorn 0.58 | ASGI server |
| **RAG Engine** | PageIndex (OSS) | Tree-based indexing & retrieval |
| **LLM Proxy** | LiteLLM 1.115 | Multi-provider LLM calls |
| **SEC Data** | sec-api 1.0.36 | EDGAR search + filing download |
| **PDF Gen** | WeasyPrint 70 | HTML → PDF for SEC HTML filings |
| **PDF Text** | PyMuPDF 2.3 | PDF text extraction (clean output on converted filings) |
| **UI** | Streamlit 1.69 | Teaching interface + tree explorer |
| **Container** | Docker + Compose | Three-service orchestration |
| **Lang** | Python 3.12 | Core language |
| **Config** | pydantic-settings 2.16 | `.env` configuration |
| **HTTP** | httpx 0.29 | Async service-to-service calls |
| **Logging** | Loguru 0.8 | Structured logging |
| **IDs** | python-ulid 4.2 | Collision-safe document IDs |

---

## ❓ FAQ

<details>
<summary><strong>How long does ingestion take?</strong></summary>
LLM-bound: 8-K ≈ 1 min, 10-Q ≈ 8–15 min, 10-K ≈ 15–30 min. Node summaries are
generated fully sequentially (one at a time, with a pause between calls) to stay
within OpenAI rate limits — this is intentional, not a bug. The HTTP request
stays open for up to 40 minutes; use the UI spinner or <code>docker compose logs -f</code>
to watch progress.
</details>

<details>
<summary><strong>What if a filing is HTML instead of PDF?</strong></summary>
Most SEC filings are HTML. The app detects it and converts to PDF with WeasyPrint
before indexing — text is extracted with PyMuPDF, which handles converted filings
cleanly.
</details>

<details>
<summary><strong>Can I use Anthropic Claude instead of OpenAI?</strong></summary>
Yes. PageIndex uses LiteLLM. Set <code>ANTHROPIC_API_KEY</code> in your <code>.env</code> and change
<code>model:</code> in <code>pageindex-service/pageindex/config.yaml</code>.
</details>

<details>
<summary><strong>How is this different from traditional RAG?</strong></summary>
Traditional RAG chunks documents and uses vector similarity. PageIndex builds a
hierarchical tree (like a table of contents, with summaries) and the LLM decides
which sections to read — more accurate for structured documents, fully explainable,
and you can inspect the whole index with <code>GET /documents/{id}/tree</code> or in the UI.
</details>

<details>
<summary><strong>Where is the data stored?</strong></summary>
On a local Docker volume: <code>/data/trees/</code>, <code>/data/pdfs/</code>, <code>/data/registry/registry.json</code>.
No database required.
</details>

<details>
<summary><strong>Can I query across multiple documents at once?</strong></summary>
Each query targets one document (pick by <code>doc_id</code>, or let ticker/form_type
auto-select the most recent). Compare across quarters by querying each in turn.
</details>

<details>
<summary><strong>Which form type should I start with?</strong></summary>
<code>8-K</code> — smallest (2–5 pages), indexes in about a minute. Then <code>10-Q</code> (~50–100 pages),
then <code>10-K</code> (100+ pages).
</details>

---

## 🤝 Contributing

This project is designed as a teaching tool for beginners and intermediate
developers learning about RAG systems.

- 🐛 Report bugs via GitHub Issues
- 💡 Suggest features — what filing types or companies would be useful?
- 📝 Improve docs — typos, clarifications, examples
- 🔧 Submit PRs — keep it simple and well-tested

Before submitting: `docker compose build` succeeds, `docker compose up -d` starts
all three services healthy, and `curl localhost:8080/health` returns `{"status":"ok"}`.

---

<p align="center">
  <sub>Built with ❤️ using Python, FastAPI, Streamlit, Docker & PageIndex</sub>
</p>
