import json
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger

from src.config import settings


class Registry:
    def __init__(self):
        self.path = Path(settings.registry_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Registry initialized at: {self.path}")

    def _load(self) -> dict:
        if self.path.exists():
            data = json.loads(self.path.read_text())
            return data
        return {"documents": {}}

    def _save(self, data: dict):
        self.path.write_text(json.dumps(data, indent=2))

    def add(self, doc_id: str, entry: dict):
        data = self._load()
        entry["created_at"] = datetime.now(timezone.utc).isoformat()
        data["documents"][doc_id] = entry
        self._save(data)
        logger.info(f"Document registered: doc_id={doc_id}, ticker={entry.get('ticker')}, form_type={entry.get('form_type')}")

    def get(self, doc_id: str) -> dict | None:
        data = self._load()
        entry = data["documents"].get(doc_id)
        if entry:
            logger.debug(f"Registry lookup: doc_id={doc_id} found")
        else:
            logger.warning(f"Registry lookup: doc_id={doc_id} not found")
        return entry

    def list(self, ticker: str | None = None, form_type: str | None = None) -> list[dict]:
        data = self._load()
        docs = list(data["documents"].values())
        if ticker:
            docs = [d for d in docs if d.get("ticker") == ticker]
        if form_type:
            docs = [d for d in docs if d.get("form_type") == form_type]
        docs.sort(key=lambda d: d.get("created_at", ""), reverse=True)
        logger.debug(f"Registry list: total={len(docs)}, ticker={ticker}, form_type={form_type}")
        return docs

    def remove(self, doc_id: str) -> bool:
        data = self._load()
        if doc_id not in data["documents"]:
            logger.warning(f"Delete failed: doc_id={doc_id} not found in registry")
            return False
        entry = data["documents"].pop(doc_id)
        self._save(data)

        tree_path = Path(settings.trees_dir) / f"{doc_id}.json"
        if tree_path.exists():
            tree_path.unlink()
            logger.debug(f"Deleted tree file: {tree_path}")

        pdf_path = Path(settings.pdfs_dir) / f"{doc_id}.pdf"
        if pdf_path.exists():
            pdf_path.unlink()
            logger.debug(f"Deleted PDF file: {pdf_path}")

        logger.info(f"Document removed: doc_id={doc_id}, ticker={entry.get('ticker')}")
        return True
