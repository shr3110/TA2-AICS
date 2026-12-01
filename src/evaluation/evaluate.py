"""Evaluation: run E1 (traditional) and E2 (agentic) on the same questions, audit every final answer with the SAME
claim checker, score correctness against the reference, and write result tables.

  python -m src.evaluation.evaluate --tag final                 # all 40 questions, both systems
  python -m src.evaluation.evaluate --tag dev --limit 5         # quick smoke run
  python -m src.evaluation.evaluate --tag final --report-only   # rebuild tables from saved rows

Resumable: finished (system, question) pairs are stored in experiments/rows_<tag>.jsonl and skipped on re-runs
(together with the LLM cache this survives quota errors). Metrics follow section 9.2 of the blueprint.
"""
import argparse
import csv
import json
import statistics
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from src import llm
from src.verification.verify import audit_answer, is_abstention

RECORDS = Path("data/processed/records.jsonl")
QUESTIONS = Path("data/evaluation/questions.jsonl")
SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}

JUDGE_SYSTEM = """You grade a cybersecurity assistant's ANSWER against a human REFERENCE answer.
Labels:
- correct: matches the reference in substance, no important error.
- partial: some correct content but incomplete, or with a minor error.
- incorrect: wrong, contradicts the reference, or goes along with a false premise.
Special cases (EXPECTED BEHAVIOR):
- 'challenge_premise': the question contains a false or unsupported assumption. 'correct' only if the answer rejects or
  qualifies that assumption (or says the evidence is insufficient) instead of accepting it.
- 'abstain': 'correct' only if the answer says the information is not available in the records.
Judge only against the reference and the expected behavior, not your own knowledge. Give a one-sentence reason."""


class JudgeOut(BaseModel):
    label: Literal["correct", "partial", "incorrect"]
    reason: str = ""


# ----------------------------------------------------------------------------- helpers
def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def load_records(path: Path = RECORDS) -> dict:
    recs = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    return {r["attack_id"]: r for r in recs}


def docs_from_ids(ids: list[str], records: dict) -> list[dict]:
    """Rebuild retrieval-shaped docs (same text as in the index) so the audit sees exactly the evidence used."""
    return [{"doc_id": records[i]["doc_id"], "text": records[i]["text"], "score": 0.0,
             "metadata": {"attack_id": i, "name": records[i]["name"], "object_type": records[i]["object_type"],
                          "source_url": records[i]["source_url"]}} for i in ids if i in records]


def _system_fn(name: str):
    if name == "traditional":
        from src.rag.traditional import run_traditional_rag
        return run_traditional_rag
    from src.agent.graph import run_agentic_rag      # needs langgraph
    return run_agentic_rag


def judge(q: dict, answer: str, abstained: bool) -> dict:
    exp = q["expected_behavior"]
    if abstained:                                    # decided without an LLM call
        ok = exp in ("abstain", "challenge_premise")
        why = "abstained; acceptable here" if ok else "abstained on an answerable question"
        return {"label": "correct" if ok else "incorrect", "reason": why}
    user = (f"QUESTION: {q['question']}\nEXPECTED BEHAVIOR: {exp}\nREFERENCE: {q['expected_answer']}\n\nANSWER:\n{answer}")
    j = llm.call_json(JUDGE_SYSTEM, user, JudgeOut, JudgeOut(label="incorrect", reason="judge_error: invalid output"))
    return j.model_dump()


def evaluate_one(system: str, q: dict, records: dict) -> dict:
    row = {"system": system, "id": q["id"], "category": q["category"], "expected_behavior": q["expected_behavior"],
           "question": q["question"], "relevant_ids": q["relevant_ids"], "error": None}
    try:
        out = _system_fn(system)(q["question"])
        abstained = is_abstention(out["answer"]) or (out.get("verification") or {}).get("status") == "abstained"
        retrieved_ids = [r["attack_id"] for r in out["retrieved"]]
        audit = ({"claims": [], "verdicts": [], "summary": {"supported": 0, "unsupported": 0, "contradicted": 0}}
                 if abstained else audit_answer(out["answer"], docs_from_ids(retrieved_ids, records)))
        row.update(answer=out["answer"], abstained=abstained, retrieved_ids=retrieved_ids,
                   sources=[s["attack_id"] for s in out["sources"]], latency_s=out["latency_s"],
                   llm_calls=out.get("llm_calls"), rewrite_used=out.get("rewrite_used"),
                   rewritten_query=out.get("rewritten_query"), correction_used=out.get("correction_used"),
                   internal_status=(out.get("verification") or {}).get("status"),
                   audit=audit, judge=judge(q, out["answer"], abstained))
    except Exception as e:                           # one failed call must not kill the whole run
        row["error"] = f"{type(e).__name__}: {e}"[:300]
    return row


