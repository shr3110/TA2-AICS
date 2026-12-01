# Results (v2)

Automatic LLM-judge and claim audit; confirm with the manual audit sample.

| system | category | n | err | correct | abstain | abst.corr | false abst | ctx recall | ctx prec | claims | unverified | unsupp % | latency s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| agentic | ALL | 40 | 0 | 1.0 | 0.275 | 1.0 | 0.0 | 0.755 | 0.291 | 95 | 0 | 0.0 | 3.866 |
| agentic | ambiguous | 6 | 0 | 1.0 | 0.0 | None | 0.0 | 0.636 | 0.3 | 34 | 0 | 0.0 | 0.058 |
| agentic | direct | 12 | 0 | 1.0 | 0.0 | None | 0.0 | 0.906 | 0.233 | 19 | 0 | 0.0 | 2.391 |
| agentic | multi | 10 | 0 | 1.0 | 0.0 | None | 0.0 | 0.624 | 0.38 | 41 | 0 | 0.0 | 8.269 |
| agentic | premise | 6 | 0 | 1.0 | 0.833 | None | None | 0.8 | 0.24 | 1 | 0 | 0.0 | 7.062 |
| agentic | unanswerable | 6 | 0 | 1.0 | 1.0 | 1.0 | None | None | None | 0 | 0 | None | 0.088 |
| traditional | ALL | 40 | 0 | 0.975 | 0.3 | 1.0 | 0.0 | 0.725 | 0.279 | 95 | 0 | 3.2 | 0.617 |
| traditional | ambiguous | 6 | 0 | 0.833 | 0.0 | None | 0.0 | 0.469 | 0.233 | 36 | 0 | 0.0 | 0.048 |
| traditional | direct | 12 | 0 | 1.0 | 0.0 | None | 0.0 | 0.906 | 0.233 | 20 | 0 | 5.0 | 0.632 |
| traditional | multi | 10 | 0 | 1.0 | 0.0 | None | 0.0 | 0.624 | 0.38 | 39 | 0 | 5.1 | 1.275 |
| traditional | premise | 6 | 0 | 1.0 | 1.0 | None | None | 0.8 | 0.24 | 0 | 0 | None | 0.643 |
| traditional | unanswerable | 6 | 0 | 1.0 | 1.0 | 1.0 | None | None | None | 0 | 0 | None | 0.032 |

## Error cases (judge label != correct)

- **Q24 / traditional** (ambiguous): What is the thing where attackers steal passwords out of Windows memory?  
  -> incorrect: The answer describes extracting passwords from password managers (T1555.005) instead of dumping credentials from Windows memory/LSASS (T1003.001) as asked in the question and specified in the reference.