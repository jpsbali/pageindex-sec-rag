from pydantic import BaseModel, Field


class RetrieveRequest(BaseModel):
    query: str = Field(description="Natural language question about the document")
    doc_id: str | None = Field(default=None, description="Specific document ID")
    ticker: str | None = Field(default=None, description="Filter by ticker")
    form_type: str | None = Field(default=None, description="Filter by form type")


class RetrieveResponse(BaseModel):
    query: str
    doc_id: str | None = None
    ticker: str | None = None
    form_type: str | None = None
    answer: str
    source_pages: str | None = None
