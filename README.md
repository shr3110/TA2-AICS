# Agentic RAG – MITRE ATT&CK Enterprise
Setup:
    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python -m src.ingestion.parse_stix    # data/raw -> data/processed/records.jsonl
    python -m src.retrieval.store         # build Chroma index + sanity queries
Dataset: ATT&CK Enterprise v20.1 (modified 2026-11-05), github.com/mitre-attack/attack-stix-data
