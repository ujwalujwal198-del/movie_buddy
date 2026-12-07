"""Phase 2 tests: validate enriched 1-title-per-chunk outputs and Chroma scalar metadata."""

import json

from src.ingest.chunker import CHROMA_PRIMITIVE_TYPES
from src.ingest.load_clean import DEFAULT_PROCESSED_DIR


def test_chunks_count_and_1_to_1_title_ids() -> None:
    titles = json.loads((DEFAULT_PROCESSED_DIR / "titles.json").read_text(encoding="utf-8"))
    chunks = json.loads((DEFAULT_PROCESSED_DIR / "chunks.json").read_text(encoding="utf-8"))

    assert len(chunks) == 3000
    assert [c["id"] for c in chunks] == [t["title_id"] for t in titles]


def test_chunk_documents_enriched_and_within_token_budget() -> None:
    chunks = json.loads((DEFAULT_PROCESSED_DIR / "chunks.json").read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in chunks}

    for c in chunks:
        doc = c["document"]
        assert isinstance(doc, str) and len(doc.strip()) > 0
        assert "no one has entered a biography for him" not in doc.lower()
        assert len(doc.split()) <= 350

    sample_movie = by_id["m_1726"]["document"]
    assert "Mood: Epic." in sample_movie
    assert "Themes: Superheroes." in sample_movie
    assert "Director/Creator: Jon Favreau." in sample_movie

    # Placeholder overview rows retain vibe/credit enrichment without placeholder text
    assert "Mood: Funny, Romantic, Heartbreaking." in by_id["m_256024"]["document"]
    assert "Mood: Funny, Romantic, Dark." in by_id["m_256027"]["document"]


def test_chunk_metadata_only_non_null_chroma_primitives() -> None:
    chunks = json.loads((DEFAULT_PROCESSED_DIR / "chunks.json").read_text(encoding="utf-8"))

    for c in chunks:
        meta = c["metadata"]
        assert meta["title_id"] == c["id"]
        for key, val in meta.items():
            assert val is not None, f"Null metadata for {c['id']}.{key}"
            assert isinstance(val, CHROMA_PRIMITIVE_TYPES), (
                f"Invalid metadata type for {c['id']}.{key}: {type(val).__name__}"
            )
