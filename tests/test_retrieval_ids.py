"""ID lookup (v2 retrieval fix). The embedding model and Chroma are faked, so this runs offline."""
from src.retrieval import store


class FakeModel:
    def encode(self, texts, **kw):
        import numpy as np
        return np.zeros((len(texts), 3))


class FakeCollection:
    def query(self, query_embeddings, n_results):
        ids = ["x1", "x2", "x3", "x4", "x5"][:n_results]
        return {"ids": [ids], "documents": [[f"doc {i}" for i in ids]],
                "metadatas": [[{"attack_id": "T0000", "name": i, "object_type": "attack-pattern", "source_url": "u"} for i in ids]],
                "distances": [[0.5] * len(ids)]}


def _patch(monkeypatch, lookup=True):
    monkeypatch.setattr(store, "_model", lambda: FakeModel())
    monkeypatch.setattr(store, "_collection", lambda: FakeCollection())
    monkeypatch.setattr(store, "ID_LOOKUP", lookup)


def test_named_ids_come_first_and_semantic_fills_the_rest(monkeypatch):
    _patch(monkeypatch)
    out = store.retrieve("Which mitigations help against both T1550.002 and T1548.002?", 5)
    assert [d["metadata"]["attack_id"] for d in out[:2]] == ["T1550.002", "T1548.002"]
    assert len(out) == 5 and out[0]["score"] == 1.0 and out[0]["text"].startswith("Sub-technique T1550.002")


def test_unknown_ids_and_no_ids_fall_back_to_semantic(monkeypatch):
    _patch(monkeypatch)
    assert [d["doc_id"] for d in store.retrieve("What does T1999 do?", 3)] == ["x1", "x2", "x3"]
    assert [d["doc_id"] for d in store.retrieve("how do hackers use email", 2)] == ["x1", "x2"]


def test_flag_off_reproduces_v1(monkeypatch):
    _patch(monkeypatch, lookup=False)
    assert [d["doc_id"] for d in store.retrieve("What is T1566.001?", 2)] == ["x1", "x2"]