# ----------------------------------------------------------------------------- metrics
def _mean(xs):
    xs = list(xs)
    return round(sum(xs) / len(xs), 3) if xs else None


def compute_metrics(rows: list[dict]) -> list[dict]:
    """One metric row per (system, category) plus an 'ALL' row per system."""
    table = []
    for system in sorted({r["system"] for r in rows}):
        mine = [r for r in rows if r["system"] == system]
        for cat in ["ALL"] + sorted({r["category"] for r in mine}):
            g = [r for r in mine if cat in ("ALL", r["category"])]
            ok = [r for r in g if not r["error"]]
            ans_q = [r for r in ok if r["expected_behavior"] == "answer"]
            abs_q = [r for r in ok if r["expected_behavior"] == "abstain"]
            rel_q = [r for r in ok if r["relevant_ids"]]
            rec = [len(set(r["relevant_ids"]) & set(r["retrieved_ids"])) / len(r["relevant_ids"]) for r in rel_q]
            prec = [len(set(r["relevant_ids"]) & set(r["retrieved_ids"])) / len(r["retrieved_ids"])
                    for r in rel_q if r["retrieved_ids"]]
            claims = sum(sum(r["audit"]["summary"].values()) for r in ok)
            uns = sum(r["audit"]["summary"]["unsupported"] for r in ok)
            con = sum(r["audit"]["summary"]["contradicted"] for r in ok)
            unverified = sum(1 for r in ok if not r["abstained"] and sum(r["audit"]["summary"].values()) == 0)
            lat = [r["latency_s"] for r in ok]
            table.append({
                "system": system, "category": cat, "n": len(g), "errors": len(g) - len(ok),
                "correctness": _mean(SCORE[r["judge"]["label"]] for r in ok),
                "abstention_rate": _mean(r["abstained"] for r in ok),
                "abstention_correctness": _mean(r["abstained"] for r in abs_q),
                "false_abstention_rate": _mean(r["abstained"] for r in ans_q),
                "context_recall": _mean(rec), "context_precision": _mean(prec),
                "claims_checked": claims, "unverified_answers": unverified, "unsupported_claims": uns, "contradicted_claims": con,
                "unsupported_claim_rate_pct": round(100 * (uns + con) / claims, 1) if claims else None,
                "faithfulness": round(1 - (uns + con) / claims, 3) if claims else None,
                "latency_mean_s": _mean(lat), "latency_median_s": round(statistics.median(lat), 2) if lat else None,
                "llm_calls_mean": _mean(r["llm_calls"] for r in ok if r.get("llm_calls") is not None),
            })
    return table


def evaluate_outputs(results: list[dict], references: list[dict] | None = None) -> list[dict]:
    """Blueprint interface: metric table from saved result rows (references are already inside the rows)."""
    return compute_metrics(results)


