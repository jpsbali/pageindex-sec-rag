import asyncio
import json
import os
import sys
import tempfile
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from loguru import logger
from PyPDF2 import PdfReader

from pageindex.page_index import page_index_main
from pageindex.retrieve import get_document_structure, get_page_content
from pageindex.utils import ConfigLoader, llm_completion

LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)

logger.remove()
logger.add(sys.stderr, format=LOG_FORMAT, level="INFO")

try:
    os.makedirs("/tmp/pageindex", exist_ok=True)
    logger.add("/tmp/pageindex/service.log", format=LOG_FORMAT, level="DEBUG", rotation="10 MB", retention="3 days")
except Exception:
    logger.warning("Could not create service.log — logging to stderr only")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    os.makedirs("/tmp/pageindex", exist_ok=True)
    logger.info("PageIndex Service starting up")
    yield
    logger.info("PageIndex Service shutting down")


app = FastAPI(title="PageIndex Service", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info(f"Incoming {request.method} {request.url.path}")
    response = await call_next(request)
    logger.info(f"Completed {request.method} {request.url.path} → {response.status_code}")
    return response


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/index")
async def index_pdf(file: UploadFile = File(...)):
    logger.info(f"Index request: filename={file.filename}, size={file.size}")

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        logger.warning(f"Rejected non-PDF file: {file.filename}")
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False, dir="/tmp/pageindex") as tmp:
        contents = await file.read()
        tmp.write(contents)
        tmp_path = tmp.name

    logger.debug(f"Saved upload to temp file: {tmp_path}")

    try:
        config = ConfigLoader()
        opt = config.load({"if_add_node_id": "yes", "if_add_node_summary": "yes"})
        logger.info(f"Building PageIndex tree (model={opt.model})")
        result = await asyncio.to_thread(page_index_main, tmp_path, opt)
        tree = result["structure"]
        logger.info(f"Tree built: {len(tree)} top-level nodes")

        reader = PdfReader(tmp_path)
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append({"page": i, "content": text})
        logger.info(f"Extracted text from {len(pages)} pages")

        return JSONResponse(content={"tree": tree, "pages": pages})
    except Exception:
        logger.exception("Indexing failed")
        raise HTTPException(status_code=500, detail="Indexing failed — check service logs")
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
            logger.debug(f"Cleaned up temp file: {tmp_path}")


@app.post("/retrieve")
async def retrieve(payload: dict):
    tree = payload.get("tree")
    pages_content = payload.get("pages")
    query = payload.get("query")

    if not tree or not pages_content or not query:
        logger.warning("Retrieve request missing tree, pages, or query")
        raise HTTPException(status_code=400, detail="tree, pages, and query are required")

    config = ConfigLoader()
    opt = config.load()
    model = opt.model
    logger.info(f"Retrieval query (model={model}): {query[:100]}")

    doc_id = "doc"
    documents = {
        doc_id: {
            "type": "pdf",
            "structure": tree,
            "pages": pages_content,
        }
    }

    try:
        structure_str = get_document_structure(documents, doc_id)
        logger.debug(f"Extracted structure ({len(structure_str)} chars)")
    except Exception:
        logger.exception("Failed to parse document structure")
        raise HTTPException(status_code=500, detail="Failed to parse document structure")

    page_selection_prompt = f"""You are analyzing a document. Your job is to decide which pages to read.

Below is the document's table of contents / structure:

{structure_str}

The user asks: {query}

Return ONLY valid page numbers in the format "5-10" (range) or "3,8,12" (comma-separated).
If you cannot determine relevant pages, return "1-3".
Do NOT include any explanation or other text."""

    try:
        logger.debug("Asking LLM to select relevant pages")
        pages_str = llm_completion(model=model, prompt=page_selection_prompt).strip()
        logger.info(f"LLM selected pages: {pages_str}")
    except Exception:
        logger.exception("LLM page selection failed, falling back to pages 1-3")
        pages_str = "1-3"

    try:
        content_raw = get_page_content(documents, doc_id, pages_str)
        page_contents = json.loads(content_raw)
        logger.info(f"Retrieved {len(page_contents)} page(s) of content")
    except Exception:
        logger.exception("Failed to retrieve page content")
        page_contents = []

    if isinstance(page_contents, dict) and "error" in page_contents:
        logger.warning(f"Page content error: {page_contents['error']}")
        return {"answer": f"Error reading pages: {page_contents['error']}", "source_pages": pages_str}

    if not page_contents:
        logger.warning("No page content found for selected pages")
        return {"answer": "Could not find relevant content for this query.", "source_pages": pages_str}

    context = "\n\n".join(f"[Page {p['page']}]: {p['content']}" for p in page_contents)

    answer_prompt = f"""Answer the user's question using ONLY the document content below.
If the content doesn't contain enough information, say so honestly.

Document content:
{context}

User question: {query}

Provide a clear, concise answer based on the content above."""

    try:
        logger.debug("Generating final answer via LLM")
        answer = llm_completion(model=model, prompt=answer_prompt).strip()
        logger.info(f"Generated answer: {answer[:200]}")
    except Exception:
        logger.exception("LLM answer generation failed")
        answer = "Error generating answer — check service logs"

    return {
        "answer": answer,
        "source_pages": pages_str,
    }
