# POSEIDON — hackathon slice

AI-native Stewardship Copilot (PS-4) for the Hydris AI DataCraft'26 build challenge, grounded in
the real 648-site dataset and the PWI Methodology Guide from `../Hydris Hackathon/`.

Scope decisions made for the 36-hour build (see conversation for the full rationale):
- **No MongoDB / no monthly lifecycle.** Data is loaded once from the workbook into local parquet
  + a FAISS index. `Hydris Hackathon\...` is treated as read-only and never modified.
- **Local Ollama (`qwen3:4b` + `nomic-embed-text`).** Offline-safe, no API keys, no venue-wifi risk.
- **Numbers are never LLM-generated.** `engine/scoring.py` computes every number deterministically
  from the real data or from a clearly-labeled illustrative PWI worked example; the LLM only
  narrates what those functions returned, with a citation (source/formula/assumptions/confidence/
  timestamp) attached to every answer.

## Run it

```
cd poseidon
source .venv/Scripts/activate        # Windows: .venv\Scripts\activate
python scripts/run_all.py            # starts FastAPI on :8000 and Streamlit on :8501
```

Then open the Streamlit URL it prints (usually http://localhost:8501).

If you change the source `.docx`/`.xlsx` reference files, re-run:
```
python scripts/extract_data.py
python rag/build_index.py
```

## Layout
- `engine/scoring.py` — deterministic risk/prioritization/PWI math, every result carries a citation
- `rag/` — FAISS index + retrieval over the PWI/WQBA methodology text
- `app/router.py` — turns a question into an engine call (no LLM function-calling, so a small
  local model can't flake mid-demo)
- `app/llm.py` — narrates engine/RAG output into the 7-part response; falls back to a template if
  the model call fails, so the app never dies on stage
- `app/main.py` — FastAPI `/ask` endpoint
- `app/streamlit_app.py` — chat-first water-themed UI

## What's deliberately NOT built (say this in the pitch)
Excel-upload pipeline, schema validation UI, monthly snapshots/archival, MongoDB persistence —
all real POSEIDON.md features, scoped out on purpose for the 36-hour build. Framed as "Phase 2."
