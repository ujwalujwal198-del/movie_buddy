"""Phase 3: FastEmbed ONNX embeddings and persistent ChromaDB index in data/chroma/."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from fastembed import TextEmbedding

from src.ingest.load_clean import DEFAULT_PROCESSED_DIR, ROOT_DIR

DEFAULT_CHROMA_DIR = ROOT_DIR / "data" / "chroma"
DEFAULT_COLLECTION_NAME = "movie_buddy_titles"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"


def get_embedding_model(model_name: str = EMBEDDING_MODEL_NAME) -> TextEmbedding:
    """Load the local CPU ONNX FastEmbed model (no PyTorch, no API key)."""
    return TextEmbedding(model_name=model_name)


def get_chroma_collection(
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
) -> chromadb.Collection:
    """Open or create the persistent local ChromaDB collection."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def _dir_size_mb(path: Path) -> float:
    total_bytes = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return round(total_bytes / (1024 * 1024), 2)


def build_vector_index(
    chunks_path: Path = DEFAULT_PROCESSED_DIR / "chunks.json",
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    model_name: str = EMBEDDING_MODEL_NAME,
    batch_size: int = 128,
) -> dict[str, Any]:
    """Embed all chunks with FastEmbed ONNX and upsert into local ChromaDB."""
    if not chunks_path.is_file():
        raise FileNotFoundError(f"Chunks file not found: {chunks_path}")

    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    if not chunks:
        raise ValueError("Chunks file is empty")

    start = time.perf_counter()
    model = get_embedding_model(model_name=model_name)
    collection = get_chroma_collection(chroma_dir=chroma_dir, collection_name=collection_name)

    embedding_dim = 0
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        ids = [item["id"] for item in batch]
        docs = [item["document"] for item in batch]
        metas = [item["metadata"] for item in batch]
        vectors = [vec.tolist() for vec in model.embed(docs, batch_size=batch_size)]
        if vectors and embedding_dim == 0:
            embedding_dim = len(vectors[0])
        collection.upsert(
            ids=ids,
            embeddings=vectors,
            documents=docs,
            metadatas=metas,
        )

    elapsed = round(time.perf_counter() - start, 2)
    return {
        "model_name": model_name,
        "collection_name": collection_name,
        "chroma_dir": str(chroma_dir),
        "count": collection.count(),
        "embedding_dim": embedding_dim,
        "elapsed_sec": elapsed,
        "disk_size_mb": _dir_size_mb(chroma_dir),
    }


def query_vector_index(
    query_text: str,
    n_results: int = 5,
    where: dict[str, Any] | None = None,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    model: TextEmbedding | None = None,
) -> list[dict[str, Any]]:
    """Run semantic search against the persistent ChromaDB index."""
    embed_model = model or get_embedding_model()
    query_vec = next(embed_model.embed([query_text])).tolist()
    collection = get_chroma_collection(chroma_dir=chroma_dir, collection_name=collection_name)

    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": n_results,
        "include": ["metadatas", "documents", "distances"],
    }
    if where:
        kwargs["where"] = where

    res = collection.query(**kwargs)
    ids = res["ids"][0]
    metas = res["metadatas"][0]
    docs = res["documents"][0]
    dists = res["distances"][0]

    results: list[dict[str, Any]] = []
    for tid, meta, doc, dist in zip(ids, metas, docs, dists):
        results.append(
            {
                "title_id": tid,
                "distance": round(float(dist), 4),
                "similarity": round(1.0 - float(dist), 4),
                "metadata": meta,
                "document": doc,
            }
        )
    return results
