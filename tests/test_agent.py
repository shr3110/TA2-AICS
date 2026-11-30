"""Offline tests for the agentic workflow: retrieval and the LLM are mocked (no key, no model download).
Routing/limit behaviour is tested through the real LangGraph graph (skipped if langgraph is not installed)."""
import json

import pytest

from src import llm
from src.agent import graph as g
from src.agent.prompts import ABSTAIN_MSG, CLAIMS_SYSTEM, CORRECT_SYSTEM, GRADE_SYSTEM, REWRITE_SYSTEM, VERIFY_SYSTEM
from src.rag.traditional import SYSTEM as ANSWER_SYSTEM

TEXT = "Technique T1566.001: Spearphishing Attachment. Adversaries send emails with malicious attachments to gain access."
DOC = {"doc_id": "d1", "text": TEXT, "score": 0.8,
       "metadata": {"attack_id": "T1566.001", "name": "Spearphishing Attachment", "object_type": "attack-pattern",
                    "source_url": "https://attack.mitre.org/techniques/T1566/001"}}
GOOD = {"claim": "Adversaries send emails with malicious attachments [T1566.001]", "label": "supported",
        "evidence_id": "T1566.001", "excerpt": "send emails with malicious attachments"}
BAD = {"claim": "It is a persistence technique", "label": "not_supported", "evidence_id": None, "excerpt": None}


class FakeLLM:
    """Scripted replies per prompt. grades/verifies/answers are consumed in order."""
    def __init__(self, grades, answers, verifies, rewrite="spearphishing attachment email", corrected=None):
        self.grades, self.answers, self.verifies = list(grades), list(answers), list(verifies)
        self.rewrite, self.corrected, self.calls = rewrite, corrected, []

    def __call__(self, system, user, max_tokens=1024):
        self.calls.append(system)
        if system is GRADE_SYSTEM:
            return json.dumps({"relevant": self.grades.pop(0), "reason": "r"})
        if system is REWRITE_SYSTEM:
            return self.rewrite
        if system is ANSWER_SYSTEM:
            return self.answers.pop(0)
        if system is CORRECT_SYSTEM:
            return self.corrected
        if system is CLAIMS_SYSTEM:
            return json.dumps({"claims": ["c1"]})
        if system is VERIFY_SYSTEM:
            v = self.verifies.pop(0)
            return json.dumps({"verdicts": [{**v, "claim": "c1"}]})
        raise AssertionError("unexpected prompt")


@pytest.fixture
def run(monkeypatch):
    pytest.importorskip("langgraph")
    retrievals = []
    monkeypatch.setattr(g, "retrieve", lambda q, k: retrievals.append(q) or [DOC])
    g._graph.cache_clear()

    def _run(fake):
        monkeypatch.setattr(llm, "call_llm", fake)
        return g.run_agentic_rag("q"), retrievals
    return _run


def test_relevant_and_supported_passes(run):
    res, ret = run(FakeLLM([True], ["Emails carry malware [T1566.001]."], [GOOD]))
    assert res["verification"]["status"] == "passed" and not res["rewrite_used"] and len(ret) == 1
    assert [s["attack_id"] for s in res["sources"]] == ["T1566.001"]


def test_poor_retrieval_rewrites_exactly_once_then_answers(run):
    res, ret = run(FakeLLM([False, True], ["Emails carry malware [T1566.001]."], [GOOD]))
    assert res["rewrite_used"] and len(ret) == 2 and ret[1] == "spearphishing attachment email"
    assert res["verification"]["status"] == "passed"


def test_still_poor_after_rewrite_abstains_without_more_loops(run):
    fake = FakeLLM([False, False], [], [])
    res, ret = run(fake)
    assert len(ret) == 2 and fake.calls.count(REWRITE_SYSTEM) == 1          # max one rewrite, one second retrieval
    assert res["verification"]["status"] == "abstained" and res["answer"] == ABSTAIN_MSG and res["sources"] == []


def test_unsupported_claim_is_corrected_once_then_passes(run):
    res, _ = run(FakeLLM([True], ["Persistence [T1566.001]."], [BAD, GOOD], corrected="Emails carry malware [T1566.001]."))
    assert res["verification"]["status"] == "corrected" and res["correction_used"]


def test_unsupported_after_correction_abstains(run):
    fake = FakeLLM([True], ["Persistence [T1566.001]."], [BAD, BAD], corrected="Still wrong [T1566.001].")
    res, _ = run(fake)
    assert fake.calls.count(CORRECT_SYSTEM) == 1                              # never a second correction
    assert res["verification"]["status"] == "abstained" and res["answer"] == ABSTAIN_MSG


def test_grader_garbage_is_a_safe_failure_not_a_crash(run, monkeypatch):
    def garbage(system, user, max_tokens=1024):
        return "not json at all"
    res, _ = run(garbage)
    assert res["verification"]["status"] == "abstained"                       # fallback grade = insufficient -> rewrite -> abstain


def test_routes():
    assert g.route_after_grade({"grade": {"relevant": True}}) == "generate"
    assert g.route_after_grade({"grade": {"relevant": False}, "rewrite_count": 0}) == "rewrite"
    assert g.route_after_grade({"grade": {"relevant": False}, "rewrite_count": 1}) == "abstain"
    assert g.route_after_verify({"verdicts": [GOOD], "correction_count": 0}) == "respond"
    assert g.route_after_verify({"verdicts": [BAD], "correction_count": 0}) == "correct"
    assert g.route_after_verify({"verdicts": [BAD], "correction_count": 1}) == "abstain"
    assert g.route_after_extract({"answer": ABSTAIN_MSG, "claims": []}) == "respond"
    assert g.route_after_extract({"answer": "", "claims": []}) == "abstain"
