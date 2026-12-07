"""Phase 4: Deterministic no-LLM query parser for filters, vibes, and 'more like'."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

LANGUAGE_ALIASES: dict[str, str] = {
    "english": "English",
    "hollywood": "English",
    "hindi": "Hindi",
    "bollywood": "Hindi",
    "tamil": "Tamil",
    "kollywood": "Tamil",
    "telugu": "Telugu",
    "tollywood": "Telugu",
    "malayalam": "Malayalam",
    "mollywood": "Malayalam",
    "kannada": "Kannada",
    "sandalwood": "Kannada",
    "korean": "Korean",
    "k-drama": "Korean",
    "kdrama": "Korean",
    "japanese": "Japanese",
    "anime": "Japanese",
    "spanish": "Spanish",
    "french": "French",
}

PLATFORM_ALIASES: dict[str, str] = {
    "netflix": "Netflix",
    "amazon prime video": "Amazon Prime Video",
    "amazon prime": "Amazon Prime Video",
    "prime video": "Amazon Prime Video",
    "jiohotstar": "JioHotstar",
    "hotstar": "JioHotstar",
    "disney+": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "aha": "aha",
    "sun nxt": "Sun NXT",
    "mx player": "MX Player",
    "youtube": "YouTube",
    "apple tv": "Apple TV",
    "mubi": "MUBI",
    "crunchyroll": "Crunchyroll",
    "lionsgate play": "Lionsgate Play",
    "manoramamax": "ManoramaMAX",
    "shemaroome": "ShemarooMe",
    "vi movies and tv": "Vi Movies and TV",
}

AVOID_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(no|without|avoid)\s+(gore|gory)\b", re.I), "Gore"),
    (re.compile(r"\b(no|without|avoid)\s+(violence|violent)\b", re.I), "Violence"),
    (re.compile(r"\b(no|without|avoid)\s+(drugs|drug use)\b", re.I), "Drugs"),
    (re.compile(r"\b(no|without|avoid)\s+(sex|sexual content|nudity)\b", re.I), "Sexual content"),
    (re.compile(r"\b(no|without|avoid)\s+(suicide|self harm|self-harm)\b", re.I), "Suicide or self harm"),
]

MORE_LIKE_RE = re.compile(
    r"(?:more like|similar to|like)\s+[\"']?([A-Za-z0-9][A-Za-z0-9\s:&'\-]{1,50}?)(?:[\"']?(?:\s+(?:but|on|in|under|with|for)\b|[,.?!]|$))",
    re.I,
)


@dataclass
class ParsedQuery:
    raw_query: str
    vibe_query: str
    title_type: str | None = None
    languages: list[str] = field(default_factory=list)
    era: str | None = None
    max_runtime_min: float | None = None
    min_runtime_min: float | None = None
    free_to_watch: bool | None = None
    platform_groups: list[str] = field(default_factory=list)
    intensity: str | None = None
    watch_with: list[str] = field(default_factory=list)
    family_safe: bool = False
    avoid_content: list[str] = field(default_factory=list)
    hidden_gems: bool = False
    seed_title: str | None = None


def parse_query(query: str) -> ParsedQuery:
    """Parse natural-language movie/series query into structured filters + vibe text."""
    text = " ".join(query.strip().split())
    lower = text.lower()
    cleaned_vibe = text

    # Type
    title_type: str | None = None
    if re.search(r"\b(series|tv show|web series|show|k-drama|kdrama|seasons?)\b", lower):
        title_type = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", lower):
        title_type = "Movie"

    # Languages
    languages: list[str] = []
    for alias, canonical in LANGUAGE_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lower) and canonical not in languages:
            languages.append(canonical)

    # Era (only when user asks)
    era: str | None = None
    era_match = re.search(r"\b(19[3-9]0s|20[0-2]0s)\b", lower)
    if era_match:
        era = era_match.group(1)
    elif re.search(r"\b(90s)\b", lower):
        era = "1990s"
    elif re.search(r"\b(80s)\b", lower):
        era = "1980s"

    # Runtime
    max_runtime_min: float | None = None
    min_runtime_min: float | None = None
    hr_under = re.search(r"\b(?:under|less than|below|max)\s+(\d+(?:\.\d+)?)\s*(?:hrs?|hours?)\b", lower)
    min_under = re.search(r"\b(?:under|less than|below|max)\s+(\d+)\s*(?:mins?|minutes?)\b", lower)
    hr_over = re.search(r"\b(?:over|more than|above)\s+(\d+(?:\.\d+)?)\s*(?:hrs?|hours?)\b", lower)
    if hr_under:
        max_runtime_min = float(hr_under.group(1)) * 60.0
    elif min_under:
        max_runtime_min = float(min_under.group(1))
    if hr_over:
        min_runtime_min = float(hr_over.group(1)) * 60.0

    # Free to watch
    free_to_watch: bool | None = None
    if re.search(r"\b(free to watch|free|ad[- ]supported)\b", lower):
        free_to_watch = True

    # Platforms (use platform_group)
    platform_groups: list[str] = []
    for alias, canonical in PLATFORM_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lower) and canonical not in platform_groups:
            platform_groups.append(canonical)

    # Intensity
    intensity: str | None = None
    if re.search(r"\b(light|lighthearted|light-hearted|easy|breezy)\b", lower):
        intensity = "Light"
    elif re.search(r"\b(heavy|intense|dark|gritty)\b", lower):
        intensity = "Heavy"

    # Watch with & family-safe certificate rule
    watch_with: list[str] = []
    family_safe = False
    if re.search(r"\b(family|kids|children|parents|u rated|family-safe)\b", lower):
        watch_with.append("Family")
        family_safe = True
    if re.search(r"\b(friends|buddies)\b", lower):
        watch_with.append("Friends")
    if re.search(r"\b(date|girlfriend|boyfriend|partner)\b", lower):
        watch_with.append("Date")
    if re.search(r"\b(alone|solo)\b", lower):
        watch_with.append("Alone")

    # Content to avoid (strip from vibe_query so embeddings don't match avoided words)
    avoid_content: list[str] = []
    for pattern, label in AVOID_PATTERNS:
        if pattern.search(cleaned_vibe):
            avoid_content.append(label)
            cleaned_vibe = pattern.sub(" ", cleaned_vibe)

    # Hidden gems
    hidden_gems = bool(re.search(r"\b(hidden gem|hidden gems|underrated|lesser known)\b", lower))

    # More like <title>
    seed_title: str | None = None
    ml_match = MORE_LIKE_RE.search(text)
    if ml_match:
        seed_title = ml_match.group(1).strip()

    cleaned_vibe = " ".join(cleaned_vibe.split()).strip() or text
    return ParsedQuery(
        raw_query=text,
        vibe_query=cleaned_vibe,
        title_type=title_type,
        languages=languages,
        era=era,
        max_runtime_min=max_runtime_min,
        min_runtime_min=min_runtime_min,
        free_to_watch=free_to_watch,
        platform_groups=platform_groups,
        intensity=intensity,
        watch_with=watch_with,
        family_safe=family_safe,
        avoid_content=avoid_content,
        hidden_gems=hidden_gems,
        seed_title=seed_title,
    )
