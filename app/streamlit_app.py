"""POSEIDON - AI Water Stewardship Operating System. Streamlit front end.

Renders the business-first answer envelope computed by analytics/*:
KPIs from executive_metrics, charts from visualization_data, tables from
rankings, statistics verbatim - the LLM only wrote the prose sections.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

API_BASE = "http://127.0.0.1:8000"
OCEAN_SEQ = ["#0B4C6D", "#1B7FA6", "#2E9EC4", "#4FD1D9", "#7FE3E9", "#A9EDF1", "#C9F4F6", "#E4F9FA"]
DARK_TEXT = "#0E2A35"

st.set_page_config(page_title="POSEIDON — Water Stewardship OS", page_icon="\U0001F30A", layout="wide")

WATER_CSS = """
<style>
:root {
    --ocean-deep: #062A3E;
    --ocean: #0B4C6D;
    --ocean-light: #1B7FA6;
    --aqua: #4FD1D9;
    --foam: #EAF7F8;
    --ink: #0E2A35;
    --glass-bg: rgba(255,255,255,0.55);
    --glass-border: rgba(255,255,255,0.35);
}
.stApp {
    background: radial-gradient(1200px 600px at 20% -10%, #E4F5F7 0%, #F7FCFC 45%, #FFFFFF 100%);
}
/* Keep every piece of text dark on the light water background, regardless of
   the viewer's system dark-mode preference (belt-and-braces with config.toml). */
.stApp, .stApp p, .stApp li, .stApp label, .stApp td, .stApp th,
.stApp [data-testid="stMarkdownContainer"] { color: var(--ink); }
.stApp [data-testid="stChatInput"] textarea { color: var(--ink); }
h1, h2, h3 { color: var(--ocean-deep) !important; }
.poseidon-hero {
    text-align: center;
    padding: 3.5rem 1rem 1.5rem;
}
.poseidon-hero .logo {
    font-size: 3.2rem;
    font-weight: 800;
    letter-spacing: 0.02em;
    background: linear-gradient(120deg, var(--ocean) 0%, var(--aqua) 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}
.poseidon-hero .tagline {
    color: var(--ocean-light);
    font-size: 1.05rem;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    margin-top: 0.25rem;
    font-weight: 600;
}
.glass-card {
    background: var(--glass-bg);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid var(--glass-border);
    border-radius: 16px;
    padding: 1.4rem 1.6rem;
    margin-bottom: 1rem;
    box-shadow: 0 8px 32px rgba(11,76,109,0.10);
    transition: transform 0.15s ease, box-shadow 0.15s ease;
}
.glass-card:hover { box-shadow: 0 12px 40px rgba(11,76,109,0.16); }
.kpi-card {
    background: linear-gradient(160deg, rgba(255,255,255,0.85) 0%, rgba(228,245,247,0.7) 100%);
    border: 1px solid rgba(27,127,166,0.18);
    border-radius: 14px;
    padding: 0.9rem 1.1rem;
    box-shadow: 0 6px 22px rgba(11,76,109,0.08);
    height: 100%;
}
.kpi-card .kpi-label {
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #4A6B78;
    margin-bottom: 0.2rem;
}
.kpi-card .kpi-value {
    font-size: 1.45rem;
    font-weight: 800;
    color: var(--ocean);
    line-height: 1.15;
    word-break: break-word;
}
.stat-line {
    font-size: 0.88rem;
    color: var(--ink);
    padding: 0.15rem 0;
}
.stat-line b { color: var(--ocean-deep); }
.evidence-card {
    background: rgba(11,76,109,0.06);
    border-left: 3px solid var(--ocean-light);
    border-radius: 0 10px 10px 0;
    padding: 0.7rem 1rem;
    font-size: 0.85rem;
    color: #24475A;
    margin-top: 0.5rem;
}
.evidence-card b { color: var(--ocean-deep); }
.suggested-q button {
    border-radius: 999px !important;
    border: 1px solid var(--ocean-light) !important;
    color: var(--ocean) !important;
    background: white !important;
}
.confidence-pill {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.04em;
}
.conf-high { background: #DDF3E4; color: #1B7A45; }
.conf-medium { background: #FDF0D5; color: #9A6400; }
.conf-low { background: #FBE0DE; color: #B23A2E; }
</style>
"""
st.markdown(WATER_CSS, unsafe_allow_html=True)


def confidence_class(confidence: str) -> str:
    c = (confidence or "").lower()
    if c.startswith("high"):
        return "conf-high"
    if c.startswith("medium"):
        return "conf-medium"
    return "conf-low"


def render_kpi_row(metrics: dict):
    if not metrics:
        return
    cols = st.columns(len(metrics))
    for col, (label, value) in zip(cols, metrics.items()):
        if isinstance(value, float):
            value = f"{value:g}"
        col.markdown(
            f"""<div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            </div>""",
            unsafe_allow_html=True,
        )


def render_statistics(stats: dict):
    for label, val in stats.items():
        if isinstance(val, dict) and val and all(isinstance(v, dict) for v in val.values()):
            st.markdown(f'<div class="stat-line"><b>{label}</b></div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(val).T, use_container_width=True)
        elif isinstance(val, dict):
            inline = " &nbsp;·&nbsp; ".join(f"{k}: <b>{v}</b>" for k, v in val.items())
            st.markdown(f'<div class="stat-line"><b>{label}</b> — {inline}</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="stat-line"><b>{label}:</b> {val}</div>', unsafe_allow_html=True)


def render_evidence(citation: dict):
    cls = confidence_class(citation.get("confidence", ""))
    st.markdown(
        f"""<div class="evidence-card">
        <span class="confidence-pill {cls}">{citation.get('confidence','')}</span><br>
        <b>Source:</b> {citation.get('source','')}<br>
        <b>Formula:</b> {citation.get('formula','')}<br>
        <b>Assumptions:</b> {citation.get('assumptions','')}<br>
        <b>As of:</b> {citation.get('timestamp','')}
        </div>""",
        unsafe_allow_html=True,
    )


def _style(fig):
    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font_color=DARK_TEXT,
        title_font_color="#062A3E",
        margin=dict(t=48, b=8, l=8, r=8),
    )
    return fig


def render_visualization(viz: dict):
    df = pd.DataFrame(viz["data"])
    if df.empty:
        return
    vtype = viz["type"]
    if vtype in ("bar", "grouped_bar"):
        fig = px.bar(
            df, x=viz.get("x"), y=viz.get("y"), color=viz.get("color"),
            barmode="group" if vtype == "grouped_bar" else "relative",
            title=viz["title"], color_discrete_sequence=OCEAN_SEQ,
        )
        st.plotly_chart(_style(fig), use_container_width=True)
    elif vtype == "pie":
        fig = px.pie(
            df, names=viz.get("names"), values=viz.get("values"),
            title=viz["title"], hole=0.45, color_discrete_sequence=OCEAN_SEQ,
        )
        st.plotly_chart(_style(fig), use_container_width=True)
    elif vtype == "treemap":
        fig = px.treemap(
            df, path=viz.get("path"), values=viz.get("values"),
            title=viz["title"], color_discrete_sequence=OCEAN_SEQ,
        )
        st.plotly_chart(_style(fig), use_container_width=True)
    elif vtype == "choropleth":
        fig = px.choropleth(
            df, locations=viz.get("locations"), locationmode="country names",
            color=viz.get("values"), title=viz["title"],
            color_continuous_scale=["#E4F9FA", "#4FD1D9", "#1B7FA6", "#0B4C6D"],
        )
        fig.update_geos(showcountries=True, countrycolor="rgba(11,76,109,0.25)", showframe=False)
        st.plotly_chart(_style(fig), use_container_width=True)
    elif vtype == "line":
        fig = px.line(df, x=viz.get("x"), y=viz.get("y"), color=viz.get("color"),
                      title=viz["title"], color_discrete_sequence=OCEAN_SEQ)
        st.plotly_chart(_style(fig), use_container_width=True)
    elif vtype == "table":
        st.markdown(f"**{viz['title']}**")
        st.dataframe(df, use_container_width=True, hide_index=True)
    elif vtype == "cell_grid":
        st.markdown(f"**{viz['title']}**")
        cols = st.columns(len(df))
        for col, (_, row) in zip(cols, df.iterrows()):
            with col:
                st.markdown(
                    f"""<div class="glass-card" style="text-align:center;">
                    <div style="font-size:0.75rem;color:#5A7A85;text-transform:uppercase;letter-spacing:0.05em;">{row['pillar']}</div>
                    <div style="font-size:1.6rem;font-weight:700;color:#0B4C6D;">{row['pillar_score']:.2f}</div>
                    <div style="font-size:0.75rem;color:#5A7A85;">Avail {row['availability']:.2f} · Access {row['accessibility']:.2f} · Quality {row['quality']:.2f}</div>
                    </div>""",
                    unsafe_allow_html=True,
                )
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)


def call_ask(question: str) -> dict:
    # Must sit above the backend's 180s LLM cap (llm.TIMEOUT_S) or the UI gives up
    # right before the answer arrives; CPU inference runs 70-125s per question.
    resp = requests.post(f"{API_BASE}/ask", json={"question": question}, timeout=210)
    resp.raise_for_status()
    return resp.json()


def render_answer(answer: dict, turn_idx: int):
    # 1. Executive summary + KPI headline row
    st.markdown('<div class="glass-card">', unsafe_allow_html=True)
    st.subheader("Executive Summary")
    st.write(answer["executive_summary"])
    st.markdown("</div>", unsafe_allow_html=True)
    render_kpi_row(answer.get("executive_metrics", {}))

    # 2. Business insights  |  3. Important statistics
    col1, col2 = st.columns([1, 1])
    with col1:
        st.markdown('<div class="glass-card">', unsafe_allow_html=True)
        st.markdown("**Business Insights**")
        for f in answer["business_insights"]:
            st.markdown(f"- {f}")
        st.markdown("</div>", unsafe_allow_html=True)
    with col2:
        st.markdown('<div class="glass-card">', unsafe_allow_html=True)
        st.markdown("**Important Statistics**")
        if answer.get("important_statistics"):
            render_statistics(answer["important_statistics"])
        else:
            st.caption("No numeric statistics for this question.")
        st.markdown("</div>", unsafe_allow_html=True)

    # 4. Evidence
    st.markdown('<div class="glass-card">', unsafe_allow_html=True)
    st.markdown("**Supporting Evidence**")
    for citation in answer["supporting_evidence"]:
        render_evidence(citation)
    st.markdown("</div>", unsafe_allow_html=True)

    # 5. Recommendations
    st.markdown('<div class="glass-card">', unsafe_allow_html=True)
    st.markdown("**Recommendations**")
    for r in answer["recommendations"]:
        st.markdown(f"- {r}")
    st.markdown("</div>", unsafe_allow_html=True)

    # 6. Dynamic dashboard: charts from visualization_data + table from rankings
    if answer["visualizations"] or answer.get("rankings"):
        st.markdown('<div class="glass-card">', unsafe_allow_html=True)
        st.markdown("**Dynamic Dashboard**")
        vizzes = answer["visualizations"]
        for i in range(0, len(vizzes), 2):
            pair = vizzes[i:i + 2]
            if len(pair) == 2 and all(v["type"] != "table" for v in pair):
                c1, c2 = st.columns(2)
                with c1:
                    render_visualization(pair[0])
                with c2:
                    render_visualization(pair[1])
            else:
                for v in pair:
                    render_visualization(v)
        if answer.get("rankings"):
            st.markdown("**Rankings**")
            st.dataframe(pd.DataFrame(answer["rankings"]), use_container_width=True, hide_index=True)
        st.markdown("</div>", unsafe_allow_html=True)

    # 7. Follow-ups
    if answer["follow_up_questions"]:
        st.markdown("**Suggested follow-ups**")
        cols = st.columns(len(answer["follow_up_questions"]))
        for i, (col, fq) in enumerate(zip(cols, answer["follow_up_questions"])):
            with col:
                if st.button(fq, key=f"fu-{turn_idx}-{i}"):
                    st.session_state["pending_question"] = fq
                    st.rerun()


SUGGESTED = [
    "Which country has the highest flood risk?",
    "Where should we prioritise investment?",
    "Which industry concentrates the most risk?",
    "Run a water-stress scenario analysis",
    "Show me how the PWI score is calculated",
]

if "history" not in st.session_state:
    st.session_state["history"] = []
if "pending_question" not in st.session_state:
    st.session_state["pending_question"] = None

if not st.session_state["history"]:
    st.markdown(
        """<div class="poseidon-hero">
        <div class="logo">POSEIDON</div>
        <div class="tagline">Ask &middot; Analyze &middot; Act</div>
        </div>""",
        unsafe_allow_html=True,
    )

question = st.chat_input("Ask about basin risk, site prioritisation, or Positive Water Impact...")

if not st.session_state["history"]:
    st.markdown('<div class="suggested-q">', unsafe_allow_html=True)
    cols = st.columns(len(SUGGESTED))
    for col, sq in zip(cols, SUGGESTED):
        with col:
            if st.button(sq, key=f"sugg-{sq}"):
                st.session_state["pending_question"] = sq
                st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

active_question = question or st.session_state.pop("pending_question", None)

if active_question:
    st.session_state["history"].append({"question": active_question, "answer": None, "error": None})

# Replay everything already answered from cache - only the newest turn hits the backend.
for turn_idx, turn in enumerate(st.session_state["history"]):
    st.chat_message("user").write(turn["question"])
    with st.chat_message("assistant"):
        if turn["answer"] is not None:
            render_answer(turn["answer"], turn_idx)
        elif turn["error"] is not None:
            st.error(turn["error"])
        else:
            with st.spinner("POSEIDON is computing analytics and briefing the narrator..."):
                try:
                    turn["answer"] = call_ask(turn["question"])
                    render_answer(turn["answer"], turn_idx)
                except requests.exceptions.ConnectionError:
                    turn["error"] = "Can't reach the POSEIDON backend. Start it with `python scripts/run_all.py`."
                    st.error(turn["error"])
                except Exception as e:
                    turn["error"] = f"Something went wrong: {e}"
                    st.error(turn["error"])
