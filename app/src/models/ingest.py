from datetime import datetime

from pydantic import BaseModel, Field


class SECIngestRequest(BaseModel):
    ticker: str = Field(default="AAPL", description="Stock ticker symbol")
    form_type: str = Field(default="10-Q", description="SEC form type: 10-K or 10-Q")
    date_from: str | None = Field(default=None, description="Start date YYYY-MM-DD")
    date_to: str | None = Field(default=None, description="End date YYYY-MM-DD")
    limit: int = Field(default=2, ge=1, le=10, description="Max filings to ingest")


class FilingMetadata(BaseModel):
    ticker: str
    form_type: str
    period_of_report: str | None = None
    filed_at: str | None = None
    accession_no: str | None = None


class SECIngestResponse(BaseModel):
    ingested: list[dict]
    errors: list[str] = []


class DocumentEntry(BaseModel):
    doc_id: str
    filename: str
    ticker: str | None = None
    form_type: str | None = None
    period_of_report: str | None = None
    filed_at: str | None = None
    accession_no: str | None = None
    source: str
    tree_path: str
    created_at: str
