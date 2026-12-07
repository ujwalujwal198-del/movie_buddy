"""Phase 1: Load and clean all sheets from movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_XLSX_PATH = ROOT_DIR / "data" / "movie_buddy_starter_3000.xlsx"
DEFAULT_PROCESSED_DIR = ROOT_DIR / "data" / "processed"

EXPECTED_PLATFORM_GROUPS = {
    "Apple TV",
    "YouTube",
    "JioHotstar",
    "Amazon Prime Video",
    "Netflix",
    "Amazon (rent or buy)",
    "Vi Movies and TV",
    "ZEE5",
    "Prime Video add on",
    "Sun NXT",
    "MX Player",
    "SonyLIV",
    "Apple TV add on",
    "Other",
    "Lionsgate Play",
    "ManoramaMAX",
    "Crunchyroll",
    "aha",
    "MUBI",
    "ShemarooMe",
    "Hungama Play",
    "Google Play Movies",
}

MULTI_LABEL_COLS = (
    "genres",
    "keywords",
    "mood",
    "themes",
    "watch_with",
    "content_notes",
    "streaming_in",
)

INT_COLS = ("release_year", "seasons", "episodes", "vote_count")
FLOAT_COLS = ("runtime_min", "binge_hours", "rating", "popularity")
BOOL_COLS = ("free_to_watch", "has_plot")
DATE_COLS = ("data_as_of", "as_of")

PLACEHOLDER_OVERVIEW_MARKER = "no one has entered a biography for him"


def _clean_str(value: Any) -> str | None:
    """Return trimmed non-empty string, or None when blank/null."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _clean_int(value: Any) -> int | None:
    """Convert numeric cell to int, preserving None."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return int(round(float(value)))


def _clean_float(value: Any) -> float | None:
    """Convert numeric cell to float, preserving None."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return float(value)


def _clean_bool(value: Any) -> bool:
    """Convert Excel boolean/string cell to Python bool."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    raise ValueError(f"Unexpected boolean value: {value!r}")


def _clean_date_str(value: Any) -> str | None:
    """Normalize date/datetime/string cell to ISO YYYY-MM-DD."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return _clean_str(value)


def _split_tokens(value: Any) -> list[str]:
    """Parse comma-separated values into deduplicated, order-preserving tokens."""
    text = _clean_str(value)
    if not text:
        return []
    seen: set[str] = set()
    tokens: list[str] = []
    for part in text.split(","):
        token = part.strip()
        if token and token not in seen:
            seen.add(token)
            tokens.append(token)
    return tokens


def normalize_certification(value: Any) -> str:
    """Normalize India certificate; map empty/missing strictly to 'Unknown'."""
    text = _clean_str(value)
    if not text:
        return "Unknown"
    if text == "U/A":
        return "UA"
    return text


def _read_sheet_dicts(workbook: openpyxl.Workbook, sheet_name: str) -> list[dict[str, Any]]:
    """Read an Excel worksheet into a list of raw row dictionaries."""
    if sheet_name not in workbook.sheetnames:
        raise ValueError(f"Missing expected worksheet: {sheet_name}")
    ws = workbook[sheet_name]
    rows_iter = ws.iter_rows(values_only=True)
    headers = [str(h).strip() for h in next(rows_iter)]
    records: list[dict[str, Any]] = []
    for row in rows_iter:
        if all(cell is None or (isinstance(cell, str) and not cell.strip()) for cell in row):
            continue
        records.append(dict(zip(headers, row)))
    return records


