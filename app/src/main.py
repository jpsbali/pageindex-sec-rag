import os

from fastapi import FastAPI, Request
from loguru import logger

from src.config import settings
from src.routers import ingest, retrieve

app = FastAPI(
    title="SEC Financial RAG API",
    version="1.0.0",
    description="Vectorless RAG over SEC filings using self-hosted PageIndex",
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info(f"Incoming {request.method} {request.url.path}")
    response = await call_next(request)
    logger.info(f"Completed {request.method} {request.url.path} → {response.status_code}")
    return response


@app.on_event("startup")
async def startup():
    logger.info("App starting up — ensuring data directories exist")
    for path in [settings.trees_dir, settings.pdfs_dir, os.path.dirname(settings.registry_path)]:
        os.makedirs(path, exist_ok=True)
        logger.debug(f"Directory ensured: {path}")
    logger.info("App startup complete")


app.include_router(ingest.router, prefix="/ingest", tags=["Ingestion"])
app.include_router(retrieve.router, prefix="", tags=["Retrieval"])


@app.get("/health")
async def health():
    return {"status": "ok"}
