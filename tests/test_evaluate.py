from src.evaluation import evaluate as ev


def row(system, cat, beh, abst, label, sup=0, uns=0, con=0, rel=(), ret=(), err=None):
    return {"system": system, "id": "Q", "category": cat, "expected_behavior": beh, "question": "q", "relevant_ids": list(rel),
            "retrieved_ids": list(ret), "abstained": abst, "error": err, "latency_s": 2.0, "llm_calls": 3,
            "audit": {"summary": {"supported": sup, "unsupported": uns, "contradicted": con}}, "judge": {"label": label, "reason": ""}}


def test_unsupported_claim_rate_matches_blueprint_example():
    # 3 unsupported among 15 checked claims = 20 %
    m = ev.compute_metrics([row("s", "direct", "answer", False, "correct", sup=12, uns=3)])
    all_row = [x for x in m if x["category"] == "ALL"][0]
    assert all_row["unsupported_claim_rate_pct"] == 20.0 and all_row["claims_checked"] == 15


def test_abstention_and_context_metrics():
    rows = [row("s", "unanswerable", "abstain", True, "correct"),
            row("s", "unanswerable", "abstain", False, "incorrect", sup=1),
            row("s", "direct", "answer", True, "incorrect"),
            row("s", "direct", "answer", False, "correct", sup=1, rel=["T1", "T2"], ret=["T1", "T9"])]
    a = [x for x in ev.compute_metrics(rows) if x["category"] == "ALL"][0]
    assert a["abstention_correctness"] == 0.5 and a["false_abstention_rate"] == 0.5
    assert a["context_recall"] == 0.5 and a["context_precision"] == 0.5 and a["correctness"] == 0.5


def test_errors_are_counted_but_excluded():
    a = [x for x in ev.compute_metrics([row("s", "direct", "answer", False, "correct", err="boom"),
                                        row("s", "direct", "answer", False, "correct", sup=1)]) if x["category"] == "ALL"][0]
    assert a["n"] == 2 and a["errors"] == 1


def test_judge_shortcut_for_abstention_needs_no_llm():
    q = {"expected_behavior": "abstain", "question": "q", "expected_answer": "x"}
    assert ev.judge(q, "whatever", True)["label"] == "correct"
    assert ev.judge({**q, "expected_behavior": "answer"}, "x", True)["label"] == "incorrect"
