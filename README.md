# Agentic RAG with Self-Correction & Hallucination Grading - MITRE ATT&CK Enterprise

Compares **E1 Traditional RAG** (retrieve top-k -> answer) with **E2 Agentic RAG**
(retrieve -> grade relevance -> rewrite once -> answer -> verify claims -> correct once or abstain)
on one fixed ATT&CK snapshot (see `data/README.md`). Academic prototype - not an incident-response tool; answers are AI-generated.

## Setup
    python -m venv .venv
    .venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    copy .env.example .env              # then fill ONE provider block (never commit .env)
    python -m src.check_llm             # confirms the key / model work

## Run order
    python -m src.ingestion.parse_stix  # data/raw -> data/processed/records.jsonl
    python -m src.retrieval.store       # build Chroma index + sanity queries
    python -m src.rag.traditional "How do attackers use spearphishing attachments?"
    python -m src.agent.graph "How do bad actors make their malware come back after a reboot?"
    python -m pytest                    # offline tests, no API key needed
    streamlit run app/streamlit_app.py  # demo UI (Traditional / Agentic / Compare)
    python -m src.evaluation.evaluate --tag final    # both systems on all 40 questions -> experiments/

## Free-tier rate limits
Set `LLM_MIN_INTERVAL=6` in `.env` (seconds between real API calls). Every LLM response is cached in `.llm_cache/`,
so an interrupted evaluation resumes where it stopped and previously-run demo questions work without the API.
For honest latency numbers, run the final evaluation once with an empty cache (`LLM_CACHE=0` or delete `.llm_cache/`).

## Workflow limits (hard-coded in `src/agent/graph.py`)
* at most **1** query rewrite (then abstain if retrieval is still insufficient)
* at most **1** correction (then abstain if claims are still unsupported)
* a `supported` verdict counts only if it cites a really-retrieved ATT&CK ID and a quote that really occurs in that record

## Metrics (`experiments/summary_<tag>.md`, `metrics_<tag>.csv`, `per_question_<tag>.csv`)
Unsupported-claim rate = (not-supported + contradicted claims) / all claims checked x 100. Both systems' final answers are
audited by the SAME claim checker. Correctness uses an LLM judge against the reference answer; **fill the `manual_*` columns
in `per_question_<tag>.csv` for a sample of 10-15 answers** and report agreement. Context precision/recall are ID-based
against `relevant_ids`. Same-model judging is not ground truth - say so in the report.

## Layout
`src/ingestion` parse | `src/retrieval` embeddings+Chroma | `src/rag` baseline | `src/agent` LangGraph + prompts |
`src/verification` claim checks | `src/evaluation` metrics | `app/` Streamlit | `data/evaluation/` questions | `experiments/` results | `tests/`
