r"""E2 agentic RAG as a bounded LangGraph workflow.

  retrieve -> grade --relevant--> generate -> extract_claims -> verify --all supported--> respond
                 |                                                  \--else, 1st time--> correct -> extract_claims ...
                 \--insufficient, 1st time--> rewrite -> retrieve          \--else--> abstain
                 \--insufficient, after the one rewrite--> abstain

Hard limits live in the state (rewrite_count, correction_count) so the graph cannot loop forever.
Nodes are plain functions state -> partial state update, so they can be unit-tested without LangGraph.
"""
import time
from functools import lru_cache
from typing import Any, TypedDict

from pydantic import BaseModel

from src import llm
from src.agent.prompts import ABSTAIN_MSG, GRADE_SYSTEM, PROMPT_VERSION, REWRITE_SYSTEM
from src.rag.traditional import SYSTEM as ANSWER_SYSTEM, TOP_K, build_sources, format_context
from src.retrieval.store import retrieve
from src.verification.verify import (correct_answer, extract_claims, is_abstention, summarize,
                                     verify_claims)

MAX_REWRITES = 1
MAX_CORRECTIONS = 1


class GradeOut(BaseModel):
    relevant: bool
    reason: str = ""


class State(TypedDict, total=False):
    question: str            # original question, never overwritten
    top_k: int
    query: str               # query currently used for search
    rewritten_query: str     # kept separately from the original
    docs: list
    grade: dict
    rewrite_count: int
    correction_count: int
    answer: str
    claims: list
    verdicts: list
    status: str              # passed | corrected | abstained | unverified
    retrieval_status: str    # relevant | insufficient
    events: list


def _ids(docs):
    return [d["metadata"]["attack_id"] for d in docs]


def _log(s: State, msg: str) -> list:
    return s.get("events", []) + [msg]


# ----------------------------------------------------------------------------- nodes
def n_retrieve(s: State) -> dict:
    docs = retrieve(s["query"], s["top_k"])
    return {"docs": docs, "events": _log(s, f"retrieve {s['query']!r} -> {_ids(docs)}")}


def n_grade(s: State) -> dict:
    user = f"QUESTION: {s['question']}\n\nRETRIEVED RECORDS:\n{format_context(s['docs'])}"
    g = llm.call_json(GRADE_SYSTEM, user, GradeOut, GradeOut(relevant=False, reason="grader_error: invalid model output"))
    return {"grade": g.model_dump(),
            "retrieval_status": "relevant" if g.relevant else "insufficient",
            "events": _log(s, f"grade relevant={g.relevant}: {g.reason}")}


def n_rewrite(s: State) -> dict:
    top = "; ".join(f"{d['metadata']['attack_id']} {d['metadata']['name']}" for d in s["docs"])
    user = (f"Original question: {s['question']}\nPrevious search query: {s['query']}\n"
            f"The previous search returned (judged insufficient): {top}")
    raw = llm.call_llm(REWRITE_SYSTEM, user).strip()
    new = (raw.splitlines()[0].strip().strip('"\'') if raw else "")[:300] or s["question"]
    return {"query": new, "rewritten_query": new, "rewrite_count": s.get("rewrite_count", 0) + 1,
            "events": _log(s, f"rewrite -> {new!r}")}


def n_generate(s: State) -> dict:
    answer = llm.call_llm(ANSWER_SYSTEM, f"Records:\n{format_context(s['docs'])}\n\nQuestion: {s['question']}").strip()
    return {"answer": answer, "events": _log(s, "generate draft answer")}


def n_extract(s: State) -> dict:
    claims = extract_claims(s["answer"])
    return {"claims": claims, "verdicts": [],       # clear stale verdicts from a previous round
            "events": _log(s, f"extract {len(claims)} claims")}


def n_verify(s: State) -> dict:
    verdicts = verify_claims(s["claims"], s["docs"])
    return {"verdicts": verdicts, "events": _log(s, f"verify {summarize(verdicts)}")}


def n_correct(s: State) -> dict:
    new = correct_answer(s["question"], s["answer"], s["verdicts"], s["docs"])
    return {"answer": new or ABSTAIN_MSG, "correction_count": s.get("correction_count", 0) + 1,
            "events": _log(s, "correct answer once, then re-verify")}


