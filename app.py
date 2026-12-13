"""Streamlit UI: run the agent, answer its clarifying questions, optionally approve the search plan.

    streamlit run app.py
"""
import json
import os
import uuid

import streamlit as st
from langgraph.types import Command

from talent_scout.config import get_settings
from talent_scout.graph import build_graph
from talent_scout.memory import load_store, save_store
from talent_scout.preflight import preflight
from talent_scout.ui import BG3D, CSS, HERO, brief_html, steps_html

st.set_page_config(page_title="Talent Market Scout", page_icon="🔎", layout="wide", initial_sidebar_state="auto")
st.markdown(CSS + BG3D, unsafe_allow_html=True)


@st.cache_resource
def get_graph(mock: bool):
    """One graph (and one MemorySaver checkpointer) per server process, so a paused thread survives reruns."""
    s = get_settings()
    store = load_store(s.memory_path)
    if mock:
        from talent_scout.mock import mock_models, mock_search_jobs
        return build_graph(models=mock_models(), jobs_tool=mock_search_jobs, store=store), store
    return build_graph(store=store), store


def has_live_keys() -> bool:
    s = get_settings()
    llm_key = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google": "GOOGLE_API_KEY"}.get(s.provider)
    return bool(os.getenv(llm_key or "") and s.adzuna_app_id and s.adzuna_app_key)


ss = st.session_state
for k, v in {"thread_id": None, "pending": None, "result": None, "error": None}.items():
    ss.setdefault(k, v)

with st.sidebar:
    st.title("🔎 Settings")
    mock = st.toggle("Mock mode (synthetic data, no API keys)", value=not has_live_keys())
    approve = st.checkbox("Let me approve / edit the search plan first", value=False)
    user_id = st.text_input("User ID (for remembered preferences)", value="demo")
    if mock:
        st.warning("Mock mode: all postings are synthetic. Do not treat the numbers as real market data.")
    elif not has_live_keys():
        st.error("Set your LLM key and ADZUNA_APP_ID / ADZUNA_APP_KEY in .env, or switch on mock mode.")
    if st.button("Start over"):
        for k in ("thread_id", "pending", "result", "error"):
            ss[k] = None
        st.rerun()

graph, store = get_graph(mock)

# st.iframe replaces the deprecated st.components.v1.html (older Streamlit versions fall back to it)
if hasattr(st, "iframe"):
    st.iframe(HERO, height=300)
else:
    import streamlit.components.v1 as components
    components.html(HERO, height=300)
st.markdown('<div class="hint">On a phone, open the menu at the top left for settings and mock mode.</div>', unsafe_allow_html=True)


def advance(out: dict):
    """Record where the graph stopped: at a pause (interrupt) or at the end."""
    ss.pending = out["__interrupt__"][0].value if out.get("__interrupt__") else None
    ss.result = None if ss.pending else out
    if not ss.pending:
        save_store(store, get_settings().memory_path)


def invoke(payload):
    cfg = {"configurable": {"thread_id": ss.thread_id}}
    try:
        with st.spinner("Agent is working: planning, fetching postings, analysing…"):
            advance(graph.invoke(payload, cfg))
        ss.error = None
    except Exception as e:  # never show a stack trace to the user
        ss.error = f"{type(e).__name__}: {e}"
    st.rerun()


st.markdown('<div class="sec">Hiring request</div>', unsafe_allow_html=True)
with st.form("request"):
    c1, c2 = st.columns(2)
    role = c1.text_input("Role", placeholder="Data Analyst")
    location = c2.text_input("Location", placeholder="Bangalore")
    c3, c4, c5 = st.columns(3)
    seniority = c3.text_input("Seniority (optional)")
    work_mode = c4.selectbox("Work mode (optional)", ["", "remote", "onsite", "hybrid"])
    currency = c5.text_input("Currency (optional)", placeholder="INR (3-letter code)")
    go = st.form_submit_button("Run agent", type="primary", disabled=ss.pending is not None, use_container_width=True)
if go:
    ss.thread_id, ss.result, ss.pending = str(uuid.uuid4()), None, None
    if not mock:
        with st.spinner("Checking your API keys..."):
            problems = preflight()
        if problems:
            ss.error = "Cannot run with real data yet:\n\n- " + "\n- ".join(problems)
            st.rerun()
    invoke({"request": {"role": role, "location": location, "seniority": seniority or None,
                        "work_mode": work_mode or None, "currency": currency or None},
            "user_id": user_id, "approve_plan": approve})

if ss.error:
    st.error(ss.error)
    st.stop()

if not ss.pending and not ss.result:
    st.markdown('<div class="sec">How it works</div>' + steps_html(), unsafe_allow_html=True)

# ------------------------------------------------------------------ pause #1: clarifying questions
if ss.pending and ss.pending["type"] == "clarify":
    st.info("The agent paused: your request is ambiguous. Please answer so it can continue.")
    with st.form("clarify"):
        answers = [st.text_input(q, key=f"q{ss.pending['round']}_{i}") for i, q in enumerate(ss.pending["questions"])]
        if st.form_submit_button("Continue", type="primary", use_container_width=True):
            invoke(Command(resume=answers))

# ------------------------------------------------------------------ pause #2: approve the plan
if ss.pending and ss.pending["type"] == "approve_plan":
    plan = ss.pending["plan"]
    st.info("The agent drafted a search plan. Approve it, or edit it before it fetches anything.")
    with st.form("plan"):
        titles = st.text_input("Job title variants (comma separated)", value=", ".join(plan["title_variants"]))
        c1, c2, c3 = st.columns(3)
        loc = c1.text_input("Location", value=plan["location"])
        days = c2.number_input("Max posting age (days)", 1, 120, plan["max_days_old"])
        target = c3.number_input("Target postings", 10, 500, plan["target_postings"])
        st.caption(f"Country code: {plan['country']}")
        if st.form_submit_button("Approve and fetch", type="primary", use_container_width=True):
            edits = {"title_variants": titles, "location": loc, "max_days_old": int(days),
                     "target_postings": int(target)}
            invoke(Command(resume={"edits": edits}))

# ------------------------------------------------------------------ result
if ss.result:
    res = ss.result
    if res.get("status") == "needs_input":
        st.warning(res["brief_markdown"])
    else:
        b = res["brief"]
        st.markdown(brief_html(b), unsafe_allow_html=True)
        d1, d2 = st.columns(2)
        d1.download_button("Download brief.json", json.dumps(b, indent=2), "brief.json", "application/json",
                           use_container_width=True)
        d2.download_button("Download brief.md", res["brief_markdown"], "brief.md", "text/markdown",
                           use_container_width=True)
        with st.expander("Agent log (searches, retries, plan history)"):
            st.code("\n".join(res.get("fetch_log", [])) or "(none)")
            st.json(res.get("plan_history", []))

