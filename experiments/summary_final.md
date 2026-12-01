# Results (final)

Automatic LLM-judge and claim audit; confirm with the manual audit sample.

| system | category | n | err | correct | abstain | abst.corr | false abst | ctx recall | ctx prec | claims | unsupp % | latency s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| agentic | ALL | 40 | 0 | 0.875 | 0.425 | 1.0 | 0.179 | 0.625 | 0.242 | 78 | 0.0 | 6.44 |
| agentic | ambiguous | 6 | 0 | 1.0 | 0.0 | None | 0.0 | 0.636 | 0.3 | 34 | 0.0 | 3.733 |
| agentic | direct | 12 | 0 | 0.917 | 0.083 | None | 0.083 | 0.822 | 0.217 | 14 | 0.0 | 1.206 |
| agentic | multi | 10 | 0 | 0.6 | 0.4 | None | 0.4 | 0.496 | 0.3 | 30 | 0.0 | 7.144 |
| agentic | premise | 6 | 0 | 1.0 | 1.0 | None | None | 0.4 | 0.12 | 0 | None | 15.287 |
| agentic | unanswerable | 6 | 0 | 1.0 | 1.0 | 1.0 | None | None | None | 0 | None | 9.595 |
| traditional | ALL | 40 | 0 | 0.85 | 0.425 | 1.0 | 0.179 | 0.641 | 0.242 | 80 | 0.0 | 2.912 |
| traditional | ambiguous | 6 | 0 | 0.833 | 0.0 | None | 0.0 | 0.469 | 0.233 | 36 | 0.0 | 11.34 |
| traditional | direct | 12 | 0 | 0.917 | 0.083 | None | 0.083 | 0.822 | 0.217 | 14 | 0.0 | 2.224 |
| traditional | multi | 10 | 0 | 0.6 | 0.4 | None | 0.4 | 0.496 | 0.3 | 30 | 0.0 | 1.039 |
| traditional | premise | 6 | 0 | 1.0 | 1.0 | None | None | 0.7 | 0.2 | 0 | None | 0.977 |
| traditional | unanswerable | 6 | 0 | 1.0 | 1.0 | 1.0 | None | None | None | 0 | None | 0.918 |

## Error cases (judge label != correct)

- **Q02 / agentic** (direct): What is ATT&CK technique T1566.001 and which tactic is it in?  
  -> incorrect: abstained on an answerable question
- **Q02 / traditional** (direct): What is ATT&CK technique T1566.001 and which tactic is it in?  
  -> incorrect: abstained on an answerable question
- **Q15 / agentic** (multi): What single mitigation is listed for both Data Encrypted for Impact (T1486) and Inhibit System Recovery (T1490)?  
  -> incorrect: abstained on an answerable question
- **Q15 / traditional** (multi): What single mitigation is listed for both Data Encrypted for Impact (T1486) and Inhibit System Recovery (T1490)?  
  -> incorrect: abstained on an answerable question
- **Q17 / agentic** (multi): Which mitigations help against both Pass the Hash (T1550.002) and Bypass User Account Control (T1548.002)?  
  -> incorrect: abstained on an answerable question
- **Q17 / traditional** (multi): Which mitigations help against both Pass the Hash (T1550.002) and Bypass User Account Control (T1548.002)?  
  -> incorrect: abstained on an answerable question
- **Q20 / agentic** (multi): What is the difference between Phishing (T1566) and Spearphishing Attachment (T1566.001) in ATT&CK?  
  -> incorrect: abstained on an answerable question
- **Q20 / traditional** (multi): What is the difference between Phishing (T1566) and Spearphishing Attachment (T1566.001) in ATT&CK?  
  -> incorrect: abstained on an answerable question
- **Q22 / agentic** (multi): Which mitigations are listed for both Drive-by Compromise (T1189) and Phishing (T1566)?  
  -> incorrect: abstained on an answerable question
- **Q22 / traditional** (multi): Which mitigations are listed for both Drive-by Compromise (T1189) and Phishing (T1566)?  
  -> incorrect: abstained on an answerable question
- **Q24 / traditional** (ambiguous): What is the thing where attackers steal passwords out of Windows memory?  
  -> incorrect: The answer describes extracting passwords from password managers (T1555.005) instead of dumping credentials from Windows memory/LSASS (T1003.001) as asked in the question and specified in the reference.