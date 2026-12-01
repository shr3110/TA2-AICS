# Results (dev)

Automatic LLM-judge and claim audit; confirm with the manual audit sample.

| system | category | n | err | correct | abstain | abst.corr | false abst | ctx recall | ctx prec | claims | unsupp % | latency s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| agentic | ALL | 5 | 0 | 0.8 | 0.2 | None | 0.2 | 0.8 | 0.16 | 4 | 0.0 | 1.668 |
| agentic | direct | 5 | 0 | 0.8 | 0.2 | None | 0.2 | 0.8 | 0.16 | 4 | 0.0 | 1.668 |
| traditional | ALL | 5 | 0 | 0.8 | 0.2 | None | 0.2 | 0.8 | 0.16 | 4 | 0.0 | 1.48 |
| traditional | direct | 5 | 0 | 0.8 | 0.2 | None | 0.2 | 0.8 | 0.16 | 4 | 0.0 | 1.48 |

## Error cases (judge label != correct)

- **Q02 / agentic** (direct): What is ATT&CK technique T1566.001 and which tactic is it in?  
  -> incorrect: abstained on an answerable question
- **Q02 / traditional** (direct): What is ATT&CK technique T1566.001 and which tactic is it in?  
  -> incorrect: abstained on an answerable question