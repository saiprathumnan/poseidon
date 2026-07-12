"""Load the FAISS index and expose a simple retrieve() function with citations."""

from datetime import datetime, timezone
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings

INDEX_DIR = Path(__file__).resolve().parents[1] / "data" / "faiss_index"

SOURCE_LABELS = {
    "pwi_methodology": "PWI_Methodology_and_Calculation_Guide.docx",
    "pwi_explained": "PWI_Explained.docx",
    "wqba_reference": "Hydris_Build_Challenge_WQBA_Reference.docx",
}

_store = None


def _get_store():
    global _store
    if _store is None:
        embeddings = OllamaEmbeddings(model="nomic-embed-text")
        _store = FAISS.load_local(str(INDEX_DIR), embeddings, allow_dangerous_deserialization=True)
    return _store


def retrieve(query: str, k: int = 4) -> tuple[list[str], dict]:
    """Return (passages, citation) for the top-k methodology chunks matching query."""
    store = _get_store()
    results = store.similarity_search_with_score(query, k=k)
    passages = []
    sources = set()
    for doc, score in results:
        passages.append(doc.page_content)
        sources.add(SOURCE_LABELS.get(doc.metadata.get("source"), doc.metadata.get("source", "unknown")))

    citation = {
        "source": "; ".join(sorted(sources)) if sources else "no match found",
        "formula": "semantic similarity search (nomic-embed-text embeddings, FAISS, top-k=%d)" % k,
        "assumptions": "Retrieved passages are the model's best textual match, not guaranteed complete or exhaustive.",
        "confidence": "Medium (retrieval quality depends on embedding similarity, not verified relevance)",
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    return passages, citation
