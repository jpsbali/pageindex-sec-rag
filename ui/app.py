"""Streamlit teaching UI for the SEC Financial RAG system.

Students can ingest SEC filings or PDFs, ask questions, and explore the
PageIndex tree that powers the retrieval — all through the app service API.
"""

import os

import httpx
import streamlit as st

APP_URL = os.getenv("APP_URL", "http://localhost:8080")

st.set_page_config(page_title="SEC Financial RAG", layout="wide")
st.title("📊 SEC Financial RAG — Vectorless Retrieval with PageIndex")
st.caption(
    "Ask natural-language questions about SEC filings. No vector database, no "
    "chunking — an LLM reasons over a hierarchical tree index. "
    f"Backend: `{APP_URL}`"
)


@st.cache_data(ttl=10, show_spinner=False)
def fetch_documents() -> list[dict]:
    resp = httpx.get(f"{APP_URL}/documents", timeout=30)
    resp.raise_for_status()
    return resp.json()["documents"]


@st.cache_data(ttl=60, show_spinner=False)
def fetch_tree(doc_id: str) -> dict:
    resp = httpx.get(f"{APP_URL}/documents/{doc_id}/tree", timeout=60)
    resp.raise_for_status()
    return resp.json()


def doc_label(doc: dict) -> str:
    parts = [doc["doc_id"][:8], doc.get("filename", "untitled")]
    ticker = doc.get("ticker")
    if ticker:
        parts.append(f"({ticker} {doc.get('form_type') or ''})")
    return " — ".join(parts)


# ─────────────────────────────── ingestion ───────────────────────────────

st.header("1️⃣ Ingest documents")

tab_sec, tab_pdf = st.tabs(["From SEC EDGAR", "Upload a PDF"])

with tab_sec:
    col1, col2, col3 = st.columns(3)
    ticker = col1.text_input("Ticker", value="AAPL").upper().strip()
    form_type = col2.selectbox("Form type", ["10-Q", "10-K", "8-K"])
    limit = col3.number_input("Filings to fetch", min_value=1, max_value=10, value=1)
    st.caption(
        "⏱ 8-K ≈ 1 min · 10-Q ≈ 8–15 min · 10-K ≈ 15–30 min. "
        "Summaries are generated one node at a time to stay within rate limits."
    )
    if st.button("Fetch & index from SEC", type="primary"):
        with st.spinner(f"Fetching and indexing {ticker} {form_type}… keep this tab open."):
            try:
                resp = httpx.post(
                    f"{APP_URL}/ingest/sec",
                    json={"ticker": ticker, "form_type": form_type, "limit": limit},
                    timeout=2400,
                )
            except httpx.HTTPError as exc:
                st.error(f"Request failed: {exc}")
            else:
                data = resp.json()
                for item in data.get("ingested", []):
                    st.success(
                        f"Indexed {item['ticker']} {item['form_type']} "
                        f"(period {item.get('period_of_report')}) → `{item['doc_id']}`"
                    )
                for err in data.get("errors", []):
                    st.error(err)
                if resp.status_code >= 400:
                    st.error(data.get("detail", f"HTTP {resp.status_code}"))
                st.cache_data.clear()

with tab_pdf:
    uploaded = st.file_uploader("Choose a PDF", type=["pdf"])
    if uploaded and st.button("Index uploaded PDF", type="primary"):
        with st.spinner(f"Indexing {uploaded.name}…"):
            try:
                resp = httpx.post(
                    f"{APP_URL}/ingest/pdf",
                    files={"file": (uploaded.name, uploaded.getvalue(), "application/pdf")},
                    timeout=2400,
                )
            except httpx.HTTPError as exc:
                st.error(f"Request failed: {exc}")
            else:
                if resp.status_code == 200:
                    data = resp.json()
                    st.success(
                        f"Indexed {data['filename']} → `{data['doc_id']}` "
                        f"({data['nodes']} nodes, {data['pages']} pages)"
                    )
                    st.cache_data.clear()
                else:
                    st.error(resp.json().get("detail", f"HTTP {resp.status_code}"))


# ─────────────────────────── document picker ─────────────────────────────

st.header("2️⃣ Pick a document")

try:
    documents = fetch_documents()
except httpx.HTTPError as exc:
    st.error(f"Cannot reach the app service at {APP_URL}: {exc}")
    st.stop()

if not documents:
    st.info("No documents indexed yet — ingest one above.")
    st.stop()

selected = st.selectbox(
    "Document",
    documents,
    format_func=doc_label,
    key="selected_doc",
)

doc_id = selected["doc_id"]
meta_cols = st.columns(4)
meta_cols[0].metric("Ticker", selected.get("ticker") or "—")
meta_cols[1].metric("Form", selected.get("form_type") or "—")
meta_cols[2].metric("Filed at", (selected.get("filed_at") or "—")[:10])
meta_cols[3].metric("Source", selected.get("source") or "—")

# ─────────────────────────────── retrieval ───────────────────────────────

st.header("3️⃣ Ask a question")

query = st.text_input(
    "Question",
    placeholder="e.g. What was the total revenue and net income for the quarter?",
)

if st.button("Retrieve answer", type="primary", disabled=not query):
    with st.spinner("The LLM is scanning the tree and reading pages…"):
        try:
            resp = httpx.post(
                f"{APP_URL}/retrieve",
                json={"query": query, "doc_id": doc_id},
                timeout=600,
            )
        except httpx.HTTPError as exc:
            st.error(f"Request failed: {exc}")
        else:
            if resp.status_code != 200:
                st.error(resp.json().get("detail", f"HTTP {resp.status_code}"))
            else:
                data = resp.json()
                st.markdown(data["answer"])
                st.divider()
                st.caption(
                    f"📍 Source pages: **{data.get('source_pages') or 'n/a'}** · "
                    f"document `{data['doc_id']}`"
                )

# ──────────────────────────── tree explorer ──────────────────────────────

st.header("4️⃣ Explore the PageIndex tree")
st.caption(
    "This is the hierarchical index the LLM reasons over — like a table of "
    "contents with a summary per section. Expand nodes to walk the hierarchy, "
    "and open a node's source pages to see the raw text it covers."
)


def render_node(node: dict, pages: list[dict], depth: int = 0):
    title = (node.get("title") or "Untitled").strip()
    start, end = node.get("start_index"), node.get("end_index")
    page_range = f" · pp. {start}–{end}" if start and end else ""
    node_id = node.get("node_id", "")
    label = f"**{title}**{page_range}"
    children = node.get("nodes") or []

    with st.expander(label, expanded=depth < 1):
        if node_id:
            st.caption(f"node `{node_id}`")
        summary = (node.get("summary") or "").strip()
        if summary:
            st.markdown(summary)
        else:
            st.caption("_no summary_")
        if start and end and start <= len(pages):
            with st.expander("📄 Source pages"):
                for p in pages[start - 1 : end]:
                    st.markdown(f"**Page {p['page']}**")
                    st.text(p.get("content", "")[:3000] or "_(no extractable text)_")
        for child in children:
            render_node(child, pages, depth + 1)


try:
    tree_data = fetch_tree(doc_id)
except httpx.HTTPError as exc:
    st.error(f"Could not load tree: {exc}")
else:
    tree, pages = tree_data["tree"], tree_data["pages"]
    st.caption(f"{len(tree)} top-level nodes · {len(pages)} pages extracted")
    for node in tree:
        render_node(node, pages)
    with st.expander("🧾 Raw tree JSON"):
        st.json(tree_data)