def clean_where_to_watch(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Clean and validate all rows from the 'Where to watch' sheet."""
    cleaned: list[dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=2):
        title_id = _clean_str(row.get("title_id"))
        platform = _clean_str(row.get("platform"))
        platform_group = _clean_str(row.get("platform_group"))
        access_type = _clean_str(row.get("access_type"))
        region = _clean_str(row.get("region"))
        as_of = _clean_date_str(row.get("as_of"))

        if not title_id or not platform or not platform_group or not access_type:
            raise ValueError(f"Incomplete Where to watch row {idx}: {row}")
        if region != "IN":
            raise ValueError(f"Unexpected region {region!r} on row {idx}")
        if platform_group not in EXPECTED_PLATFORM_GROUPS:
            raise ValueError(f"Unexpected platform_group {platform_group!r} on row {idx}")

        cleaned.append(
            {
                "title_id": title_id,
                "title": _clean_str(row.get("title")),
                "platform": platform,
                "platform_group": platform_group,
                "access_type": access_type,
                "region": region,
                "as_of": as_of,
            }
        )
    return cleaned


def _group_watch_options(wtw_rows: list[dict[str, Any]]) -> dict[str, list[dict[str, str]]]:
    """Group deduplicated platform_group watch options by title_id."""
    grouped: dict[str, list[dict[str, str]]] = {}
    seen_keys: dict[str, set[tuple[str, str, str | None]]] = {}
    for row in wtw_rows:
        tid = row["title_id"]
        key = (row["platform_group"], row["access_type"], row["as_of"])
        if tid not in grouped:
            grouped[tid] = []
            seen_keys[tid] = set()
        if key not in seen_keys[tid]:
            seen_keys[tid].add(key)
            grouped[tid].append(
                {
                    "platform_group": row["platform_group"],
                    "access_type": row["access_type"],
                    "region": row["region"],
                    "as_of": row["as_of"] or "",
                }
            )
    return grouped


def clean_titles(
    raw_rows: list[dict[str, Any]],
    watch_by_title: dict[str, list[dict[str, str]]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Clean, normalize, and enrich all rows from the 'Titles' sheet."""
    cleaned: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    cert_normalized_count = 0
    cert_unknown_count = 0
    placeholder_overview_ids: list[str] = []

    for idx, row in enumerate(raw_rows, start=2):
        title_id = _clean_str(row.get("title_id"))
        if not title_id:
            raise ValueError(f"Missing title_id on Titles row {idx}")
        if title_id in seen_ids:
            raise ValueError(f"Duplicate title_id {title_id!r} on Titles row {idx}")
        seen_ids.add(title_id)

        raw_cert = row.get("certification_in")
        norm_cert = normalize_certification(raw_cert)
        if norm_cert == "Unknown":
            cert_unknown_count += 1
        elif _clean_str(raw_cert) != raw_cert or raw_cert == "U/A":
            cert_normalized_count += 1

        record: dict[str, Any] = {
            "title_id": title_id,
            "type": _clean_str(row.get("type")),
            "title": _clean_str(row.get("title")),
            "original_title": _clean_str(row.get("original_title")),
            "language": _clean_str(row.get("language")),
            "industry": _clean_str(row.get("industry")),
            "origin_country": _clean_str(row.get("origin_country")),
            "era": _clean_str(row.get("era")),
            "length_bucket": _clean_str(row.get("length_bucket")),
            "status": _clean_str(row.get("status")),
            "certification_in": norm_cert,
            "intensity": _clean_str(row.get("intensity")),
            "hook": _clean_str(row.get("hook")),
            "overview": _clean_str(row.get("overview")),
            "director_or_creator": _clean_str(row.get("director_or_creator")),
            "top_cast": _clean_str(row.get("top_cast")),
            "watch_page_url": _clean_str(row.get("watch_page_url")),
            "poster_url": _clean_str(row.get("poster_url")),
            "tmdb_url": _clean_str(row.get("tmdb_url")),
            "imdb_url": _clean_str(row.get("imdb_url")),
            "search_text": _clean_str(row.get("search_text")),
            "data_as_of": _clean_date_str(row.get("data_as_of")),
        }

        for col in INT_COLS:
            record[col] = _clean_int(row.get(col))
        for col in FLOAT_COLS:
            record[col] = _clean_float(row.get(col))
        for col in BOOL_COLS:
            record[col] = _clean_bool(row.get(col))
        for col in MULTI_LABEL_COLS:
            record[col] = _split_tokens(row.get(col))

        if not record["has_plot"] or not record["search_text"]:
            raise ValueError(f"Title {title_id} missing plot or search_text")

        overview_lower = (record["overview"] or "").lower()
        has_placeholder = PLACEHOLDER_OVERVIEW_MARKER in overview_lower
        if has_placeholder:
            placeholder_overview_ids.append(title_id)
        record["has_placeholder_overview"] = has_placeholder

        watch_options = watch_by_title.get(title_id, [])
        if not watch_options:
            raise ValueError(f"Title {title_id} has no Where to watch rows")

        record["watch_options"] = watch_options
        record["platform_groups"] = sorted({w["platform_group"] for w in watch_options})
        record["access_types"] = sorted({w["access_type"] for w in watch_options})
        record["free_platform_groups"] = sorted(
            {w["platform_group"] for w in watch_options if w["access_type"] in {"Free", "Free with ads"}}
        )

        # Verify free_to_watch matches Where to watch access types
        expected_free = bool(record["free_platform_groups"])
        if record["free_to_watch"] != expected_free:
            raise ValueError(
                f"free_to_watch mismatch for {title_id}: {record['free_to_watch']} vs {expected_free}"
            )

        cleaned.append(record)

    stats = {
        "cert_unknown_count": cert_unknown_count,
        "cert_normalized_count": cert_normalized_count,
        "placeholder_overview_ids": placeholder_overview_ids,
    }
    return cleaned, stats


def clean_generic_sheet(raw_rows: list[dict[str, Any]]) -> list[dict[str, str | None]]:
    """Trim string values across metadata sheets (Data dictionary, Sources and credits)."""
    return [{k: _clean_str(v) for k, v in row.items()} for row in raw_rows]


def run_load_and_clean(
    xlsx_path: Path = DEFAULT_XLSX_PATH,
    output_dir: Path = DEFAULT_PROCESSED_DIR,
) -> dict[str, Any]:
    """Load all 4 sheets from xlsx_path, clean per Data dictionary, and write to output_dir."""
    if not xlsx_path.is_file():
        raise FileNotFoundError(f"Dataset not found: {xlsx_path}")

    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        raw_titles = _read_sheet_dicts(wb, "Titles")
        raw_wtw = _read_sheet_dicts(wb, "Where to watch")
        raw_dict = _read_sheet_dicts(wb, "Data dictionary")
        raw_credits = _read_sheet_dicts(wb, "Sources and credits")
    finally:
        wb.close()

    cleaned_wtw = clean_where_to_watch(raw_wtw)
    watch_by_title = _group_watch_options(cleaned_wtw)
    cleaned_titles, title_stats = clean_titles(raw_titles, watch_by_title)
    cleaned_dict = clean_generic_sheet(raw_dict)
    cleaned_credits = clean_generic_sheet(raw_credits)

    # Validate every Where to watch title_id exists in Titles
    title_ids = {t["title_id"] for t in cleaned_titles}
    orphan_wtw = {w["title_id"] for w in cleaned_wtw} - title_ids
    if orphan_wtw:
        raise ValueError(f"Orphan Where to watch title_ids: {sorted(orphan_wtw)[:5]}")

    # Validate Data dictionary covers all raw Titles and Where to watch columns
    dict_cols_by_sheet: dict[str, set[str]] = {}
    for entry in cleaned_dict:
        sheet = entry.get("sheet") or ""
        col = entry.get("column") or ""
        dict_cols_by_sheet.setdefault(sheet, set()).add(col)

    missing_title_docs = set(raw_titles[0].keys()) - dict_cols_by_sheet.get("Titles", set())
    missing_wtw_docs = set(raw_wtw[0].keys()) - dict_cols_by_sheet.get("Where to watch", set())

    report = {
        "source_file": str(xlsx_path),
        "row_counts": {
            "Titles": len(cleaned_titles),
            "Where to watch": len(cleaned_wtw),
            "Data dictionary": len(cleaned_dict),
            "Sources and credits": len(cleaned_credits),
        },
        "title_type_counts": dict(Counter(t["type"] for t in cleaned_titles)),
        "language_counts": dict(Counter(t["language"] for t in cleaned_titles)),
        "certification_counts": dict(Counter(t["certification_in"] for t in cleaned_titles)),
        "access_type_counts": dict(Counter(w["access_type"] for w in cleaned_wtw)),
        "platform_group_count": len({w["platform_group"] for w in cleaned_wtw}),
        "null_counts_titles": {
            field: sum(1 for t in cleaned_titles if t[field] is None)
            for field in ("runtime_min", "length_bucket", "seasons", "episodes", "binge_hours", "rating", "poster_url", "imdb_url", "director_or_creator", "top_cast")
        },
        "cert_unknown_count": title_stats["cert_unknown_count"],
        "cert_normalized_count": title_stats["cert_normalized_count"],
        "placeholder_overview_ids": title_stats["placeholder_overview_ids"],
        "undocumented_columns": {
            "Titles": sorted(missing_title_docs),
            "Where to watch": sorted(missing_wtw_docs),
        },
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts = {
        "titles.json": cleaned_titles,
        "where_to_watch.json": cleaned_wtw,
        "data_dictionary.json": cleaned_dict,
        "sources_and_credits.json": cleaned_credits,
        "cleaning_report.json": report,
    }
    for filename, payload in artifacts.items():
        (output_dir / filename).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return report
