"""Offline test: mocks retrieve() and the LLM, so it needs no API key or model download."""
from src.rag import traditional as t

DOCS = [{"doc_id": "x1", "text": "Technique T1566.001 ...",
         "metadata": {"attack_id": "T1566.001", "name": "Spearphishing Attachment",
                      "object_type": "attack-pattern", "source_url": "https://attack.mitre.org/techniques/T1566/001"},
         "score": 0.7}]

def test_citations_are_validated(monkeypatch):
    monkeypatch.setattr(t, "retrieve", lambda q, k: DOCS)
    monkeypatch.setattr(t.llm, "call_llm", lambda s, u: "Emails carry malware [T1566.001]. Also [T9999].")
    out = t.run_traditional_rag("q")
    assert [s["attack_id"] for s in out["sources"]] == ["T1566.001"]   # T9999 (invented) dropped
    assert out["verification"] is None and out["rewrite_used"] is False
