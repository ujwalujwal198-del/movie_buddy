"""Phase 4 tests: deterministic query parsing, hybrid retrieval, and zero-match relaxation."""

from src.rag.query_parser import parse_query
from src.rag.retriever import MovieBuddyRetriever


def test_parse_query_extracts_facts_free_runtime_and_avoids() -> None:
    pq = parse_query(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch, no gore"
    )
    assert pq.intensity == "Light"
    assert set(pq.languages) == {"Kannada", "Hindi"}
    assert pq.max_runtime_min == 120.0
    assert pq.free_to_watch is True
    assert pq.avoid_content == ["Gore"]
    assert "gore" not in pq.vibe_query.lower()


def test_retriever_filters_and_caps_at_5() -> None:
    retriever = MovieBuddyRetriever()
    res = retriever.retrieve(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"
    )
    assert res["status"] == "ok"
    assert 1 <= len(res["picks"]) <= 5
    for pick in res["picks"]:
        t = pick["title"]
        assert t["language"] in {"Kannada", "Hindi"}
        assert t["free_to_watch"] is True
        assert t["runtime_min"] is not None and t["runtime_min"] <= 120.0
        assert t["intensity"] == "Light"


def test_retriever_zero_match_returns_relaxation_suggestions() -> None:
    retriever = MovieBuddyRetriever()
    res = retriever.retrieve(
        "French silent documentary series from 1930s on aha free to watch under 10 minutes"
    )
    assert res["status"] == "no_match"
    assert res["picks"] == []
    assert len(res["relaxation_suggestions"]) >= 1


def test_more_like_excludes_seed_title() -> None:
    retriever = MovieBuddyRetriever()
    res = retriever.retrieve("more like Iron Man")
    assert res["status"] == "ok"
    assert all(p["title_id"] != "m_1726" for p in res["picks"])
