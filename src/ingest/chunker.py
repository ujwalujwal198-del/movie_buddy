"""Phase 2: Enriched 1-title-per-chunk builder for ChromaDB + FastEmbed."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.ingest.load_clean import DEFAULT_PROCESSED_DIR

PLACEHOLDER_SENTENCE_RE = re.compile(
    r"\s*No one has entered a biography for him\.?\s*",
    flags=re.IGNORECASE,
)

SCALAR_METADATA_KEYS = (
    "title_id",
    "type",
    "language",
    "industry",
    "era",
    "release_year",
    "runtime_min",
    "length_bucket",
    "seasons",
    "episodes",
    "binge_hours",
    "certification_in",
    "intensity",
    "free_to_watch",
    "rating",
    "vote_count",
    "popularity",
)

CHROMA_PRIMITIVE_TYPES = (str, int, float, bool)


def build_embedding_document(title: dict[str, Any]) -> str:
    """Build enriched semantic text for 1 title = 1 entity chunk."""
    base_text = title.get("search_text") or ""
    if title.get("has_placeholder_overview"):
        base_text = PLACEHOLDER_SENTENCE_RE.sub(" ", base_text)
    base_text = " ".join(base_text.split()).strip()

    extra_parts: list[str] = []
    if title.get("mood"):
        extra_parts.append(f"Mood: {', '.join(title['mood'])}.")
    if title.get("themes"):
        extra_parts.append(f"Themes: {', '.join(title['themes'])}.")
    if title.get("intensity"):
        extra_parts.append(f"Intensity: {title['intensity']}.")
    if title.get("watch_with"):
        extra_parts.append(f"Best watched with: {', '.join(title['watch_with'])}.")
    if title.get("director_or_creator"):
        extra_parts.append(f"Director/Creator: {title['director_or_creator']}.")
    if title.get("top_cast"):
        extra_parts.append(f"Cast: {title['top_cast']}.")

    if extra_parts:
        return f"{base_text} {' '.join(extra_parts)}".strip()
    return base_text


def build_scalar_metadata(title: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Extract non-null ChromaDB-compatible scalar metadata for pre-filtering."""
    metadata: dict[str, str | int | float | bool] = {}
    for key in SCALAR_METADATA_KEYS:
        val = title.get(key)
        if val is None:
            continue
        if not isinstance(val, CHROMA_PRIMITIVE_TYPES):
            raise TypeError(
                f"Metadata key {key!r} on {title.get('title_id')} must be scalar, got {type(val).__name__}"
            )
        metadata[key] = val
    return metadata


def build_chunk(title: dict[str, Any]) -> dict[str, Any]:
    """Build one chunk object containing id, enriched document, and scalar metadata."""
    title_id = title["title_id"]
    document = build_embedding_document(title)
    if not document:
        raise ValueError(f"Empty embedding document for {title_id}")
    metadata = build_scalar_metadata(title)
    return {
        "id": title_id,
        "document": document,
        "metadata": metadata,
    }


def run_chunking(processed_dir: Path = DEFAULT_PROCESSED_DIR) -> dict[str, Any]:
    """Read cleaned titles from processed_dir and write chunks.json + chunking_report.json."""
    titles_path = processed_dir / "titles.json"
    if not titles_path.is_file():
        raise FileNotFoundError(f"Cleaned titles not found: {titles_path}")

    titles = json.loads(titles_path.read_text(encoding="utf-8"))
    chunks = [build_chunk(title) for title in titles]

    char_lens = sorted(len(c["document"]) for c in chunks)
    word_lens = sorted(len(c["document"].split()) for c in chunks)
    n = len(chunks)

    report = {
        "chunk_strategy": "enriched_1_title_per_chunk",
        "chunk_count": n,
        "char_length": {
            "min": char_lens[0],
            "avg": round(sum(char_lens) / n, 1),
            "p95": char_lens[int(0.95 * n)],
            "max": char_lens[-1],
        },
        "word_length": {
            "min": word_lens[0],
            "avg": round(sum(word_lens) / n, 1),
            "p95": word_lens[int(0.95 * n)],
            "max": word_lens[-1],
        },
        "words_over_350": sum(1 for w in word_lens if w > 350),
        "scalar_metadata_keys": list(SCALAR_METADATA_KEYS),
    }

    (processed_dir / "chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (processed_dir / "chunking_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report
