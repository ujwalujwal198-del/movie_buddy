"""Phase 1 tests: validate cleaned outputs for all 4 sheets and edge cases EC-001 to EC-010."""

import json
from pathlib import Path

from src.ingest.load_clean import (
    DEFAULT_PROCESSED_DIR,
    EXPECTED_PLATFORM_GROUPS,
    normalize_certification,
)

PROCESSED = DEFAULT_PROCESSED_DIR


def test_all_four_processed_files_exist_with_exact_counts() -> None:
    titles = json.loads((PROCESSED / "titles.json").read_text(encoding="utf-8"))
    wtw = json.loads((PROCESSED / "where_to_watch.json").read_text(encoding="utf-8"))
    data_dict = json.loads((PROCESSED / "data_dictionary.json").read_text(encoding="utf-8"))
    credits = json.loads((PROCESSED / "sources_and_credits.json").read_text(encoding="utf-8"))
    report = json.loads((PROCESSED / "cleaning_report.json").read_text(encoding="utf-8"))

    assert len(titles) == 3000
    assert len(wtw) == 8886
    assert len(data_dict) == 46
    assert len(credits) == 5
    assert report["row_counts"] == {
        "Titles": 3000,
        "Where to watch": 8886,
        "Data dictionary": 46,
        "Sources and credits": 5,
    }
    assert report["undocumented_columns"] == {"Titles": [], "Where to watch": []}


def test_certification_normalization_and_unknown_mapping() -> None:
    assert normalize_certification(None) == "Unknown"
    assert normalize_certification("") == "Unknown"
    assert normalize_certification("   ") == "Unknown"
    assert normalize_certification("UA ") == "UA"
    assert normalize_certification("U/A") == "UA"
    assert normalize_certification("U/A 13+") == "U/A 13+"

    titles = json.loads((PROCESSED / "titles.json").read_text(encoding="utf-8"))
    certs = [t["certification_in"] for t in titles]
    assert all(c and c == c.strip() for c in certs)
    assert "U/A" not in certs
    assert certs.count("Unknown") == 1226


def test_null_preservation_and_multi_label_tokens() -> None:
    titles = json.loads((PROCESSED / "titles.json").read_text(encoding="utf-8"))
    null_runtime = [t for t in titles if t["runtime_min"] is None]
    null_rating = [t for t in titles if t["rating"] is None]
    assert len(null_runtime) == 285
    assert len(null_rating) == 14

    for t in titles:
        assert isinstance(t["genres"], list)
        assert isinstance(t["mood"], list)
        assert isinstance(t["themes"], list)
        assert isinstance(t["watch_with"], list)
        assert isinstance(t["content_notes"], list)
        assert t["has_plot"] is True
        assert bool(t["search_text"])


def test_where_to_watch_platform_groups_and_free_flag() -> None:
    titles = json.loads((PROCESSED / "titles.json").read_text(encoding="utf-8"))
    wtw = json.loads((PROCESSED / "where_to_watch.json").read_text(encoding="utf-8"))

    assert all(w["region"] == "IN" for w in wtw)
    assert {w["platform_group"] for w in wtw} == EXPECTED_PLATFORM_GROUPS

    for t in titles:
        assert len(t["watch_options"]) >= 1
        assert set(t["platform_groups"]).issubset(EXPECTED_PLATFORM_GROUPS)
        has_free_option = any(
            w["access_type"] in {"Free", "Free with ads"} for w in t["watch_options"]
        )
        assert t["free_to_watch"] is has_free_option
