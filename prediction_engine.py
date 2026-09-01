"""
prediction_engine.py
---------------------
Phase 2 of the Decision Intelligence redesign: the Prediction / Strategic
Reasoning Engine.

Unlike engine.py (text-to-SQL over enterprise data) or decision_engine.py
(pandas metrics over enterprise data), this module never touches the
ingested CSVs directly. It is called only for questions the enterprise
dataset structurally cannot answer -- hypotheticals, scenario planning,
strategic "should we..." questions -- and reasons from hydrology and water
stewardship domain knowledge via Gemini.

It NEVER invents enterprise numbers. When decision_engine output is passed
in as grounding context, Gemini is instructed to treat those as the only
real figures and to label everything else as an assumption with a stated
confidence.

The Gemini API key is read from .env at call time, exactly like
earthdata_service.py reads EARTHDATA_TOKEN -- never hardcoded, logged, or
included in any returned payload.
"""

import json
import os

import requests

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


def _read_key() -> str | None:
    """Parse GEMINI_API_KEY from .env manually. Never logs the value."""
    try:
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("GEMINI_API_KEY="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
                    return value or None
    except Exception:
        return None
    return None


WANTS_PREDICTION = (
    "what if", "what happens if", "should we", "should i", "hypothetical",
    "expand into", "expand to", "invest in", "invest into", "which country should",
    "compare north", "compare south", "scenario", "if rainfall", "if we ",
    "if groundwater", "if climate", "likely risk", "future risk", "next 5 years",
    "next five years", "forecast for", "plan for", "strategy",
)


def wants_prediction(question: str) -> bool:
    q = question.lower()
    return any(k in q for k in WANTS_PREDICTION)


SYSTEM_INSTRUCTION = """You are Poseidon's Strategic Reasoning Engine, an expert water \
stewardship consultant. You answer hypothetical, scenario-planning and strategic \
"what should we do" questions that a company's own enterprise dataset cannot answer \
directly.

Rules:
1. If real enterprise metrics are supplied below under ENTERPRISE DATA, treat them as \
the only ground truth numbers. Never contradict them.
2. For everything else, reason from hydrology, climate science, river basin \
characteristics and water stewardship best practice. Explicitly label this reasoning \
as an assumption or estimate -- never present it as a measured fact.
3. Structure your answer as:
   - Likely risks
   - Likely opportunities
   - Business impact
   - Recommended strategy
   - Confidence (0-1) and the reasoning/assumptions behind that confidence
4. Be concise and concrete. Do not pad with disclaimers beyond what rule 2 requires."""


def ask_prediction_engine(question: str, enterprise_context: dict | None = None) -> dict:
    """Returns {"text": str, "confidence": float|None, "model": str} or raises
    on a genuine provider failure (network/auth/quota) -- the caller decides
    how to surface that, same pattern as engine.py's ollama calls."""
    api_key = _read_key()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured in .env")

    context_block = (
        f"\n\nENTERPRISE DATA (verified, from the ingested portfolio):\n"
        f"{json.dumps(enterprise_context, indent=2)}"
        if enterprise_context else
        "\n\nENTERPRISE DATA: none available for this question -- reason from domain "
        "knowledge only and say so explicitly."
    )

    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [{"role": "user", "parts": [{"text": question + context_block}]}],
        # Interactive chat latency matters more than exhaustive chain-of-thought
        # here; cap 2.5 Flash's default "thinking" budget so a strategic
        # question answers in a few seconds instead of tens of seconds.
        "generationConfig": {"temperature": 0.4, "thinkingConfig": {"thinkingBudget": 256}},
    }

    # A single attempt (no retry loop -- this path is often reached only
    # *after* three text-to-SQL retries have already run in engine.py, and a
    # retry here would compound into a multi-minute worst case). Live testing
    # showed genuine (non-hung) Gemini latency up to ~65s for open-ended
    # regional-comparison prompts even with a capped thinking budget, so the
    # timeout needs headroom above that rather than cutting off a real answer.
    r = requests.post(GEMINI_URL, params={"key": api_key}, json=body, timeout=100)
    r.raise_for_status()
    data = r.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return {"text": text, "model": GEMINI_MODEL}
