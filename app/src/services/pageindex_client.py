import httpx
from loguru import logger

from src.config import settings


class PageIndexClient:
    def __init__(self):
        self.base_url = settings.pageindex_url
        self.timeout = httpx.Timeout(settings.pageindex_timeout, connect=30.0)
        logger.debug(f"PageIndexClient initialized: base_url={self.base_url}")

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(f"{self.base_url}/health")
                return resp.status_code == 200
        except Exception:
            logger.warning("PageIndex service health check failed")
            return False

    async def build_tree(self, pdf_bytes: bytes, filename: str = "document.pdf") -> dict:
        logger.info(f"Sending PDF to PageIndex for indexing: {filename} ({len(pdf_bytes)} bytes)")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/index",
                files={"file": (filename, pdf_bytes, "application/pdf")},
            )
            response.raise_for_status()
            data = response.json()
            logger.info(f"PageIndex returned tree with {len(data.get('tree', []))} nodes, {len(data.get('pages', []))} pages")
            return data

    async def retrieve(self, tree: list, pages: list, query: str) -> dict:
        logger.info(f"Sending retrieval request: query='{query[:100]}'")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/retrieve",
                json={"tree": tree, "pages": pages, "query": query},
            )
            response.raise_for_status()
            data = response.json()
            answer_preview = data.get("answer", "")[:200]
            logger.info(f"Retrieval response received: source_pages={data.get('source_pages')}, answer='{answer_preview}'")
            return data
