# Self-Hosting PageIndex with Docker

A complete guide to running [PageIndex](https://github.com/VectifyAI/PageIndex) (by VectifyAI) in Docker — both as a standalone container and as a dedicated microservice alongside your main application.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Prerequisites](#prerequisites)
4. [Standalone Container Setup](#standalone-container-setup)
5. [Wrapping PageIndex in FastAPI](#wrapping-pageindex-in-fastapi)
6. [Two-Container Setup (Recommended)](#two-container-setup-recommended)
7. [Environment Variables](#environment-variables)
8. [Usage](#usage)
9. [Notes & Caveats](#notes--caveats)

---

## Overview

PageIndex is an open-source, MIT-licensed, vectorless RAG framework by VectifyAI. Instead of chunking documents and relying on vector similarity search, it builds a **hierarchical tree index** from your PDF or Markdown documents and uses LLM reasoning to retrieve the most relevant sections — no vector database required.

**Deployment tiers:**

| Tier | What you get | Cost |
|---|---|---|
| Self-host (this guide) | Open-source repo, standard PDF parsing | Free (you pay for LLM API calls) |
| Cloud Service | Enhanced OCR, production-grade pipeline, Chat/MCP/API | Paid |
| Enterprise | Private / on-prem deployment | Contact VectifyAI |

> **Note:** There is no official Docker image from VectifyAI yet. This guide shows you how to build and run one yourself.

---

## Architecture

The recommended approach is a **two-container setup**: PageIndex runs as a dedicated FastAPI microservice, and your main application calls it over HTTP. This gives you independent scaling, failure isolation, and a clean separation of concerns.

```
┌─────────────────────────┐        HTTP/REST        ┌───────────────────────────┐
│      Main Application    │ ──── POST /index ──────▶│   PageIndex Service        │
│  (RAG agent, API, UI)   │                          │  (FastAPI + PageIndex)     │
│                          │ ◀──── JSON tree ──────  │                            │
└─────────────────────────┘                          └───────────────────────────┘
         port 3000                                            port 8000
```

Docker's internal DNS means your main app can reach PageIndex at `http://pageindex:8000` — no IP addresses needed.

---

## Prerequisites

- Docker & Docker Compose installed
- An LLM API key — OpenAI, Anthropic, or any [LiteLLM-compatible](https://docs.litellm.ai/docs/providers) provider
- Git

---

## Standalone Container Setup

Use this if you just want to run PageIndex as a CLI tool in Docker — useful for one-off indexing jobs or experimentation.

### 1. Clone the repo

```bash
git clone https://github.com/VectifyAI/PageIndex.git
cd PageIndex
```

### 2. Create a `Dockerfile`

Place this in the repo root:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# System deps for PDF parsing (pymupdf / pdfminer)
RUN apt-get update && apt-get install -y \
    gcc \
    libglib2.0-0 \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Mount point for your PDFs and output JSON trees
VOLUME ["/app/data"]

ENTRYPOINT ["python3", "run_pageindex.py"]
```

### 3. Create a `docker-compose.yml`

```yaml
services:
  pageindex:
    build: .
    env_file: .env
    volumes:
      - ./data:/app/data    # drop PDFs here, get JSON trees back
```

### 4. Create a `.env` file

```bash
# Pick one — or both, and configure which one PageIndex uses in config.yaml
OPENAI_API_KEY=sk-...

# Anthropic alternative
# ANTHROPIC_API_KEY=sk-ant-...
```

### 5. Build and run

```bash
# Build the image
docker compose build

# Drop your PDF into ./data/, then run:
docker compose run --rm pageindex \
  --pdf_path /app/data/my_document.pdf

# The output JSON tree is saved to ./data/ on your host
```

---

## Wrapping PageIndex in FastAPI

For the two-container setup — or any production use — you need PageIndex running as a long-lived HTTP service, not a one-shot CLI. Create a `server.py` in the repo root:

```python
import os
import tempfile
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from pageindex.page_index import PageIndex

app = FastAPI(title="PageIndex Service", version="1.0.0")

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.post("/index")
async def index_pdf(file: UploadFile = File(...)):
    """
    Upload a PDF and get back a PageIndex JSON tree structure.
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
    Given a pre-built tree and a query, run reasoning-based retrieval.
    Payload: { "tree": {...}, "query": "your question here" }
    """
    tree = payload.get("tree")
    query = payload.get("query")

    if not tree or not query:
        raise HTTPException(status_code=400, detail="Both 'tree' and 'query' are required.")

    try:
        from pageindex.retrieve import retrieve as pi_retrieve
        result = pi_retrieve(tree, query)
        return JSONResponse(content=result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

Update your `Dockerfile` to serve this instead of the CLI:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    gcc \
    libglib2.0-0 \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir fastapi uvicorn python-multipart

COPY . .

VOLUME ["/app/data"]

EXPOSE 8000

ENTRYPOINT ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## Two-Container Setup (Recommended)

Assumes the following directory layout:

```
project/
├── pageindex-service/     # cloned PageIndex repo + Dockerfile + server.py
│   ├── Dockerfile
│   ├── server.py
│   ├── requirements.txt
│   └── ...
├── app/                   # your main application
│   ├── Dockerfile
│   └── ...
├── data/                  # shared PDF / output volume (optional)
├── docker-compose.yml
└── .env
```

### `docker-compose.yml`

```yaml
services:

  pageindex:
    build: ./pageindex-service
    ports:
      - "8000:8000"           # expose externally for debugging; remove in prod
    env_file: .env
    volumes:
      - ./data:/app/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 10s
      timeout: 5s
      retries: 3
    restart: unless-stopped

  app:
    build: ./app
    ports:
      - "3000:3000"
    env_file: .env
    depends_on:
      pageindex:
        condition: service_healthy
    environment:
      - PAGEINDEX_URL=http://pageindex:8000
    restart: unless-stopped
```

### Calling PageIndex from your main app (Python example)

```python
import httpx
import os

PAGEINDEX_URL = os.getenv("PAGEINDEX_URL", "http://pageindex:8000")

async def build_tree(pdf_path: str) -> dict:
    async with httpx.AsyncClient(timeout=120.0) as client:
        with open(pdf_path, "rb") as f:
            response = await client.post(
                f"{PAGEINDEX_URL}/index",
                files={"file": (pdf_path, f, "application/pdf")},
            )
        response.raise_for_status()
        return response.json()

async def retrieve(tree: dict, query: str) -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{PAGEINDEX_URL}/retrieve",
            json={"tree": tree, "query": query},
        )
        response.raise_for_status()
        return response.json()
```

### Build and start everything

```bash
docker compose up --build
```

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | One of these | Used by PageIndex for LLM reasoning |
| `ANTHROPIC_API_KEY` | One of these | Alternative LLM provider |
| `PAGEINDEX_URL` | Main app only | Internal URL of the PageIndex service |

PageIndex also reads from `pageindex/config.yaml` inside the repo. You can override model settings there (e.g. swap `gpt-4o` for `claude-sonnet-4-20250514`).

---

## Usage

### Build and start both services

```bash
docker compose up --build
```

### Index a document (from host, hitting exposed port)

```bash
curl -X POST http://localhost:8000/index \
  -F "file=@/path/to/your/document.pdf" \
  -o tree_output.json
```

### Run a retrieval query

```bash
curl -X POST http://localhost:8000/retrieve \
  -H "Content-Type: application/json" \
  -d '{
    "tree": <contents of tree_output.json>,
    "query": "What is the net income for Q3?"
  }'
```

### Stop everything

```bash
docker compose down
```

---

## Notes & Caveats

- **No official Docker image yet.** A Docker PR (#91) was opened on the PageIndex GitHub in January 2026 but is still unmerged. This guide is a community-style workaround until official support lands.
- **Scanned PDFs / OCR.** The self-hosted version uses standard PDF parsing. If your documents are scanned or image-heavy, OCR support is only available on the PageIndex Cloud tier. You can work around this with your own OCR pipeline (e.g. PP-DocLayout + GLM-OCR) and pass the resulting Markdown to PageIndex's Markdown mode instead.
- **LLM costs.** PageIndex makes LLM calls during both indexing and retrieval. Token usage scales with document length and retrieval complexity — budget accordingly.
- **Non-Latin characters.** Some users have reported PDF parsing issues with Chinese and other non-Latin scripts. Track [Issue #131](https://github.com/VectifyAI/PageIndex/issues/131) on GitHub for updates.
- **Timeout tuning.** Indexing large PDFs can take a while. The `httpx.AsyncClient(timeout=120.0)` in the example above may need increasing for very long documents.
