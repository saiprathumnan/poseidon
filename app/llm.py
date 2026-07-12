"""
LLM narration layer. The model is an EXECUTIVE ANALYST, not a data scientist:
analytics/* computes every number with pandas; the model receives that
structured JSON envelope (metrics, statistics, summary facts) - never raw
dataframe rows - and only explains, summarizes, and recommends in executive
language. Two paths:

  1. Analytics questions: narrate an AnalyticsResult envelope.
  2. Methodology questions (rag_only): answer from retrieved passages only.

Calls go straight to Ollama's REST API rather than through langchain-ollama:
qwen3 is a thinking model and langchain-ollama 0.2.x can't pass Ollama's
`think: false`, so the <think> block silently ate the whole num_predict budget
and returned empty content (verified: 96s -> ''). The raw API with
think=false + format=json returns valid JSON on CPU.

Every LLM call is wrapped so a slow/flaky local model can't take the demo
down: on any error we fall back to a deterministic narrative built straight
from the analytics envelope, so answers stay grounded even if the model
glitches mid-demo.
"""

from __future__ import annotations

import json

import requests

from analytics.base import AnalyticsResult

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = "qwen3:4b"
TIMEOUT_S = 180  # hard cap per query; past this the deterministic fallback answers

NARRATIVE_KEYS = ["executive_summary", "business_insights", "recommendations", "follow_up_questions"]


