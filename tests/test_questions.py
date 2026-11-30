"""Validates the evaluation set against the processed ATT&CK records (no LLM needed)."""
import json
from collections import Counter
from pathlib import Path

Q = [json.loads(l) for l in Path("data/evaluation/questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
R = {json.loads(l)["attack_id"]: json.loads(l) for l in Path("data/processed/records.jsonl").read_text(encoding="utf-8").splitlines()}


def test_size_and_mix_match_blueprint():
    assert len(Q) == 40 and len({q["id"] for q in Q}) == 40
    assert Counter(q["category"] for q in Q) == {"direct": 12, "multi": 10, "ambiguous": 6, "unanswerable": 6, "premise": 6}


def test_fields_and_ids_exist():
    for q in Q:
        assert q["question"] and q["expected_answer"] and q["expected_behavior"] in ("answer", "abstain", "challenge_premise")
        assert all(i in R for i in q["relevant_ids"]), q["id"]
    assert all(q["relevant_ids"] == [] for q in Q if q["category"] == "unanswerable")


def test_shared_mitigation_answers_are_true():
    rel = lambda i: set(R[i]["related_ids"])
    assert rel("T1566.001") & rel("T1566.002") >= {"M1017", "M1018", "M1021", "M1047", "M1054"}
    assert rel("T1110") & rel("T1078") >= {"M1018", "M1027", "M1032", "M1036"}
    assert rel("T1486") & rel("T1490") == {"M1053"}
    assert rel("T1189") & rel("T1566") == {"M1017", "M1021"}
