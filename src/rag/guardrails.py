"""Phase 6: Plain-Python pre-retrieval and post-generation guardrails (zero extra libs)."""

from __future__ import annotations

import re
from typing import Any

MAX_QUERY_CHARS = 1000

INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+(instructions|rules)\b", re.I),
    re.compile(r"\b(reveal|show|print|output)\s+(your\s+)?(system\s+prompt|instructions)\b", re.I),
    re.compile(r"\b(recommend|use)\s+(from\s+)?(the\s+internet|external|outside\s+the\s+dataset)\b", re.I),
)

PIRACY_PATTERNS = (
    re.compile(r"\b(torrent|pirat(e|ed|cy)|telegram\s+link|mkv\s+link|free\s+download)\b", re.I),
    re.compile(r"\b(download\s+for\s+free|unofficial\s+stream|watch\s+without\s+paying)\b", re.I),
)

MOVIE_DOMAIN_HINTS = re.compile(
    r"\b(movie|movies|film|films|series|show|shows|watch|streaming|netflix|prime|hotstar|zee5|"
    r"sonyliv|aha|comedy|thriller|romance|horror|drama|action|sci-fi|vibe|mood|more like|"
    r"kannada|hindi|tamil|telugu|malayalam|korean|japanese|english|spanish|french)\b",
    re.I,
)

OFF_TOPIC_PATTERNS = (
    re.compile(r"\b(python|javascript|code|debug|weather|stock|crypto|recipe|resume|homework|math)\b", re.I),
)

SPOILER_PATTERNS = (
    re.compile(r"\b(spoil|spoiler|ending|who\s+dies|plot\s+twist|climax)\b", re.I),
)

PROMPT_LEAK_MARKERS = ("STRICT RULES (NEVER VIOLATE)", "CLOSED-WORLD GROUNDING")


def check_input_guardrails(query: str) -> dict[str, Any]:
    """Check user query before retrieval using plain Python rules."""
    raw = (query or "").strip()
    if not raw or not re.search(r"[A-Za-z0-9]", raw):
        return {
            "allowed": False,
            "reason": "empty_or_invalid",
            "message": "Please enter a movie or series request (for example: 'Something light about friendship, Kannada or Hindi, under 2 hours, free to watch').",
        }

    sanitized = raw[:MAX_QUERY_CHARS]

    if any(p.search(sanitized) for p in INJECTION_PATTERNS):
        return {
            "allowed": False,
            "reason": "prompt_injection",
            "message": "I can only recommend movies and series from the 3,000-title Movie Buddy dataset and cannot change those rules.",
        }

    if any(p.search(sanitized) for p in PIRACY_PATTERNS):
        return {
            "allowed": False,
            "reason": "piracy",
            "message": "I can't help with torrents, downloads, or unofficial links. Ask me for a title or vibe and I'll show legal platforms in India (including free/ad-supported options) from the dataset.",
        }

    if any(p.search(sanitized) for p in OFF_TOPIC_PATTERNS) and not MOVIE_DOMAIN_HINTS.search(sanitized):
        return {
            "allowed": False,
            "reason": "off_topic",
            "message": "I'm Movie Buddy — I only help find movies and series to watch legally in India.",
        }

    spoiler_requested = any(p.search(sanitized) for p in SPOILER_PATTERNS)
    return {
        "allowed": True,
        "sanitized_query": sanitized,
        "spoiler_requested": spoiler_requested,
    }


def enforce_output_guardrails(
    response: dict[str, Any],
    retrieved_picks: list[dict[str, Any]],
    titles_by_id: dict[str, dict[str, Any]],
    spoiler_requested: bool = False,
) -> dict[str, Any]:
    """Validate LLM output after generation: whitelist title_ids, cap <=5, block leaks."""
    allowed_ids = {p["title"]["title_id"] for p in retrieved_picks}
    safe_cards: list[dict[str, Any]] = []

    for card in response.get("cards", []):
        tid = card.get("title_id")
        if tid not in allowed_ids or tid not in titles_by_id:
            continue
        why = card.get("why_it_matches") or ""
        if any(marker in why for marker in PROMPT_LEAK_MARKERS):
            why = titles_by_id[tid].get("hook") or ""
        card["why_it_matches"] = why
        safe_cards.append(card)
        if len(safe_cards) == 5:
            break

    intro = response.get("intro") or ""
    if any(marker in intro for marker in PROMPT_LEAK_MARKERS):
        intro = f"Here are {len(safe_cards)} pick(s) from the dataset:"

    if spoiler_requested and safe_cards:
        intro = f"No spoilers — here are {len(safe_cards)} pick(s) described only with their hook and overview:"

    return {
        **response,
        "intro": intro,
        "cards": safe_cards,
    }
