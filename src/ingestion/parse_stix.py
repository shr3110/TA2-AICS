"""Parse MITRE ATT&CK Enterprise STIX 2.1 into one searchable record per object.

Run:  python -m src.ingestion.parse_stix
Out:  data/processed/records.jsonl  (+ prints a data-quality report)
"""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

RAW = Path("data/raw/enterprise-attack.json")
OUT = Path("data/processed/records.jsonl")
KEEP = {"attack-pattern", "x-mitre-tactic", "course-of-action"}


def clean(text: str) -> str:
    """Strip ATT&CK citation markers/markdown links/HTML; keep technical meaning."""
    text = text or ""
    text = re.sub(r"\(Citation:[^)]*\)", "", text)          # (Citation: Foo 2020)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", text)  # [text](url) -> text
    text = re.sub(r"<[^>]+>", " ", text)                    # html tags
    text = text.replace("<code>", "").replace("</code>", "")
    return re.sub(r"\s+", " ", text).strip()


def mitre_ref(obj: dict):
    for ref in obj.get("external_references", []):
        if ref.get("source_name") == "mitre-attack":
            return ref.get("external_id"), ref.get("url")
    return None, None


def load_version(objects: list[dict]) -> str:
    col = next((o for o in objects if o["type"] == "x-mitre-collection"), {})
    return f"ATT&CK v{col.get('x_mitre_version', '?')} (modified {col.get('modified', '?')[:10]})"


def build_records() -> list[dict]:
    objects = json.loads(RAW.read_text(encoding="utf-8"))["objects"]
    version = load_version(objects)
    by_id = {o["id"]: o for o in objects}

    # tactic shortname -> tactic name (techniques reference tactics by shortname)
    tactic_name = {
        o["x_mitre_shortname"]: o["name"] for o in objects if o["type"] == "x-mitre-tactic"
    }

    # mitigation <-> technique links from 'mitigates' relationships
    mitigates = defaultdict(list)       # technique stix id -> [(mitigation id, how)]
    mitigated_by = defaultdict(list)    # mitigation stix id -> [technique stix ids]
    for r in objects:
        if r["type"] == "relationship" and r.get("relationship_type") == "mitigates":
            if r.get("revoked") or r.get("x_mitre_deprecated"):
                continue
            mitigates[r["target_ref"]].append((r["source_ref"], clean(r.get("description", ""))))
            mitigated_by[r["source_ref"]].append(r["target_ref"])

    def live(o):
        return o and not o.get("revoked") and not o.get("x_mitre_deprecated")

    records, seen = [], set()
    for o in objects:
        if o["type"] not in KEEP or not live(o):
            continue
        attack_id, url = mitre_ref(o)
        if not attack_id or o["id"] in seen:
            continue
        seen.add(o["id"])

        tactics = [
            tactic_name.get(p["phase_name"], p["phase_name"])
            for p in o.get("kill_chain_phases", [])
            if p.get("kill_chain_name") == "mitre-attack"
        ]
        related = []
        if o["type"] == "attack-pattern":
            related = [m for m, _ in mitigates.get(o["id"], []) if live(by_id.get(m))]
        elif o["type"] == "course-of-action":
            related = [t for t in mitigated_by.get(o["id"], []) if live(by_id.get(t))]

        kind = {"attack-pattern": "Technique", "x-mitre-tactic": "Tactic",
                "course-of-action": "Mitigation"}[o["type"]]
        if o["type"] == "attack-pattern" and o.get("x_mitre_is_subtechnique"):
            kind = "Sub-technique"

        # searchable text: header + description (+ readable relationships)
        parts = [f"{kind} {attack_id}: {o['name']}."]
        if tactics:
            parts.append(f"Tactics: {', '.join(tactics)}.")
        if o.get("x_mitre_platforms"):
            parts.append(f"Platforms: {', '.join(o['x_mitre_platforms'])}.")
        parts.append(clean(o.get("description", "")))
        if related:
            names = [f"{mitre_ref(by_id[r])[0]} {by_id[r]['name']}" for r in related]
            label = "Mitigated by" if o["type"] == "attack-pattern" else "Mitigates"
            parts.append(f"{label}: {'; '.join(names[:15])}.")

        records.append({
            "doc_id": o["id"],
            "attack_id": attack_id,
            "name": o["name"],
            "object_type": o["type"],
            "kind": kind,
            "description": clean(o.get("description", "")),
            "tactics": tactics,
            "related_ids": [mitre_ref(by_id[r])[0] for r in related],
            "source_url": url,
            "dataset_version": version,
            "text": " ".join(p for p in parts if p),
        })
    return records


def report(records: list[dict]) -> None:
    print(f"records: {len(records)}  |  {records[0]['dataset_version']}")
    print("by kind:", dict(Counter(r["kind"] for r in records)))
    ids = Counter(r["attack_id"] for r in records)
    print("duplicate ATT&CK IDs:", [i for i, c in ids.items() if c > 1])
    print("missing description:", [r["attack_id"] for r in records if not r["description"]])
    print("missing url:", [r["attack_id"] for r in records if not r["source_url"]])
    valid = {r["attack_id"] for r in records}
    broken = [(r["attack_id"], x) for r in records for x in r["related_ids"] if x not in valid]
    print("broken relationships:", broken[:5], f"({len(broken)})")


if __name__ == "__main__":
    recs = build_records()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    report(recs)
    print(f"wrote {OUT}")