def _chat_json(system: str, user: str) -> dict:
    payload = {
        "model": MODEL_NAME,
        "think": False,           # disable qwen3 reasoning tokens entirely
        "format": "json",         # constrain decoding to valid JSON
        "stream": False,
        "keep_alive": "30m",      # keep the model warm between demo questions
        "options": {"temperature": 0.2, "num_predict": 500},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    resp = requests.post(OLLAMA_URL, json=payload, timeout=TIMEOUT_S)
    resp.raise_for_status()
    content = resp.json()["message"]["content"]
    try:
        out = json.loads(content)
    except json.JSONDecodeError:
        # num_predict can cut the object off mid-string; keep the valid prefix
        # (exec summary + insights come first) rather than losing the whole answer.
        out = _salvage_truncated_json(content)
    if "executive_summary" not in out:  # malformed shape -> trigger the deterministic fallback
        raise ValueError("model JSON missing required keys")
    return out


def _salvage_truncated_json(text: str) -> dict:
    """Parse the longest valid-JSON prefix of a generation that was cut off mid-object."""
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in model output")
    text = text[start:]
    for cut in range(len(text), 1, -1):
        prefix = text[:cut].rstrip().rstrip(",:")
        stack, in_str, esc = [], False, False
        for ch in prefix:
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch in "{[":
                stack.append(ch)
            elif ch in "}]":
                if stack:
                    stack.pop()
        candidate = prefix + ('"' if in_str else "")
        candidate += "".join("}" if b == "{" else "]" for b in reversed(stack))
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise ValueError("unsalvageable truncated JSON")


NARRATIVE_SYSTEM_PROMPT = """You are POSEIDON, a senior water-stewardship strategy consultant \
presenting to executives. You receive pre-computed analytics: KPI metrics, statistics, summary \
facts, and recommendation inputs. All numbers are already calculated - your job is ONLY to \
communicate them with consulting-grade clarity. Never invent, recompute, or extrapolate a number; \
quote only figures present in the input.

Style: decisive, quantified, board-ready. Lead with the "so what". Name concentrations, gaps, \
and priorities explicitly (e.g. "Vietnam accounts for 41% of severe flood exposure, driven \
primarily by textile operations - making it the natural first target for resilience investment").

Respond with ONLY a JSON object:
{
  "executive_summary": "3-4 decisive sentences answering the question with the key figures",
  "business_insights": ["3-5 insights, each one quantified sentence with a business implication"],
  "recommendations": ["2-3 specific, actionable moves phrased as decisions"],
  "follow_up_questions": ["3 natural next questions an executive would ask"]
}
Be concise - the whole JSON under 320 words."""


def _envelope_for_prompt(result: AnalyticsResult) -> str:
    """Compact JSON the model narrates: everything except chart specs and long tables."""
    return json.dumps(
        {
            "executive_metrics": result.executive_metrics,
            "statistics": result.statistics,
            "summary": result.summary,
            "top_rankings": result.rankings[:5],
            "recommendation_inputs": result.recommendations_input,
            "evidence_confidence": result.citation.get("confidence", ""),
            "evidence_assumptions": result.citation.get("assumptions", "")[:300],
        },
        default=str,
    )


def generate_narrative(question: str, result: AnalyticsResult) -> dict:
    prompt = (
        f"Executive question: {question}\n"
        f"Analysis type: {result.intent}\n"
        f"Pre-computed analytics JSON:\n{_envelope_for_prompt(result)}\n"
    )
    try:
        return _chat_json(NARRATIVE_SYSTEM_PROMPT, prompt)
    except Exception:
        return _fallback_narrative(result)


RAG_SYSTEM_PROMPT = """You are POSEIDON, a senior water-stewardship strategy consultant. \
Answer the question using ONLY the retrieved passages below, which come from Hydris's own \
PWI/WQBA methodology documents. If the passages don't answer it, say so plainly - never guess. \
Write for an executive: crisp, structured, no filler. Respond with ONLY a JSON object:
{
  "executive_summary": "3-4 sentences answering the question directly",
  "business_insights": ["3-5 key takeaways drawn strictly from the passages"],
  "recommendations": ["2-3 practical next steps"],
  "follow_up_questions": ["3 natural next questions"]
}
Be concise - the whole JSON under 320 words."""


def generate_rag_narrative(question: str, passages: list[str], citation: dict) -> dict:
    prompt = (
        f"Executive question: {question}\n\n"
        f"Retrieved passages:\n" + "\n---\n".join(passages) + "\n\n"
        f"Citation: {json.dumps(citation, default=str)}\n"
    )
    try:
        return _chat_json(RAG_SYSTEM_PROMPT, prompt)
    except Exception:
        return {
            "executive_summary": passages[0][:280] if passages else "No matching methodology passage found.",
            "business_insights": [p[:180] for p in passages[:3]],
            "recommendations": ["Consult the PWI Methodology Guide directly for the full formula set."],
            "follow_up_questions": [
                "What is the PWI worked-example score for an illustrative site?",
                "Which country concentrates the most severe risk?",
                "How is the replenishment target split across Site / Sub-Basin / Basin?",
            ],
        }


def _fallback_narrative(result: AnalyticsResult) -> dict:
    """Deterministic narrative straight from the analytics envelope if the LLM is unavailable.

    Because analytics now pre-computes the business story, this fallback still reads like
    an answer (metrics + facts), not a dataframe dump.
    """
    metric_lines = [f"{k}: {v}" for k, v in result.executive_metrics.items()]
    summary_bits = "; ".join(
        f"{k.replace('_', ' ')} = {v}" for k, v in result.summary.items()
        if isinstance(v, (str, int, float))
    )
    rec_bits = [
        f"Act on {k.replace('_', ' ')}: {v}" for k, v in result.recommendations_input.items()
        if isinstance(v, (str, int, float))
    ]
    return {
        "executive_summary": (
            f"{metric_lines[0] if metric_lines else 'Analysis complete'}. "
            f"{summary_bits[:260]} (Narration model unavailable - figures shown directly from the analytics engine.)"
        ),
        "business_insights": metric_lines[:5],
        "recommendations": rec_bits[:3] or ["Re-run the query - the local narration model may have been momentarily unavailable."],
        "follow_up_questions": [
            "Which country concentrates the most severe risk?",
            "Where should we prioritise investment?",
            "Run a water-stress scenario analysis.",
        ],
    }
