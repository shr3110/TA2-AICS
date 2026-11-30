# Data provenance

| Item | Value |
|---|---|
| Dataset | MITRE ATT&CK Enterprise, STIX 2.1 |
| Source | https://github.com/mitre-attack/attack-stix-data (`enterprise-attack/enterprise-attack.json`); portal: https://attack.mitre.org/resources/attack-data-and-tools/ |
| Version | ATT&CK v20.1 (collection modified 2026-11-05) |
| Snapshot recorded | 2026-12-01 |
| SHA-256 of `raw/enterprise-attack.json` | `539a843a7b53ed9749740b2123dddae3726b1a4831841c32aca740b011b910b5` |

* `raw/` - untouched MITRE snapshot (do not edit).
* `processed/records.jsonl` - one searchable record per tactic / technique / sub-technique / mitigation (765 records),
  produced by `python -m src.ingestion.parse_stix`. Revoked and deprecated objects are skipped.
* `evaluation/questions.jsonl` - 40 labelled questions (12 direct, 10 multi-record, 6 ambiguous, 6 unanswerable, 6 false-premise)
  with expected answer, expected behavior and relevant ATT&CK IDs. Every ID is checked against `processed/records.jsonl` by `tests/test_questions.py`.

Verify the snapshot: `python -c "import hashlib;print(hashlib.sha256(open('data/raw/enterprise-attack.json','rb').read()).hexdigest())"`

Use of ATT&CK follows MITRE's terms of use (attribution: (c) The MITRE Corporation, ATT&CK(R)).

## Manual spot-check (blueprint 3.4: compare 10-20 records with attack.mitre.org)
Tick these off by opening https://attack.mitre.org/techniques/<ID>/ and comparing name, tactic(s) and mitigations:
T1566.001, T1003.001, T1059.001, T1053.005, T1055, T1021.001, T1078, T1110, T1486, T1490, M1032, M1053, M1049, TA0001, TA0040.
