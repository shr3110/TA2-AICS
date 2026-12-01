import json
rows = [json.loads(l) for l in open("experiments/rows_final.jsonl", encoding="utf-8")]
for r in rows:
    if r["system"] == "agentic" and ((r["abstained"] and r["expected_behavior"] == "answer") or r["id"] in ("Q08", "Q11")):
        print(r["id"], r["internal_status"], "| rewritten:", r["rewritten_query"])
        print("   relevant: ", r["relevant_ids"])
        print("   retrieved:", r["retrieved_ids"])