from loguru import logger
from sec_api import QueryApi, RenderApi


class SECIngestionService:
    def __init__(self, api_key: str):
        self.query_api = QueryApi(api_key=api_key)
        self.render_api = RenderApi(api_key=api_key)
        logger.debug("SECIngestionService initialized")

    def search_filings(
        self,
        ticker: str,
        form_type: str,
        date_from: str | None = None,
        date_to: str | None = None,
        limit: int = 2,
    ) -> list[dict]:
        date_filter = ""
        if date_from and date_to:
            date_filter = f" AND filedAt:[{date_from} TO {date_to}]"

        query = {
            "query": f'ticker:{ticker} AND formType:"{form_type}"{date_filter}',
            "from": "0",
            "size": str(limit),
            "sort": [{"filedAt": {"order": "desc"}}],
        }
        logger.info(f"Searching SEC EDGAR: ticker={ticker}, form_type={form_type}, limit={limit}")
        response = self.query_api.get_filings(query)
        filings = response.get("filings", [])
        logger.info(f"SEC search returned {len(filings)} filings")
        return filings

    def download_filing(self, filing_url: str) -> bytes:
        logger.debug(f"Downloading filing from SEC: {filing_url[:80]}...")
        content = self.render_api.get_file(filing_url)
        content_type = "str" if isinstance(content, str) else "bytes"
        length = len(content)
        logger.info(f"Downloaded filing: type={content_type}, size={length} bytes")
        if isinstance(content, str):
            return content.encode("utf-8")
        return content
