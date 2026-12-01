"""Claim-level verification: extract claims -> verify each against retrieved evidence -> (optionally) correct.

Labels (agreed in the blueprint): supported | contradicted | not_supported ("not supported by available evidence",
which is NOT the same as false).
"""
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from src import llm
from src.agent.prompts import ABSTAIN_MSG, CLAIMS_SYSTEM, CORRECT_SYSTEM, VERIFY_SYSTEM
from src.rag.traditional import format_context

Label = Literal["supported", "contradicted", "not_supported"]
MAX_CLAIMS = 12
EXCERPT_MIN_OVERLAP = 0.8      # share of excerpt words that must occur in the cited record


class ClaimList(BaseModel):
    claims: list[str] = Field(default_factory=list)


class Verdict(BaseModel):
    claim: str
    label: Label
    evidence_id: Optional[str] = None
    excerpt: Optional[str] = None


class VerdictList(BaseModel):
    verdicts: list[Verdict] = Field(default_factory=list)


def is_abstention(answer: str) -> bool:
    a = (answer or "").lower()
    return "do not contain enough information" in a or "does not contain enough information" in a


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", (text or "").lower())


def _excerpt_ok(excerpt: str, record_text: str) -> bool:
    ex = _words(excerpt)
    if not ex:
        return False
    pool = set(_words(record_text))
    return sum(w in pool for w in ex) / len(ex) >= EXCERPT_MIN_OVERLAP


def _fallback_claims(answer: str) -> list[str]:
    """If the model returns no claims (or invalid JSON) for a real answer, check its sentences/bullets instead of
    leaving it unverified. Cruder than LLM extraction, but never skips verification."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", answer)
    parts = [re.sub(r"^[\s*\-\u2022\d.)]+", "", p).strip() for p in parts]
    return [p for p in parts if len(p) >= 15][:MAX_CLAIMS]


def extract_claims(answer: str) -> list[str]:
    if not answer.strip() or is_abstention(answer):
        return []
    out = llm.call_json(CLAIMS_SYSTEM, f"Answer:\n{answer}", ClaimList, ClaimList())
    claims = [c.strip() for c in out.claims if c and c.strip()]
    return (claims or _fallback_claims(answer))[:MAX_CLAIMS]


def verify_claims(claims: list[str], docs: list[dict]) -> list[dict]:
    """One batched LLM call. Verdicts the evidence cannot back up are downgraded to not_supported:
    a 'supported' verdict needs an evidence_id that was really retrieved AND an excerpt that really occurs in it."""
    if not claims:
        return []
    by_id = {d["metadata"]["attack_id"]: d for d in docs}
    numbered = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(claims))
    user = f"EVIDENCE:\n{format_context(docs)}\n\nCLAIMS:\n{numbered}"
    fallback = VerdictList(verdicts=[Verdict(claim=c, label="not_supported") for c in claims])
    got = llm.call_json(VERIFY_SYSTEM, user, VerdictList, fallback).verdicts

    result = []
    for i, claim in enumerate(claims):
        v = got[i] if i < len(got) else Verdict(claim=claim, label="not_supported")
        ev = (v.evidence_id or "").strip("[] ")
        label, note = v.label, ""
        if label in ("supported", "contradicted"):
            if ev not in by_id:
                label, note = "not_supported", "evidence_id was not among the retrieved records"
            elif not _excerpt_ok(v.excerpt or "", by_id[ev]["text"]):
                label, note = "not_supported", "excerpt not found in the cited record"
        result.append({"claim": claim, "label": label, "evidence_id": ev or None,
                       "excerpt": v.excerpt, "note": note})
    return result


def summarize(verdicts: list[dict]) -> dict:
    return {
        "supported": sum(v["label"] == "supported" for v in verdicts),
        "unsupported": sum(v["label"] == "not_supported" for v in verdicts),
        "contradicted": sum(v["label"] == "contradicted" for v in verdicts),
    }


def correct_answer(question: str, answer: str, verdicts: list[dict], docs: list[dict]) -> str:
    bad = "\n".join(f"- [{v['label']}] {v['claim']}" for v in verdicts if v["label"] != "supported")
    user = (f"Records:\n{format_context(docs)}\n\nQuestion: {question}\n\nPrevious answer:\n{answer}\n\n"
            f"Claims that could not be verified:\n{bad}")
    return llm.call_llm(CORRECT_SYSTEM, user).strip()


def audit_answer(answer: str, docs: list[dict]) -> dict:
    """Independent audit used by the evaluator (same function for baseline and agentic answers)."""
    claims = extract_claims(answer)
    verdicts = verify_claims(claims, docs)
    return {"claims": claims, "verdicts": verdicts, "summary": summarize(verdicts)}
