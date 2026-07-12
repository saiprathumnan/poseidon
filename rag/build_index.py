"""
Build a local FAISS index over the PWI/WQBA methodology text chunks
(produced by scripts/extract_data.py) using Ollama's nomic-embed-text model.

Run once (or whenever data/methodology_corpus changes):
    python rag/build_index.py
"""

from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings
from langchain_core.documents import Document

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
CORPUS_DIR = DATA_DIR / "methodology_corpus"
INDEX_DIR = DATA_DIR / "faiss_index"


def main():
    files = sorted(CORPUS_DIR.glob("*.txt"))
    if not files:
        raise SystemExit(f"No corpus files found in {CORPUS_DIR}. Run scripts/extract_data.py first.")

    docs = []
    for f in files:
        text = f.read_text(encoding="utf-8")
        source_doc = f.stem.rsplit("_", 1)[0]  # e.g. pwi_methodology_003 -> pwi_methodology
        docs.append(Document(page_content=text, metadata={"source": source_doc, "chunk_file": f.name}))

    print(f"Embedding {len(docs)} chunks with nomic-embed-text via Ollama ...")
    embeddings = OllamaEmbeddings(model="nomic-embed-text")
    store = FAISS.from_documents(docs, embeddings)

    INDEX_DIR.mkdir(exist_ok=True)
    store.save_local(str(INDEX_DIR))
    print(f"Saved FAISS index to {INDEX_DIR} ({len(docs)} vectors)")


if __name__ == "__main__":
    main()
