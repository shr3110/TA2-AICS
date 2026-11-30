"""Demo UI.  Run:  streamlit run app/streamlit_app.py   (from the project root, venv active)

AI-generated answers from a research prototype - verify against the linked ATT&CK pages.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so `import src...` works when launched by streamlit

import streamlit as st

st.set_page_config(page_title="Agentic RAG - MITRE ATT&CK", layout="wide")
st.title("Agentic RAG for MITRE ATT&CK")
st.caption("Academic prototype. Answers are AI-generated from ATT&CK Enterprise records only; always check the sources.")

EXAMPLES = [
    "How do attackers use spearphishing attachments?",                       # normal
    "How do bad actors make their malware come back after a reboot?",        # vague -> rewrite
    "Which mitigations apply to both Brute Force (T1110) and Valid Accounts (T1078)?",   # multi-record
    "Why is Spearphishing Attachment (T1566.001) classified under the Persistence tactic?",   # false premise
    "What is the capital of France?",                                        # out of scope
]


@st.cache_resource(show_spinner="Loading models and index...")
def _warm():
    from src.agent.graph import run_agentic_rag
    from src.rag.traditional import run_traditional_rag
    return run_traditional_rag, run_agentic_rag


def show_sources(res):
    if res["sources"]:
        st.markdown("**Sources**")
        for s in res["sources"]:
            st.markdown(f"- [{s['attack_id']}]({s['source_url']})")


def show_retrieved(res):
    with st.expander(f"Retrieved records ({len(res['retrieved'])})"):
        for r in res["retrieved"]:
            st.markdown(f"**[{r['attack_id']}]({r['source_url']})** - {r['name']} (score {r['score']})")
            if r.get("excerpt"):
                st.caption(r["excerpt"] + "...")


def render(res):
    st.subheader("Traditional RAG" if res["system"] == "traditional_rag" else "Agentic RAG")
    st.write(res["answer"])
    show_sources(res)
    if res["system"] == "agentic_rag":
        v = res["verification"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Retrieval", res["retrieval_status"])
        c2.metric("Rewrite used", "yes" if res["rewrite_used"] else "no")
        c3.metric("Verification", v["status"])
        c4.metric("Correction used", "yes" if res["correction_used"] else "no")
        st.caption(f"Claims: {v['supported']} supported, {v['unsupported']} not supported, {v['contradicted']} contradicted"
                   + (f" | rewritten query: {res['rewritten_query']}" if res.get("rewritten_query") else ""))
        with st.expander("Workflow events"):
            for e in res["events"]:
                st.text(e)
        if res["claims"]:
            with st.expander("Claim check details"):
                st.dataframe(res["claims"], use_container_width=True)
    show_retrieved(res)
    st.caption(f"Latency {res['latency_s']} s")


with st.sidebar:
    mode = st.radio("Mode", ["Agentic RAG", "Traditional RAG", "Compare both"])
    st.markdown("**Example questions**")
    for ex in EXAMPLES:
        if st.button(ex, use_container_width=True):
            st.session_state["q"] = ex

question = st.text_input("Ask a cybersecurity question", key="q")
if st.button("Run", type="primary") and question.strip():
    try:
        run_trad, run_agent = _warm()
        with st.spinner("Working..."):
            if mode == "Compare both":
                left, right = st.columns(2)
                with left:
                    render(run_trad(question))
                with right:
                    render(run_agent(question))
            else:
                render(run_agent(question) if mode == "Agentic RAG" else run_trad(question))
    except Exception as e:                        # keep the demo alive on API/network problems
        st.error(f"Could not run the pipeline: {e}")
        st.info("Check .env (LLM_API_KEY), your internet connection and that the index was built "
                "(python -m src.retrieval.store). Questions you ran before are served from .llm_cache/.")
