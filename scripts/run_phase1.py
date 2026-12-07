"""Run Phase 1 data loading and cleaning, then print counts and sample rows."""

import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.ingest.load_clean import DEFAULT_PROCESSED_DIR, run_load_and_clean


def main() -> None:
    report = run_load_and_clean()
    print("=== ROW COUNTS (ALL 4 SHEETS) ===")
    for sheet, count in report["row_counts"].items():
        print(f"  {sheet}: {count}")

    print("\n=== CLEANING SUMMARY ===")
    print("  Types:", report["title_type_counts"])
    print("  cert_unknown_count:", report["cert_unknown_count"])
    print("  cert_normalized_count:", report["cert_normalized_count"])
    print("  platform_group_count:", report["platform_group_count"])
    print("  placeholder_overview_ids:", report["placeholder_overview_ids"])

    titles = json.loads((DEFAULT_PROCESSED_DIR / "titles.json").read_text(encoding="utf-8"))
    wtw = json.loads((DEFAULT_PROCESSED_DIR / "where_to_watch.json").read_text(encoding="utf-8"))
    data_dict = json.loads((DEFAULT_PROCESSED_DIR / "data_dictionary.json").read_text(encoding="utf-8"))
    credits = json.loads((DEFAULT_PROCESSED_DIR / "sources_and_credits.json").read_text(encoding="utf-8"))

    # Pick 4 diverse sample titles (e.g., Movie, Series, Unknown cert, Kannada free-to-watch)
    sample_titles = [
        titles[0],
        next(t for t in titles if t["type"] == "Series"),
        next(t for t in titles if t["certification_in"] == "Unknown"),
        next(t for t in titles if t["language"] == "Kannada" and t["free_to_watch"]),
    ]

    print("\n=== 4 SAMPLE CLEANED TITLES ===")
    for t in sample_titles:
        summary = {
            "title_id": t["title_id"],
            "type": t["type"],
            "title": t["title"],
            "language": t["language"],
            "release_year": t["release_year"],
            "runtime_min": t["runtime_min"],
            "seasons": t["seasons"],
            "certification_in": t["certification_in"],
            "mood": t["mood"],
            "themes": t["themes"],
            "intensity": t["intensity"],
            "free_to_watch": t["free_to_watch"],
            "platform_groups": t["platform_groups"],
            "watch_options": t["watch_options"][:3],
            "tmdb_url": t["tmdb_url"],
        }
        print(json.dumps(summary, ensure_ascii=False))

    print("\n=== 3 SAMPLE WHERE TO WATCH ROWS ===")
    for w in wtw[:3]:
        print(json.dumps(w, ensure_ascii=False))

    print("\n=== 3 SAMPLE DATA DICTIONARY ROWS ===")
    for d in data_dict[:3]:
        print(json.dumps(d, ensure_ascii=False))

    print("\n=== SOURCES AND CREDITS ROWS ===")
    for c in credits:
        print(json.dumps(c, ensure_ascii=False))


if __name__ == "__main__":
    main()
