"""E1 baseline: retrieve top-k -> generate answer with evidence. No grader, rewrite or verification."""
import re
import sys
import time

from src import llm
from src.retrieval.store import retrieve

PROMPT_VERSION = "answer_v1"
TOP_K = 5

SYSTEM = """You answer cybersecurity questions using ONLY the provided MITRE ATT&CK records.
Rules:
- Use only facts stated in the records. Do not use outside knowledge.
- Cite every factual statement with the record's ATT&CK ID in square brackets, e.g. [T1566.001].
- Only cite IDs that appear in the records. Never invent IDs, URLs or quotations.
- If the records do not contain enough information, say: "The available ATT&CK records do not contain enough information to answer this."
- Be concise."""


def format_context(docs: list[dict]) -> str:
    return "\n\n".join(
        f"[{d['metadata']['attack_id']}] {d['metadata']['name']} ({d['metadata']['object_type']})\n{d['text']}"
        for d in docs
    )


def build_sources(answer: str, docs: list[dict]) -> list[dict]:
    """Only IDs the answer cites AND that were really retrieved (blocks invented citations)."""
    by_id = {d["metadata"]["attack_id"]: d for d in docs}
    cited = dict.fromkeys(re.findall(r"\[(T\d{4}(?:\.\d{3})?|M\d{4}|TA\d{4})\]", answer))
    return [{"doc_id": by_id[i]["doc_id"], "attack_id": i, "source_url": by_id[i]["metadata"]["source_url"]}
            for i in cited if i in by_id]


def run_traditional_rag(question: str, top_k: int = TOP_K) -> dict:
    t0 = time.time()
    docs = retrieve(question, top_k)
    answer = llm.call_llm(SYSTEM, f"Records:\n{format_context(docs)}\n\nQuestion: {question}").strip()
    return {
        "question": question,
        "answer": answer,
        "sources": build_sources(answer, docs),
        "retrieved": [{"attack_id": d["metadata"]["attack_id"], "name": d["metadata"]["name"],
                       "score": d["score"], "source_url": d["metadata"]["source_url"],
                       "excerpt": d["text"][:300]} for d in docs],
        "retrieval_status": "not_checked",
        "rewrite_used": False,
        "verification": None,
        "system": "traditional_rag",
        "prompt_version": PROMPT_VERSION,
        "latency_s": round(time.time() - t0, 2),
    }


if __name__ == "__main__":
    import json
    q = " ".join(sys.argv[1:]) or "How do attackers use spearphishing attachments?"
    print(json.dumps(run_traditional_rag(q), indent=2, ensure_ascii=False))
