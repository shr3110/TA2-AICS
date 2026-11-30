import json

from src import llm
from src.verification import verify as v

TEXT = "Technique T1566.001: Spearphishing Attachment. Adversaries send emails with malicious attachments."
DOC = {"doc_id": "d1", "text": TEXT, "score": 0.9,
       "metadata": {"attack_id": "T1566.001", "name": "Spearphishing Attachment", "object_type": "attack-pattern", "source_url": "u"}}


def fake(verdicts):
    return lambda system, user, max_tokens=1024: json.dumps({"verdicts": verdicts})


def test_supported_needs_real_id_and_real_excerpt(monkeypatch):
    monkeypatch.setattr(llm, "call_llm", fake([
        {"claim": "a", "label": "supported", "evidence_id": "T1566.001", "excerpt": "send emails with malicious attachments"},
        {"claim": "b", "label": "supported", "evidence_id": "T9999", "excerpt": "send emails"},            # id never retrieved
        {"claim": "c", "label": "supported", "evidence_id": "T1566.001", "excerpt": "totally invented quotation here"},
        {"claim": "d", "label": "contradicted", "evidence_id": "[T1566.001]", "excerpt": "Adversaries send emails"},
    ]))
    out = v.verify_claims(["a", "b", "c", "d"], [DOC])
    assert [x["label"] for x in out] == ["supported", "not_supported", "not_supported", "contradicted"]
    assert v.summarize(out) == {"supported": 1, "unsupported": 2, "contradicted": 1}


def test_missing_verdicts_default_to_not_supported(monkeypatch):
    monkeypatch.setattr(llm, "call_llm", fake([]))
    assert [x["label"] for x in v.verify_claims(["a", "b"], [DOC])] == ["not_supported", "not_supported"]


def test_invalid_json_falls_back_safely(monkeypatch):
    monkeypatch.setattr(llm, "call_llm", lambda s, u, max_tokens=1024: "oops")
    assert [x["label"] for x in v.verify_claims(["a"], [DOC])] == ["not_supported"]


def test_abstention_has_no_claims_and_is_detected():
    assert v.extract_claims("The available ATT&CK records do not contain enough information to answer this.") == []
    assert v.is_abstention("The available ATT&CK records do not contain enough information to answer this.")
