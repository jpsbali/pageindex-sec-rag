import json
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from loguru import logger

from src.config import settings
from src.models.ingest import SECIngestRequest, SECIngestResponse
from src.services.pageindex_client import PageIndexClient
from src.services.registry import Registry
from src.services.sec_ingestion import SECIngestionService

router = APIRouter()
pi_client = PageIndexClient()
registry = Registry()


def _generate_doc_id() -> str:
    from ulid import ULID
    return str(ULID())


def _save_tree_and_pdf(doc_id: str, tree: dict, pages: list, pdf_bytes: bytes | None = None):
    Path(settings.trees_dir).mkdir(parents=True, exist_ok=True)
    tree_path = Path(settings.trees_dir) / f"{doc_id}.json"
    tree_path.write_text(json.dumps({"tree": tree, "pages": pages}, indent=2))
    logger.debug(f"Saved tree: {tree_path} ({tree_path.stat().st_size} bytes)")

    if pdf_bytes:
        Path(settings.pdfs_dir).mkdir(parents=True, exist_ok=True)
        pdf_path = Path(settings.pdfs_dir) / f"{doc_id}.pdf"
        pdf_path.write_bytes(pdf_bytes)
        logger.debug(f"Saved PDF cache: {pdf_path} ({len(pdf_bytes)} bytes)")


@router.post("/pdf")
async def ingest_pdf(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    pdf_bytes = await file.read()
    doc_id = _generate_doc_id()
    filename = file.filename
    logger.info(f"Manual PDF upload: {filename} ({len(pdf_bytes)} bytes), doc_id={doc_id}")

    try:
        result = await pi_client.build_tree(pdf_bytes, filename)
    except Exception:
        logger.exception("PageIndex failed to index PDF")
        raise HTTPException(status_code=500, detail="Indexing failed — check service logs")

    tree = result.get("tree", [])
    pages = result.get("pages", [])
    _save_tree_and_pdf(doc_id, tree, pages, pdf_bytes)

    registry.add(doc_id, {
        "doc_id": doc_id,
        "filename": filename,
        "ticker": None,
        "form_type": None,
        "source": "manual_upload",
        "tree_path": f"{settings.trees_dir}/{doc_id}.json",
    })

    logger.info(f"PDF indexed: doc_id={doc_id}, nodes={len(tree)}, pages={len(pages)}")
    return {"doc_id": doc_id, "filename": filename, "nodes": len(tree), "pages": len(pages), "status": "indexed"}


@router.post("/sec", response_model=SECIngestResponse)
async def ingest_sec(request: SECIngestRequest):
    logger.info(
        f"Ingestion request: ticker={request.ticker}, form_type={request.form_type}, "
        f"limit={request.limit}, from={request.date_from}, to={request.date_to}"
    )

    if not settings.sec_api_key:
        logger.error("SEC_API_KEY not configured — aborting")
        raise HTTPException(status_code=500, detail="SEC_API_KEY not configured")

    sec = SECIngestionService(api_key=settings.sec_api_key)

    try:
        filings = sec.search_filings(
            ticker=request.ticker,
            form_type=request.form_type,
            date_from=request.date_from,
            date_to=request.date_to,
            limit=request.limit,
        )
    except Exception:
        logger.exception("SEC API search failed")
        raise HTTPException(status_code=502, detail="SEC API search failed — check logs")

    if not filings:
        logger.warning(f"No {request.form_type} filings found for {request.ticker}")
        raise HTTPException(status_code=404, detail=f"No {request.form_type} filings found for {request.ticker}")

    logger.info(f"Processing {len(filings)} filing(s)")
    ingested = []
    errors = []

    for idx, filing in enumerate(filings):
        accession = filing.get("accessionNo", "unknown")
        filed_at = filing.get("filedAt", "unknown")
        logger.info(f"Processing filing {idx + 1}/{len(filings)}: accession={accession}, filed={filed_at}")

        try:
            link = filing.get("linkToFilingDetails") or filing.get("linkToHtml")
            if not link:
                msg = f"No download link for filing {accession}"
                logger.warning(msg)
                errors.append(msg)
                continue

            logger.debug(f"Downloading filing from: {link[:100]}...")
            raw = sec.download_filing(link)

            pdf_bytes = raw
            is_html = raw.startswith(b"<") or raw.startswith(b"<!") or raw.startswith(b"<?xml")
            if is_html:
                from weasyprint import HTML
                logger.info(f"Filing {accession} is HTML — converting to PDF")
                try:
                    html_str = raw.decode("utf-8", errors="replace")
                    pdf_bytes = HTML(string=html_str).write_pdf()
                except Exception:
                    try:
                        html_str = raw.decode("latin-1", errors="replace")
                        pdf_bytes = HTML(string=html_str).write_pdf()
                    except Exception as conv_err:
                        msg = f"HTML to PDF conversion failed for {accession}: {conv_err}"
                        logger.error(msg)
                        errors.append(msg)
                        continue
                logger.info(f"HTML to PDF conversion successful: {len(pdf_bytes)} bytes")

            doc_id = _generate_doc_id()
            filename = f"{request.ticker}-{request.form_type}-{filed_at}.pdf"
            logger.info(f"Generated doc_id={doc_id} for {filename}")

            logger.info(f"Sending PDF to PageIndex: {filename} ({len(pdf_bytes)} bytes)")
            result = await pi_client.build_tree(pdf_bytes, filename)
            tree = result.get("tree", [])
            pages = result.get("pages", [])
            logger.info(f"PageIndex tree built: {len(tree)} top-level nodes, {len(pages)} pages")

            _save_tree_and_pdf(doc_id, tree, pages, pdf_bytes)

            registry.add(doc_id, {
                "doc_id": doc_id,
                "filename": filename,
                "ticker": request.ticker,
                "form_type": request.form_type,
                "period_of_report": filing.get("periodOfReport"),
                "filed_at": filed_at,
                "accession_no": accession,
                "source": "sec_api",
                "tree_path": f"{settings.trees_dir}/{doc_id}.json",
            })

            ingested.append({
                "doc_id": doc_id,
                "ticker": request.ticker,
                "form_type": request.form_type,
                "period_of_report": filing.get("periodOfReport"),
                "filed_at": filed_at,
                "accession_no": accession,
                "status": "indexed",
            })
            logger.info(f"Successfully indexed filing {accession} as {doc_id}")

        except Exception:
            logger.exception(f"Failed to process filing {accession}")
            errors.append(f"Failed to process filing {accession}")

    logger.info(f"Ingestion complete: {len(ingested)} indexed, {len(errors)} errors")
    return SECIngestResponse(ingested=ingested, errors=errors)
