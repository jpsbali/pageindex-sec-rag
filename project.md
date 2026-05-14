# SEC Financial RAG — Project Architecture

A vectorless, reasoning-based RAG system for SEC financial documents (10-K, 10-Q) using self-hosted PageIndex, FastAPI, and the sec-api Python SDK.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [System Architecture](#system-architecture)
3. [Directory Structure](#directory-structure)
4. [Service Breakdown](#service-breakdown)
   - [PageIndex Service](#1-pageindex-service)
   - [Main Application Service](#2-main-application-service)
5. [Data Ingestion Flows](#data-ingestion-flows)
   - [Flow A: Direct PDF Upload](#flow-a-direct-pdf-upload)
   - [Flow B: SEC API Ingestion](#flow-b-sec-api-ingestion)
6. [API Endpoint Design](#api-endpoint-design)
7. [Data Storage Strategy](#data-storage-strategy)
8. [Docker Compose Setup](#docker-compose-setup)
9. [Package Management with uv](#package-management-with-uv)
10. [Environment Variables](#environment-variables)
11. [Key Library Versions](#key-library-versions)
12. [Implementation Notes for OpenCode](#implementation-notes-for-opencode)

---

## Project Overview

This system provides two data ingestion paths and a unified retrieval API:

| Ingestion Path | Source | How |
|---|---|---|
| Direct PDF Upload | User uploads any PDF | Multipart POST → PageIndex tree |
| SEC API Ingestion | EDGAR via `sec-api` SDK | Ticker + form type → fetch → PageIndex tree |

Both paths produce a **PageIndex JSON tree** stored on disk. The retrieval API accepts a natural language query and returns reasoning-based results — no vector database, no chunking.

---

## System Architecture

```
┌──────────────────────────────────────────────────────────┐
│                    Client / User                          │
└───────────────────┬──────────────────────────────────────┘
                    │  HTTP
                    ▼
┌──────────────────────────────────────────────────────────┐
│              Main Application Service                     │
│               (FastAPI  •  port 8080)                    │
│                                                          │
│  ┌─────────────────┐    ┌──────────────────────────────┐ │
│  │  Ingestion Layer│    │      Retrieval Layer          │ │
│  │                 │    │                               │ │
│  │  POST /ingest/  │    │  POST /retrieve               │ │
│  │     pdf         │    │  POST /retrieve/batch         │ │
│  │  POST /ingest/  │    │  GET  /documents              │ │
│  │     sec         │    │  GET  /documents/{id}         │ │
│  └────────┬────────┘    └──────────────┬────────────────┘ │
│           │                            │                  │
└───────────┼────────────────────────────┼──────────────────┘
            │  HTTP                      │  HTTP
            ▼                            ▼
┌──────────────────────────────────────────────────────────┐
│             PageIndex Service                             │
│              (FastAPI  •  port 8000)                     │
│                                                          │
│   POST /index          →  build tree from PDF bytes      │
│   POST /retrieve       →  reason over tree + query       │
│   GET  /health         →  liveness check                 │
└──────────────────────────────────────────────────────────┘
            │
            ▼
┌──────────────────────────────────────────────────────────┐
│                  Shared Volume: /data                    │
│                                                          │
│  /data/trees/                                            │
│    {doc_id}.json        ← PageIndex tree (output)        │
│  /data/pdfs/                                             │
│    {doc_id}.pdf         ← raw PDFs (optional cache)      │
│  /data/registry/                                         │
│    registry.json        ← document metadata index        │
└──────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
sec-rag/
│
├── pageindex-service/              # Service 1: Self-hosted PageIndex
│   ├── Dockerfile
│   ├── pyproject.toml              # uv project file
│   ├── uv.lock
│   ├── server.py                   # FastAPI wrapper around PageIndex
│   └── pageindex/                  # cloned from VectifyAI/PageIndex
│       ├── page_index.py
│       ├── retrieve.py
│       ├── config.yaml
│       └── ...
│
├── app/                            # Service 2: Main Application
│   ├── Dockerfile
│   ├── pyproject.toml              # uv project file
│   ├── uv.lock
│   └── src/
│       ├── main.py                 # FastAPI app entrypoint
│       ├── config.py               # Settings via pydantic-settings
│       ├── routers/
│       │   ├── __init__.py
│       │   ├── ingest.py           # /ingest/pdf  and  /ingest/sec
│       │   └── retrieve.py         # /retrieve
│       ├── services/
│       │   ├── __init__.py
│       │   ├── pageindex_client.py # httpx client to call pageindex-service
│       │   ├── sec_ingestion.py    # sec-api SDK wrapper
│       │   └── registry.py         # document metadata management
│       ├── models/
│       │   ├── __init__.py
│       │   ├── ingest.py           # Pydantic request/response models
│       │   └── retrieve.py
│       └── utils/
│           ├── __init__.py
│           └── file_io.py
│
├── data/                           # Shared Docker volume
│   ├── trees/                      # PageIndex JSON trees
│   ├── pdfs/                       # Optional PDF cache
│   └── registry/                   # Document registry
│
├── docker-compose.yml
├── .env
├── .env.example
└── README.md
```

---

## Service Breakdown

### 1. PageIndex Service

**Purpose:** Thin FastAPI wrapper around the open-source PageIndex library. Receives PDF bytes, builds a hierarchical tree, runs reasoning-based retrieval on demand.

**Location:** `pageindex-service/`

**Key file — `server.py`:**

```python
# pageindex-service/server.py

import os
import tempfile
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from pageindex.page_index import PageIndex
from pageindex.retrieve import retrieve as pi_retrieve

app = FastAPI(title="PageIndex Service", version="1.0.0")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/index")
async def index_pdf(file: UploadFile = File(...)):
    """
    Accept a PDF, build a PageIndex tree, return JSON tree.
    """
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        contents = await file.read()
        tmp.write(contents)
        tmp_path = tmp.name

    try:
        pi = PageIndex()
        tree = pi.build(tmp_path)
        return JSONResponse(content=tree)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        os.unlink(tmp_path)


@app.post("/retrieve")
async def retrieve(payload: dict):
    """
    Run reasoning-based retrieval over a pre-built tree.

    Payload:
        {
          "tree": { ... },      # PageIndex JSON tree
          "query": "string"     # Natural language question
        }
    """
    tree = payload.get("tree")
    query = payload.get("query")

    if not tree or not query:
        raise HTTPException(status_code=400, detail="Both 'tree' and 'query' are required.")

    try:
        result = pi_retrieve(tree, query)
        return JSONResponse(content=result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

**`pageindex-service/pyproject.toml`:**

```toml
[project]
name = "pageindex-service"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi[standard]>=0.136.1",
    "uvicorn[standard]>=0.34.0",
    "python-multipart>=0.0.20",
    "pydantic>=2.11.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

**`pageindex-service/Dockerfile`:**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    gcc \
    libglib2.0-0 \
    libgl1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock* ./

# Install deps from lockfile
RUN uv sync --frozen --no-dev

# Copy PageIndex source (cloned from VectifyAI/PageIndex)
COPY pageindex/ ./pageindex/

# Copy requirements from PageIndex repo and install
COPY requirements.txt ./pageindex-requirements.txt
RUN uv pip install --system -r pageindex-requirements.txt

COPY server.py .

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

CMD ["uv", "run", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

### 2. Main Application Service

**Purpose:** Handles all business logic — PDF upload, SEC API ingestion, document registry, and retrieval by delegating to PageIndex Service.

**Location:** `app/`

---

#### `src/config.py`

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # PageIndex Service
    pageindex_url: str = "http://pageindex:8000"
    pageindex_timeout: int = 180  # seconds; large PDFs take time

    # SEC API
    sec_api_key: str

    # LLM (used by PageIndex service internally)
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None

    # Storage
    data_dir: str = "/data"
    trees_dir: str = "/data/trees"
    pdfs_dir: str = "/data/pdfs"
    registry_path: str = "/data/registry/registry.json"

    class Config:
        env_file = ".env"

settings = Settings()
```

---

#### `src/main.py`

```python
from fastapi import FastAPI
from src.routers import ingest, retrieve
from src.config import settings
import os

app = FastAPI(
    title="SEC Financial RAG API",
    version="1.0.0",
    description="Vectorless RAG over SEC filings using self-hosted PageIndex",
)

# Ensure data directories exist at startup
for path in [settings.trees_dir, settings.pdfs_dir, os.path.dirname(settings.registry_path)]:
    os.makedirs(path, exist_ok=True)

app.include_router(ingest.router, prefix="/ingest", tags=["Ingestion"])
app.include_router(retrieve.router, prefix="", tags=["Retrieval"])


@app.get("/health")
async def health():
    return {"status": "ok"}
```

---

#### `src/routers/ingest.py` — Router Design

Two endpoints:

```
POST /ingest/pdf
POST /ingest/sec
```

**`POST /ingest/pdf`**

- Accepts: `multipart/form-data` with a PDF file
- Streams PDF bytes to PageIndex Service `/index`
- Stores returned JSON tree at `/data/trees/{doc_id}.json`
- Registers document metadata in registry
- Returns: `{ doc_id, filename, status, created_at }`

**`POST /ingest/sec`**

- Accepts JSON body:
  ```json
  {
    "ticker": "AAPL",
    "form_type": "10-K",        // "10-K" | "10-Q"
    "date_from": "2024-01-01",  // optional
    "date_to": "2024-12-31",    // optional
    "limit": 1                  // how many filings to ingest
  }
  ```
- Uses `sec-api` → `QueryApi` to find filings
- Uses `sec-api` → `RenderApi` to download the filing HTML/PDF
- If HTML: convert to PDF in-memory (via `weasyprint` or `pdfkit`)
- Streams PDF to PageIndex Service `/index`
- Stores tree + metadata in registry
- Returns: `{ doc_ids: [...], filings_metadata: [...] }`

---

#### `src/routers/retrieve.py` — Router Design

```
POST /retrieve
GET  /documents
GET  /documents/{doc_id}
DELETE /documents/{doc_id}
```

**`POST /retrieve`**

- Accepts JSON body:
  ```json
  {
    "query": "What are the key risk factors?",
    "doc_id": "uuid-here",     // specific doc, OR
    "ticker": "AAPL",          // filter by ticker, OR
    "form_type": "10-K"        // filter by form type
  }
  ```
- Loads the relevant tree JSON from `/data/trees/`
- Calls PageIndex Service `POST /retrieve` with tree + query
- Returns: `{ answer, source_sections, page_refs, doc_id }`

**`GET /documents`**

- Returns paginated list of all ingested documents from registry
- Supports filter by `ticker`, `form_type`, `date_from`, `date_to`

**`GET /documents/{doc_id}`**

- Returns metadata and tree summary for a specific document

**`DELETE /documents/{doc_id}`**

- Removes tree JSON and registry entry

---

#### `src/services/sec_ingestion.py` — SEC API Wrapper

```python
# Uses sec-api Python SDK (pip install sec-api)
# Latest release: April 13, 2026
# Docs: https://sec-api.io/docs

from sec_api import QueryApi, RenderApi, ExtractorApi

class SECIngestionService:
    def __init__(self, api_key: str):
        self.query_api = QueryApi(api_key=api_key)
        self.render_api = RenderApi(api_key=api_key)
        self.extractor_api = ExtractorApi(api_key=api_key)

    def search_filings(
        self,
        ticker: str,
        form_type: str,           # "10-K" or "10-Q"
        date_from: str | None,
        date_to: str | None,
        limit: int = 1,
    ) -> list[dict]:
        """
        Query EDGAR for filings matching ticker + form type.
        Returns list of filing metadata dicts (includes linkToFilingDetails, filedAt, etc.)
        """
        date_filter = ""
        if date_from and date_to:
            date_filter = f" AND filedAt:[{date_from} TO {date_to}]"

        query = {
            "query": f'ticker:{ticker} AND formType:"{form_type}"{date_filter}',
            "from": "0",
            "size": str(limit),
            "sort": [{"filedAt": {"order": "desc"}}],
        }
        response = self.query_api.get_filings(query)
        return response.get("filings", [])

    def download_filing_as_bytes(self, filing_url: str) -> bytes:
        """
        Download the raw HTML/PDF of the filing.
        RenderApi.get_file() returns string (HTML) or bytes (PDF).
        For HTML filings: caller must convert to PDF before sending to PageIndex.
        """
        content = self.render_api.get_file(filing_url)
        if isinstance(content, str):
            content = content.encode("utf-8")
        return content

    def extract_section(self, filing_url: str, section_id: str) -> str:
        """
        Optionally extract a specific section (e.g. "1A" Risk Factors, "7" MD&A)
        for 10-K filings, or "part2item1a" for 10-Q.
        Useful for targeted ingestion of specific filing sections.

        10-K section IDs: 1, 1A, 1B, 2, 3, 4, 5, 6, 7, 7A, 8, 9, 9A, 9B, 10, 11, 12, 13, 14, 15
        10-Q section IDs: part1item1, part1item2, part1item3, part1item4,
                          part2item1, part2item1a, part2item2, part2item3,
                          part2item4, part2item5, part2item6
        """
        return self.extractor_api.get_section(filing_url, section_id, "text")
```

---

#### `src/services/pageindex_client.py` — PageIndex HTTP Client

```python
import httpx
from src.config import settings


class PageIndexClient:
    def __init__(self):
        self.base_url = settings.pageindex_url
        self.timeout = settings.pageindex_timeout

    async def build_tree(self, pdf_bytes: bytes, filename: str = "document.pdf") -> dict:
        """
        Send PDF bytes to PageIndex Service, get back JSON tree.
        """
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/index",
                files={"file": (filename, pdf_bytes, "application/pdf")},
            )
            response.raise_for_status()
            return response.json()

    async def retrieve(self, tree: dict, query: str) -> dict:
        """
        Run reasoning-based retrieval over a tree.
        """
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/retrieve",
                json={"tree": tree, "query": query},
            )
            response.raise_for_status()
            return response.json()
```

---

#### `src/services/registry.py` — Document Registry

Simple JSON-file-based registry that tracks ingested documents.

Schema per entry:

```json
{
  "doc_id": "uuid",
  "filename": "aapl-10k-2024.pdf",
  "ticker": "AAPL",
  "form_type": "10-K",
  "period_of_report": "2024-09-30",
  "filed_at": "2024-10-31",
  "accession_no": "0000320193-24-000123",
  "source": "sec_api",           // "sec_api" | "direct_upload"
  "tree_path": "/data/trees/{doc_id}.json",
  "created_at": "2026-05-14T08:00:00Z"
}
```

---

**`app/pyproject.toml`:**

```toml
[project]
name = "sec-rag-app"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi[standard]>=0.136.1",
    "uvicorn[standard]>=0.34.0",
    "python-multipart>=0.0.20",
    "pydantic>=2.11.0",
    "pydantic-settings>=2.9.1",
    "httpx>=0.28.1",
    "sec-api>=1.0.25",           # pip install sec-api  (latest: Apr 13, 2026)
    "weasyprint>=65.0",          # HTML → PDF conversion for SEC HTML filings
    "aiofiles>=24.1.0",
    "python-ulid>=3.0.0",        # collision-safe doc IDs
    "loguru>=0.7.3",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

**`app/Dockerfile`:**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    gcc \
    curl \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    libcairo2 \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev

COPY src/ ./src/

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8080/health || exit 1

CMD ["uv", "run", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

---

## Data Ingestion Flows

### Flow A: Direct PDF Upload

```
Client
  │
  │  POST /ingest/pdf
  │  Content-Type: multipart/form-data
  │  Body: file=<PDF bytes>
  ▼
Main App (ingest router)
  │
  ├─ validate file type (PDF only)
  ├─ generate doc_id (ULID)
  ├─ optionally cache PDF to /data/pdfs/{doc_id}.pdf
  │
  │  POST http://pageindex:8000/index
  │  Body: file=<PDF bytes>
  ▼
PageIndex Service
  │
  ├─ write PDF to temp file
  ├─ run PageIndex.build(tmp_path)
  ├─ return JSON tree
  ▼
Main App
  ├─ save tree → /data/trees/{doc_id}.json
  ├─ write entry to registry.json
  └─ return { doc_id, status: "indexed", filename }
```

### Flow B: SEC API Ingestion

```
Client
  │
  │  POST /ingest/sec
  │  Body: { ticker, form_type, date_from, date_to, limit }
  ▼
Main App (ingest router)
  │
  ├─ call SECIngestionService.search_filings()
  │       → QueryApi.get_filings() → filing metadata list
  │
  │  For each filing:
  ├─ call SECIngestionService.download_filing_as_bytes(filing_url)
  │       → RenderApi.get_file() → HTML or PDF bytes
  │
  ├─ if HTML: convert to PDF via weasyprint
  │
  ├─ generate doc_id (ULID)
  │
  │  POST http://pageindex:8000/index
  │  Body: file=<PDF bytes>
  ▼
PageIndex Service
  │
  ├─ build tree
  └─ return JSON tree
  ▼
Main App
  ├─ save tree → /data/trees/{doc_id}.json
  ├─ write entry to registry.json (with SEC metadata: ticker, form_type, period, accession_no)
  └─ return { doc_ids, filings_metadata }
```

---

## API Endpoint Design

### Ingestion Endpoints (`/ingest`)

| Method | Path | Description |
|---|---|---|
| `POST` | `/ingest/pdf` | Upload a PDF directly |
| `POST` | `/ingest/sec` | Ingest SEC filing(s) by ticker + form type |

**`POST /ingest/sec` — Request Body:**

```json
{
  "ticker": "AAPL",
  "form_type": "10-K",
  "date_from": "2024-01-01",
  "date_to": "2024-12-31",
  "limit": 1
}
```

**`POST /ingest/sec` — Response:**

```json
{
  "ingested": [
    {
      "doc_id": "01JVCXXXXXX",
      "ticker": "AAPL",
      "form_type": "10-K",
      "period_of_report": "2024-09-28",
      "filed_at": "2024-11-01",
      "accession_no": "0000320193-24-000123",
      "status": "indexed"
    }
  ]
}
```

---

### Retrieval Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/retrieve` | Query a document or set of documents |
| `GET` | `/documents` | List all ingested documents |
| `GET` | `/documents/{doc_id}` | Get metadata for a specific document |
| `DELETE` | `/documents/{doc_id}` | Remove a document and its tree |

**`POST /retrieve` — Request Body:**

```json
{
  "query": "What are the primary risk factors related to AI regulation?",
  "doc_id": "01JVCXXXXXX"
}
```

Or filter by ticker/form type (retrieves against the most recent match):

```json
{
  "query": "What is the net income for Q3?",
  "ticker": "AAPL",
  "form_type": "10-Q"
}
```

**`POST /retrieve` — Response:**

```json
{
  "query": "What are the primary risk factors related to AI regulation?",
  "doc_id": "01JVCXXXXXX",
  "ticker": "AAPL",
  "form_type": "10-K",
  "result": {
    "answer": "...",
    "source_sections": ["1A - Risk Factors > Regulatory Environment"],
    "page_refs": [24, 25]
  }
}
```

---

## Data Storage Strategy

All storage is **local filesystem** via a shared Docker volume — no database required for this architecture. This keeps the system lightweight and self-contained.

| Path | Contents |
|---|---|
| `/data/trees/{doc_id}.json` | PageIndex JSON tree (primary artifact) |
| `/data/pdfs/{doc_id}.pdf` | Cached raw PDF (optional, useful for debugging) |
| `/data/registry/registry.json` | Document metadata index |

> **For production scale:** Replace the flat JSON registry with SQLite (via `aiosqlite`) or PostgreSQL (via `asyncpg` + `SQLModel`). The tree files can be moved to object storage (S3-compatible). The architecture doesn't change — only the storage backend.

---

## Docker Compose Setup

**`docker-compose.yml`:**

```yaml
services:

  pageindex:
    build: ./pageindex-service
    ports:
      - "8000:8000"             # expose for debugging; remove in prod
    environment:
      OPENAI_API_KEY: ${OPENAI_API_KEY}
      ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY}
    volumes:
      - data:/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 10s
      timeout: 5s
      retries: 5
    restart: unless-stopped

  app:
    build: ./app
    ports:
      - "8080:8080"
    env_file: .env
    environment:
      PAGEINDEX_URL: http://pageindex:8000
    volumes:
      - data:/data
    depends_on:
      pageindex:
        condition: service_healthy
    restart: unless-stopped

volumes:
  data:
    driver: local
```

**Commands:**

```bash
# Build and start everything
docker compose up --build

# Rebuild only one service
docker compose build app
docker compose up --no-deps app

# View logs
docker compose logs -f app
docker compose logs -f pageindex

# Stop and remove containers (data volume persists)
docker compose down

# Full teardown including data
docker compose down -v
```

---

## Package Management with uv

Both services use `uv` for dependency management. Python 3.12+ is required.

**Setting up a service locally (for development):**

```bash
# Install uv (if not already)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Navigate to a service directory
cd app/

# Create venv and sync deps
uv sync

# Add a new dependency
uv add httpx

# Run the app locally
uv run uvicorn src.main:app --reload --port 8080
```

**Generating lockfiles (commit these):**

```bash
uv lock
```

**Updating all dependencies:**

```bash
uv lock --upgrade
uv sync
```

---

## Environment Variables

**`.env` (root level, loaded by docker-compose):**

```bash
# LLM — PageIndex uses this internally for tree building and retrieval
OPENAI_API_KEY=sk-...
# or
ANTHROPIC_API_KEY=sk-ant-...

# SEC API — required for /ingest/sec endpoint
# Sign up at https://sec-api.io to get a key
SEC_API_KEY=your-sec-api-key

# PageIndex service URL (set automatically by Docker Compose)
# PAGEINDEX_URL=http://pageindex:8000

# Optional: data directory overrides
# DATA_DIR=/data
```

**`.env.example`:**

```bash
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
SEC_API_KEY=
```

---

## Key Library Versions

All versions verified from PyPI as of May 2026:

| Library | Version | Install | Purpose |
|---|---|---|---|
| `fastapi[standard]` | `0.136.1` | `uv add fastapi[standard]` | Web framework (both services) |
| `uvicorn[standard]` | `0.34.x` | bundled with fastapi[standard] | ASGI server |
| `pydantic` | `2.11.x` | bundled with fastapi | Data validation |
| `pydantic-settings` | `2.9.x` | `uv add pydantic-settings` | Config from env vars |
| `httpx` | `0.28.x` | `uv add httpx` | Async HTTP client (app → pageindex) |
| `sec-api` | latest (Apr 2026) | `uv add sec-api` | SEC EDGAR SDK (`QueryApi`, `RenderApi`, `ExtractorApi`) |
| `weasyprint` | `65.x` | `uv add weasyprint` | HTML → PDF for SEC HTML filings |
| `python-multipart` | `0.0.20` | `uv add python-multipart` | File uploads |
| `aiofiles` | `24.1.x` | `uv add aiofiles` | Async file I/O for tree storage |
| `python-ulid` | `3.0.x` | `uv add python-ulid` | Collision-safe document IDs |
| `loguru` | `0.7.x` | `uv add loguru` | Structured logging |
| `pageindex` (OSS) | main branch | clone from GitHub | Tree indexing + retrieval core |

**sec-api SDK classes used in this project:**

| Class | Purpose |
|---|---|
| `QueryApi` | Search EDGAR for 10-K/10-Q filings by ticker, date range |
| `RenderApi` | Download filing HTML or PDF bytes |
| `ExtractorApi` | (Optional) Extract specific sections (MD&A, Risk Factors) |

---

## Implementation Notes for OpenCode

1. **PageIndex is a CLI tool by default** — it has no server mode out of the box. The `server.py` in `pageindex-service/` is the FastAPI wrapper you write. Import `PageIndex` from `pageindex.page_index` and `retrieve` from `pageindex.retrieve`.

2. **HTML vs PDF from SEC API** — `RenderApi.get_file()` returns a string for HTML filings and bytes for PDFs. HTML filings are the majority for 10-K/10-Q. Use `weasyprint.HTML(string=html_content).write_pdf()` to convert before sending to PageIndex.

3. **Timeout for large documents** — 10-K filings can be 200+ pages. Set `httpx.AsyncClient(timeout=180.0)` for calls from `app` → `pageindex`. Set uvicorn's `--timeout-keep-alive` accordingly.

4. **Tree size** — PageIndex trees for long documents can be several MB of JSON. Store them as files, not in memory. Load from disk only at retrieval time.

5. **uv in Docker** — Use the official `ghcr.io/astral-sh/uv:latest` image as a build-stage copy source. Pattern: `COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv`. Then `uv sync --frozen --no-dev` to install from lockfile.

6. **PageIndex source** — The `pageindex/` subdirectory inside `pageindex-service/` is a copy/clone of [github.com/VectifyAI/PageIndex](https://github.com/VectifyAI/PageIndex). There is no PyPI package. You need the source + its `requirements.txt`.

7. **Registry concurrency** — The flat `registry.json` approach works for single-instance. If you need concurrent writes, use `asyncio.Lock()` around file reads/writes, or swap to SQLite with `aiosqlite`.

8. **SEC API key** — Free tier of sec-api.io gives limited requests. For the Extractor API and RenderApi, calls are per-section/per-filing. The `QueryApi` returns metadata only (no content, very cheap). Plan accordingly.

9. **Optional: section-level ingestion** — Instead of sending the full 10-K PDF to PageIndex, you can use `ExtractorApi.get_section()` to pull only specific sections (Risk Factors `1A`, MD&A `7`) as text, save as a text file, and use PageIndex's Markdown mode (`page_index_md.py`). This is faster and cheaper for targeted Q&A.

10. **Docker volume** — Both containers mount the same named `data` volume. PageIndex Service writes nothing to it (it receives bytes, returns JSON). The main app owns all reads/writes to `/data/`. PageIndex Service is stateless.
