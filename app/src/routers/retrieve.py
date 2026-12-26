import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from loguru import logger

from src.config import settings
from src.models.retrieve import RetrieveRequest, RetrieveResponse
from src.services.pageindex_client import PageIndexClient
from src.services.registry import Registry

router = APIRouter()
pi_client = PageIndexClient()
registry = Registry()


def _load_document_data(doc_id: str) -> tuple[list, list]:
    tree_path = Path(settings.trees_dir) / f"{doc_id}.json"
    if not tree_path.exists():
        logger.warning(f"Tree file not found: {tree_path}")
        raise HTTPException(status_code=404, detail=f"Tree not found for {doc_id}")
    data = json.loads(tree_path.read_text())
    tree = data.get("tree", [])
    pages = data.get("pages", [])
    logger.debug(f"Loaded document data: doc_id={doc_id}, nodes={len(tree)}, pages={len(pages)}")
    return tree, pages


@router.post("/retrieve", response_model=RetrieveResponse)
async def retrieve(request: RetrieveRequest):
    logger.info(f"Retrieve request: query='{request.query[:100]}', doc_id={request.doc_id}, ticker={request.ticker}, form_type={request.form_type}")

    doc_id = request.doc_id

    if not doc_id:
        if request.ticker or request.form_type:
            logger.debug(f"Looking up document by ticker={request.ticker}, form_type={request.form_type}")
            docs = registry.list(ticker=request.ticker, form_type=request.form_type)
            if not docs:
                logger.warning(f"No documents found for ticker={request.ticker}, form_type={request.form_type}")
                raise HTTPException(status_code=404, detail="No matching documents found")
            doc_id = docs[0]["doc_id"]
            logger.info(f"Auto-selected document: {doc_id}")
        else:
            all_docs = registry.list()
            if not all_docs:
                logger.warning("Retrieve called but no documents indexed")
                raise HTTPException(status_code=404, detail="No documents indexed")
            doc_id = all_docs[0]["doc_id"]
            logger.info(f"Auto-selected most recent document: {doc_id}")

    meta = registry.get(doc_id)
    if not meta:
        logger.warning(f"Document {doc_id} not found in registry")
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found")

    tree, pages = _load_document_data(doc_id)
    logger.info(f"Running retrieval over doc_id={doc_id} ({meta.get('ticker')} {meta.get('form_type')})")

    result = await pi_client.retrieve(tree, pages, request.query)

    response = RetrieveResponse(
        query=request.query,
        doc_id=doc_id,
        ticker=meta.get("ticker"),
        form_type=meta.get("form_type"),
        answer=result.get("answer", "No answer generated"),
        source_pages=result.get("source_pages"),
    )
    logger.info(f"Retrieval complete: source_pages={response.source_pages}, answer_len={len(response.answer)}")
    return response


@router.get("/documents")
async def list_documents(ticker: str | None = None, form_type: str | None = None):
    logger.debug(f"Listing documents: ticker={ticker}, form_type={form_type}")
    docs = registry.list(ticker=ticker, form_type=form_type)
    logger.info(f"Listed {len(docs)} documents")
    return {"total": len(docs), "documents": docs}


@router.get("/documents/{doc_id}")
async def get_document(doc_id: str):
    logger.debug(f"Get document metadata: doc_id={doc_id}")
    meta = registry.get(doc_id)
    if not meta:
        logger.warning(f"Document not found: {doc_id}")
        raise HTTPException(status_code=404, detail="Document not found")
    return meta


@router.get("/documents/{doc_id}/tree")
async def get_document_tree(doc_id: str):
    logger.debug(f"Get document tree: doc_id={doc_id}")
    meta = registry.get(doc_id)
    if not meta:
        logger.warning(f"Document not found: {doc_id}")
        raise HTTPException(status_code=404, detail="Document not found")
    tree, pages = _load_document_data(doc_id)
    logger.info(f"Served tree for doc_id={doc_id}: nodes={len(tree)}, pages={len(pages)}")
    return {"doc_id": doc_id, "tree": tree, "pages": pages}


@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str):
    logger.info(f"Delete request: doc_id={doc_id}")
    if not registry.remove(doc_id):
        logger.warning(f"Delete failed: doc_id={doc_id} not found")
        raise HTTPException(status_code=404, detail="Document not found")
    logger.info(f"Document deleted: {doc_id}")
    return {"status": "deleted", "doc_id": doc_id}