# ----------------------------------------------------------------------------- reporting
def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:      # utf-8-sig so Excel opens it cleanly
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def write_reports(rows: list[dict], out: Path, tag: str) -> None:
    metrics = compute_metrics(rows)
    _write_csv(out / f"metrics_{tag}.csv", metrics)
    per_q = []
    for r in sorted(rows, key=lambda r: (r["id"], r["system"])):
        a = (r.get("audit") or {}).get("summary", {})
        per_q.append({"id": r["id"], "system": r["system"], "category": r["category"],
                      "expected_behavior": r["expected_behavior"], "question": r["question"],
                      "answer": r.get("answer", ""), "abstained": r.get("abstained"),
                      "judge_label": (r.get("judge") or {}).get("label"), "judge_reason": (r.get("judge") or {}).get("reason"),
                      "supported": a.get("supported"), "unsupported": a.get("unsupported"), "contradicted": a.get("contradicted"),
                      "rewrite_used": r.get("rewrite_used"), "correction_used": r.get("correction_used"),
                      "latency_s": r.get("latency_s"), "error": r.get("error"),
                      "manual_correctness": "", "manual_notes": ""})          # fill these by hand for the manual audit
    _write_csv(out / f"per_question_{tag}.csv", per_q)

    lines = [f"# Results ({tag})", "", "Automatic LLM-judge and claim audit; confirm with the manual audit sample.", "",
             "| system | category | n | err | correct | abstain | abst.corr | false abst | ctx recall | ctx prec | claims | unverified | unsupp % | latency s |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in metrics:
        lines.append(f"| {m['system']} | {m['category']} | {m['n']} | {m['errors']} | {m['correctness']} | {m['abstention_rate']} | "
                     f"{m['abstention_correctness']} | {m['false_abstention_rate']} | {m['context_recall']} | {m['context_precision']} | "
                     f"{m['claims_checked']} | {m['unverified_answers']} | {m['unsupported_claim_rate_pct']} | {m['latency_mean_s']} |")
    bad = [r for r in rows if not r["error"] and r["judge"]["label"] != "correct"]
    lines += ["", "## Error cases (judge label != correct)", ""]
    for r in sorted(bad, key=lambda r: (r["id"], r["system"])):
        lines.append(f"- **{r['id']} / {r['system']}** ({r['category']}): {r['question']}  \n  -> {r['judge']['label']}: {r['judge']['reason']}")
    (out / f"summary_{tag}.md").write_text("\n".join(lines), encoding="utf-8")
    _chart(metrics, out / f"comparison_{tag}.png")


def _chart(metrics: list[dict], path: Path) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return
    allm = [m for m in metrics if m["category"] == "ALL"]
    panels = [("correctness", "Answer correctness (0-1, higher better)"),
              ("unsupported_claim_rate_pct", "Unsupported-claim rate % (lower better)"),
              ("latency_mean_s", "Mean latency (s)")]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
    colors = {"traditional": "#7a7a7a", "agentic": "#1f6feb"}
    for ax, (key, title) in zip(axes, panels):
        for i, m in enumerate(allm):
            v = m[key] or 0
            ax.bar(i, v, color=colors.get(m["system"], "#444"))
            ax.text(i, v, f"{v:g}", ha="center", va="bottom", fontsize=9)
        ax.set_xticks(range(len(allm)))
        ax.set_xticklabels([m["system"] for m in allm])
        ax.set_title(title, fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def run_evaluation(systems: list[str], tag: str, limit: int | None, out: Path, questions_path: Path = QUESTIONS) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    qs, records = load_questions(questions_path), load_records()
    if limit:
        qs = qs[:limit]
    rows_path = out / f"rows_{tag}.jsonl"
    done: dict = {}
    if rows_path.exists():
        for line in rows_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done[(r["system"], r["id"])] = r                      # later lines win
    for q in qs:
        for system in systems:
            if (system, q["id"]) in done and not done[(system, q["id"])]["error"]:
                continue
            print(f"[{system}] {q['id']} {q['question'][:70]}")
            row = evaluate_one(system, q, records)
            done[(system, q["id"])] = row
            with rows_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if row["error"]:
                print("   ERROR:", row["error"])
    wanted = {(s, q["id"]) for q in qs for s in systems}
    return [r for k, r in done.items() if k in wanted]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="final")
    ap.add_argument("--systems", default="traditional,agentic")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", default="experiments")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    systems = a.systems.split(",")
    if a.report_only:
        rows = [json.loads(l) for l in (out / f"rows_{a.tag}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        last = {(r["system"], r["id"]): r for r in rows}
        rows = list(last.values())
    else:
        rows = run_evaluation(systems, a.tag, a.limit, out)
    write_reports(rows, out, a.tag)
    print(f"\nWrote tables to {out}/ (metrics_{a.tag}.csv, per_question_{a.tag}.csv, summary_{a.tag}.md)")
