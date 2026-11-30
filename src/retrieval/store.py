"""Embeddings + ChromaDB + retrieve().

Build index:  python -m src.retrieval.store
Use:          from src.retrieval.store import retrieve
"""
import json
from functools import lru_cache
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

RECORDS = Path("data/processed/records.jsonl")
DB_DIR = "chroma_db"
COLLECTION = "attack_enterprise"
MODEL_NAME = "all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    return SentenceTransformer(MODEL_NAME)


def _collection():
    client = chromadb.PersistentClient(path=DB_DIR)
    # cosine space so score = 1 - distance is a similarity in [~0, 1]
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def load_and_prepare_data() -> list[dict]:
    return [json.loads(line) for line in RECORDS.read_text(encoding="utf-8").splitlines()]


def build_vector_store(records: list[dict]) -> None:
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        client.delete_collection(COLLECTION)   # rebuild cleanly
    except Exception:
        pass
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    texts = [r["text"] for r in records]
    embeddings = _model().encode(texts, batch_size=64, show_progress_bar=True,
                                 normalize_embeddings=True).tolist()
    col.add(
        ids=[r["doc_id"] for r in records],
        documents=texts,
        embeddings=embeddings,
        metadatas=[{
            "name": r["name"],
            "attack_id": r["attack_id"],
            "object_type": r["object_type"],
            "kind": r["kind"],
            "tactics": ", ".join(r["tactics"]),
            "source_url": r["source_url"],
            "dataset_version": r["dataset_version"],
        } for r in records],
    )
    print(f"indexed {col.count()} records with {MODEL_NAME}")


def retrieve(query: str, top_k: int = 5) -> list[dict]:
    """Agreed contract: [{doc_id, text, metadata{name, attack_id, object_type, source_url}, score}]"""
    q = _model().encode([query], normalize_embeddings=True).tolist()
    res = _collection().query(query_embeddings=q, n_results=top_k)
    return [
        {"doc_id": i, "text": d, "metadata": m, "score": round(1 - dist, 4)}
        for i, d, m, dist in zip(res["ids"][0], res["documents"][0],
                                 res["metadatas"][0], res["distances"][0])
    ]


if __name__ == "__main__":
    build_vector_store(load_and_prepare_data())
    for q in ["How do attackers use phishing attachments?",
              "What mitigates credential dumping from LSASS?",
              "What is the capital of France?"]:
        print(f"\nQ: {q}")
        for r in retrieve(q, 3):
            m = r["metadata"]
            print(f"  {r['score']:.3f}  {m['attack_id']:<10} {m['name']}")
