"""Phase 3 CLI: Build persistent ChromaDB in data/chroma/ and run a family thriller search."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.ingest.embed_index import build_vector_index, get_embedding_model, query_vector_index
from src.ingest.load_clean import DEFAULT_PROCESSED_DIR


def main() -> None:
    stats = build_vector_index()
    print("=== PHASE 3 VECTOR INDEX BUILD ===")
    print(json.dumps(stats, indent=2))

    titles_by_id = {
        t["title_id"]: t
        for t in json.loads((DEFAULT_PROCESSED_DIR / "titles.json").read_text(encoding="utf-8"))
    }

    model = get_embedding_model()
    query = "family thriller suspense mystery safe to watch with family"
    raw_hits = query_vector_index(query_text=query, n_results=20, model=model)

    # Filter to family-friendly (exclude Unknown, A, U/A 16+; prefer watch_with Family or Thriller genre)
    family_safe_hits = []
    for hit in raw_hits:
        t = titles_by_id[hit["title_id"]]
        cert = t["certification_in"]
        if cert in {"Unknown", "A", "U/A 16+"}:
            continue
        if "Thriller" in t["genres"] or "Family" in t["watch_with"]:
            family_safe_hits.append((hit, t))
        if len(family_safe_hits) == 5:
            break

    print("\n=== TOP 5 RAW SEMANTIC HITS: 'family thriller' ===")
    for hit in raw_hits[:5]:
        t = titles_by_id[hit["title_id"]]
        print(
            json.dumps(
                {
                    "title_id": t["title_id"],
                    "title": t["title"],
                    "type": t["type"],
                    "year": t["release_year"],
                    "language": t["language"],
                    "certification_in": t["certification_in"],
                    "genres": t["genres"],
                    "watch_with": t["watch_with"],
                    "similarity": hit["similarity"],
                },
                ensure_ascii=False,
            )
        )

    print("\n=== TOP 5 FAMILY-SAFE THRILLER PICKS (CERT != Unknown/A/16+) ===")
    for hit, t in family_safe_hits:
        print(
            json.dumps(
                {
                    "title_id": t["title_id"],
                    "title": t["title"],
                    "type": t["type"],
                    "year": t["release_year"],
                    "language": t["language"],
                    "runtime_min": t["runtime_min"],
                    "seasons": t["seasons"],
                    "rating": t["rating"],
                    "certification_in": t["certification_in"],
                    "genres": t["genres"],
                    "watch_with": t["watch_with"],
                    "hook": t["hook"],
                    "watch_options": t["watch_options"],
                    "tmdb_url": t["tmdb_url"],
                    "similarity": hit["similarity"],
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
