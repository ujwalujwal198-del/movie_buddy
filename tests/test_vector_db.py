"""Phase 3 tests: validate FastEmbed ONNX + persistent ChromaDB in data/chroma/."""

import importlib.util

from src.ingest.embed_index import (
    DEFAULT_CHROMA_DIR,
    DEFAULT_COLLECTION_NAME,
    EMBEDDING_MODEL_NAME,
    get_chroma_collection,
    get_embedding_model,
    query_vector_index,
)


def test_no_pytorch_or_sentence_transformers() -> None:
    assert importlib.util.find_spec("torch") is None
    assert importlib.util.find_spec("sentence_transformers") is None


def test_chroma_persists_3000_vectors_in_data_chroma() -> None:
    assert DEFAULT_CHROMA_DIR.is_dir()
    collection = get_chroma_collection(DEFAULT_CHROMA_DIR, DEFAULT_COLLECTION_NAME)
    assert collection.count() == 3000

    sample = collection.get(ids=["m_1726"], include=["metadatas", "embeddings"])
    assert sample["ids"] == ["m_1726"]
    assert sample["metadatas"][0]["title_id"] == "m_1726"
    assert sample["metadatas"][0]["language"] == "English"
    assert len(sample["embeddings"][0]) == 384


def test_semantic_query_family_thriller() -> None:
    model = get_embedding_model(EMBEDDING_MODEL_NAME)
    hits = query_vector_index(
        query_text="family thriller suspense mystery",
        n_results=5,
        model=model,
    )
    assert len(hits) == 5
    assert all(h["similarity"] > 0.3 for h in hits)
    assert all("title_id" in h["metadata"] for h in hits)