def n_respond(s: State) -> dict:
    if is_abstention(s["answer"]):
        status = "abstained"
    elif not s.get("claims"):
        status = "unverified"           # no claims could be extracted -> nothing was checked; say so
    elif s.get("correction_count", 0) > 0:
        status = "corrected"
    else:
        status = "passed"
    return {"status": status, "events": _log(s, f"respond status={status}")}


def n_abstain(s: State) -> dict:
    return {"answer": ABSTAIN_MSG, "status": "abstained", "events": _log(s, "abstain: evidence insufficient")}


# ----------------------------------------------------------------------------- routing
def route_after_grade(s: State) -> str:
    if s["grade"]["relevant"]:
        return "generate"
    return "rewrite" if s.get("rewrite_count", 0) < MAX_REWRITES else "abstain"


def route_after_extract(s: State) -> str:
    if not s["answer"].strip():
        return "abstain"
    if is_abstention(s["answer"]) or not s["claims"]:
        return "respond"
    return "verify"


def route_after_verify(s: State) -> str:
    if all(v["label"] == "supported" for v in s["verdicts"]):
        return "respond"
    return "correct" if s.get("correction_count", 0) < MAX_CORRECTIONS else "abstain"


# ----------------------------------------------------------------------------- graph
def build_graph():
    from langgraph.graph import END, StateGraph       # imported lazily so unit tests need no LangGraph
    g = StateGraph(State)
    for name, fn in [("retrieve", n_retrieve), ("grade", n_grade), ("rewrite", n_rewrite), ("generate", n_generate),
                     ("extract", n_extract), ("verify", n_verify), ("correct", n_correct),
                     ("respond", n_respond), ("abstain", n_abstain)]:
        g.add_node(name, fn)
    g.set_entry_point("retrieve")
    g.add_edge("retrieve", "grade")
    g.add_conditional_edges("grade", route_after_grade, {"generate": "generate", "rewrite": "rewrite", "abstain": "abstain"})
    g.add_edge("rewrite", "retrieve")
    g.add_edge("generate", "extract")
    g.add_conditional_edges("extract", route_after_extract, {"verify": "verify", "respond": "respond", "abstain": "abstain"})
    g.add_conditional_edges("verify", route_after_verify, {"respond": "respond", "correct": "correct", "abstain": "abstain"})
    g.add_edge("correct", "extract")
    g.add_edge("respond", END)
    g.add_edge("abstain", END)
    return g.compile()


@lru_cache(maxsize=1)
def _graph():
    return build_graph()


def run_agentic_rag(question: str, top_k: int = TOP_K) -> dict:
    """Same output contract as run_traditional_rag (+ verification / workflow fields)."""
    t0, calls0 = time.time(), llm.STATS["calls"] + llm.STATS["cache_hits"]
    init: State = {"question": question, "top_k": top_k, "query": question, "rewrite_count": 0,
                   "correction_count": 0, "events": []}
    s: dict[str, Any] = _graph().invoke(init, {"recursion_limit": 40})
    docs, answer = s.get("docs", []), s.get("answer", ABSTAIN_MSG)
    return {
        "question": question,
        "answer": answer,
        "sources": build_sources(answer, docs) if s["status"] != "abstained" else [],
        "retrieved": [{"attack_id": d["metadata"]["attack_id"], "name": d["metadata"]["name"], "score": d["score"],
                       "source_url": d["metadata"]["source_url"], "excerpt": d["text"][:300]} for d in docs],
        "retrieval_status": s.get("retrieval_status", "insufficient"),
        "rewrite_used": s.get("rewrite_count", 0) > 0,
        "rewritten_query": s.get("rewritten_query"),
        "correction_used": s.get("correction_count", 0) > 0,
        "verification": {**summarize(s.get("verdicts", [])), "status": s["status"]},
        "claims": s.get("verdicts", []),
        "grade": s.get("grade"),
        "events": s.get("events", []),
        "system": "agentic_rag",
        "prompt_version": PROMPT_VERSION,
        "llm_calls": llm.STATS["calls"] + llm.STATS["cache_hits"] - calls0,
        "latency_s": round(time.time() - t0, 2),
    }


if __name__ == "__main__":
    import json
    import sys
    q = " ".join(sys.argv[1:]) or "How do attackers use spearphishing attachments?"
    print(json.dumps(run_agentic_rag(q), indent=2, ensure_ascii=False))
