import json, collections
rows = [json.loads(l) for l in open("experiments/rows_v2.jsonl", encoding="utf-8")]
last = {(r["system"], r["id"]): r for r in rows}
ag = [r for (s, _), r in last.items() if s == "agentic"]
print("internal status:", collections.Counter(r["internal_status"] for r in ag))
print("rewrite used:", sum(bool(r["rewrite_used"]) for r in ag), "| correction used:", sum(bool(r["correction_used"]) for r in ag))
for (s, i), r in sorted(last.items(), key=lambda x: (x[0][1], x[0][0])):
    a = r["audit"]["summary"]
    if a["unsupported"] or a["contradicted"]:
        print(s, i, a)
        for v in r["audit"]["verdicts"]:
            if v["label"] != "supported":
                print("   ", v["label"], "|", v["claim"], "|", v["note"])
    if r["category"] == "premise" and not r["abstained"]:
        print("ANSWERED PREMISE:", s, i, r["answer"])