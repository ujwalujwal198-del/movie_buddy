"""Phase 4: Two-stage hybrid retrieval (ChromaDB scalar pre-filters + exact post-filtering)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding

from src.ingest.embed_index import (
    DEFAULT_CHROMA_DIR,
    DEFAULT_COLLECTION_NAME,
    EMBEDDING_MODEL_NAME,
    get_chroma_collection,
    get_embedding_model,
)
from src.ingest.load_clean import DEFAULT_PROCESSED_DIR
from src.rag.query_parser import ParsedQuery, parse_query

FAMILY_SAFE_CERTS = ["U", "UA", "U/A 7+", "U/A 13+"]


class MovieBuddyRetriever:
    """Stateless hybrid retriever backed by ChromaDB and processed titles.json."""

    def __init__(
        self,
        titles_path: Path = DEFAULT_PROCESSED_DIR / "titles.json",
        chroma_dir: Path = DEFAULT_CHROMA_DIR,
        collection_name: str = DEFAULT_COLLECTION_NAME,
        model: TextEmbedding | None = None,
    ) -> None:
        titles_list = json.loads(titles_path.read_text(encoding="utf-8"))
        self.titles_by_id: dict[str, dict[str, Any]] = {t["title_id"]: t for t in titles_list}
        self.model = model or get_embedding_model(EMBEDDING_MODEL_NAME)
        self.collection = get_chroma_collection(chroma_dir=chroma_dir, collection_name=collection_name)

    def _build_where(self, pq: ParsedQuery) -> dict[str, Any] | None:
        clauses: list[dict[str, Any]] = []
        if pq.title_type:
            clauses.append({"type": pq.title_type})
        if pq.languages:
            if len(pq.languages) == 1:
                clauses.append({"language": pq.languages[0]})
            else:
                clauses.append({"language": {"$in": pq.languages}})
        if pq.era:
            clauses.append({"era": pq.era})
        if pq.free_to_watch is True:
            clauses.append({"free_to_watch": True})
        if pq.max_runtime_min is not None:
            clauses.append({"runtime_min": {"$lte": pq.max_runtime_min}})
        if pq.min_runtime_min is not None:
            clauses.append({"runtime_min": {"$gte": pq.min_runtime_min}})
        if pq.family_safe:
            clauses.append({"certification_in": {"$in": FAMILY_SAFE_CERTS}})
        if pq.intensity:
            clauses.append({"intensity": pq.intensity})

        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    def _passes_post_filters(self, title: dict[str, Any], pq: ParsedQuery) -> bool:
        if pq.platform_groups:
            if not any(pg in title["platform_groups"] for pg in pq.platform_groups):
                return False
        if pq.watch_with:
            if not any(w in title["watch_with"] or "Anyone" in title["watch_with"] for w in pq.watch_with):
                return False
        if pq.avoid_content:
            if any(note in title["content_notes"] for note in pq.avoid_content):
                return False
        return True

    def _find_seed_title(self, seed_query: str) -> dict[str, Any] | None:
        target = seed_query.strip().lower()
        exact = [
            t
            for t in self.titles_by_id.values()
            if (t["title"] or "").lower() == target or (t["original_title"] or "").lower() == target
        ]
        if exact:
            return max(exact, key=lambda t: t.get("popularity") or 0.0)
        partial = [
            t
            for t in self.titles_by_id.values()
            if target in (t["title"] or "").lower()
        ]
        if partial:
            return max(partial, key=lambda t: t.get("popularity") or 0.0)
        return None

    def _rank_score(self, similarity: float, title: dict[str, Any], hidden_gems: bool) -> float:
        rating_boost = ((title.get("rating") or 0.0) / 10.0) * 0.08
        if hidden_gems:
            pop = title.get("popularity") or 1.0
            gem_boost = 0.06 if pop < 20.0 else 0.0
            return similarity + rating_boost + gem_boost
        return similarity + rating_boost

    def _run_chroma_search(
        self,
        query_vec: list[float],
        pq: ParsedQuery,
        exclude_id: str | None = None,
        n_results: int = 80,
    ) -> list[dict[str, Any]]:
        where = self._build_where(pq)
        kwargs: dict[str, Any] = {
            "query_embeddings": [query_vec],
            "n_results": n_results,
            "include": ["distances"],
        }
        if where:
            kwargs["where"] = where

        res = self.collection.query(**kwargs)
        ids = res["ids"][0]
        dists = res["distances"][0]

        candidates: list[dict[str, Any]] = []
        for tid, dist in zip(ids, dists):
            if exclude_id and tid == exclude_id:
                continue
            title = self.titles_by_id.get(tid)
            if not title or not self._passes_post_filters(title, pq):
                continue
            sim = round(1.0 - float(dist), 4)
            score = round(self._rank_score(sim, title, pq.hidden_gems), 4)
            candidates.append(
                {
                    "title_id": tid,
                    "similarity": sim,
                    "score": score,
                    "title": title,
                }
            )

        candidates.sort(key=lambda c: c["score"], reverse=True)
        return candidates[:5]

    def _relaxation_suggestions(
        self,
        query_vec: list[float],
        pq: ParsedQuery,
        exclude_id: str | None,
    ) -> list[str]:
        probes: list[tuple[str, dict[str, Any]]] = []
        if pq.free_to_watch:
            probes.append(("free_to_watch (include Subscription/Rent)", {"free_to_watch": None}))
        if pq.platform_groups:
            probes.append((f"platform ({', '.join(pq.platform_groups)})", {"platform_groups": []}))
        if pq.max_runtime_min is not None:
            probes.append((f"runtime under {int(pq.max_runtime_min)} min", {"max_runtime_min": None}))
        if pq.era:
            probes.append((f"era ({pq.era})", {"era": None}))
        if pq.languages:
            probes.append((f"language ({', '.join(pq.languages)})", {"languages": []}))
        if pq.family_safe:
            probes.append(("family-safe certificate filter", {"family_safe": False, "watch_with": []}))

        suggestions: list[str] = []
        for label, overrides in probes:
            relaxed = ParsedQuery(**{**pq.__dict__, **overrides})
            hits = self._run_chroma_search(query_vec, relaxed, exclude_id=exclude_id, n_results=40)
            if hits:
                suggestions.append(f"Relax {label} ({len(hits)} match(es) found)")
        return suggestions

    def retrieve(self, query: str) -> dict[str, Any]:
        """Execute deterministic two-stage retrieval and return up to 5 picks or relaxation advice."""
        start = time.perf_counter()
        pq = parse_query(query)

        exclude_id: str | None = None
        seed_notice: str | None = None
        embed_text = pq.vibe_query

        if pq.seed_title:
            seed = self._find_seed_title(pq.seed_title)
            if seed:
                exclude_id = seed["title_id"]
                embed_text = seed["search_text"]
            else:
                seed_notice = f"'{pq.seed_title}' is not in the 3,000-title dataset; showing closest vibe matches from the dataset instead."

        query_vec = next(self.model.embed([embed_text])).tolist()
        picks = self._run_chroma_search(query_vec, pq, exclude_id=exclude_id, n_results=80)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)

        if not picks:
            suggestions = self._relaxation_suggestions(query_vec, pq, exclude_id=exclude_id)
            return {
                "status": "no_match",
                "query": query,
                "seed_notice": seed_notice,
                "message": "Nothing in the 3,000-title dataset matches all of those filters.",
                "relaxation_suggestions": suggestions
                or ["Try broadening your mood, genre, or language."],
                "picks": [],
                "elapsed_ms": elapsed_ms,
            }

        return {
            "status": "ok",
            "query": query,
            "seed_notice": seed_notice,
            "picks": picks,
            "elapsed_ms": elapsed_ms,
        }
