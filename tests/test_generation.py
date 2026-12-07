"""Phase 5 tests: Groq config, system prompt, deterministic hydration, and fallback."""

import json
from types import SimpleNamespace

from src.rag.generator import (
    GROQ_MODEL,
    MAX_TOKENS,
    SYSTEM_PROMPT,
    TEMPERATURE,
    generate_recommendations,
)


class _FakeCompletions:
    def __init__(self, payload: str) -> None:
        self._payload = payload
        self.last_kwargs: dict = {}

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self._payload))]
        )


class _FakeGroqClient:
    def __init__(self, payload: str) -> None:
        self.chat = SimpleNamespace(completions=_FakeCompletions(payload))


def _sample_retrieval() -> dict:
    return {
        "status": "ok",
        "picks": [
            {
                "title_id": "m_1726",
                "similarity": 0.72,
                "score": 0.78,
                "title": {
                    "title_id": "m_1726",
                    "title": "Iron Man",
                    "type": "Movie",
                    "release_year": 2008,
                    "language": "English",
                    "runtime_min": 126.0,
                    "seasons": None,
                    "rating": 7.7,
                    "certification_in": "UA",
                    "mood": ["Epic"],
                    "themes": ["Superheroes"],
                    "genres": ["Action", "Science Fiction"],
                    "watch_with": ["Family", "Friends"],
                    "hook": "Heroes aren't born. They're built.",
                    "overview": "Tony Stark creates a weaponized suit of armor.",
                    "watch_options": [
                        {
                            "platform_group": "JioHotstar",
                            "access_type": "Subscription",
                            "region": "IN",
                            "as_of": "2026-11-21",
                        }
                    ],
                    "tmdb_url": "https://www.themoviedb.org/movie/1726",
                },
            }
        ],
    }


def test_groq_model_and_system_prompt_constraints() -> None:
    assert GROQ_MODEL == "openai/gpt-oss-20b"
    assert TEMPERATURE == 0.2
    assert MAX_TOKENS == 500
    assert "retrieved_titles" in SYSTEM_PROMPT
    assert "NO SPOILERS" in SYSTEM_PROMPT


def test_generate_with_mocked_groq_hydrates_deterministically() -> None:
    fake_json = json.dumps(
        {
            "intro": "Here is a great superhero pick for you.",
            "reasons": {"m_1726": "Epic superhero origin with action and sci-fi flair."},
        }
    )
    fake_client = _FakeGroqClient(fake_json)
    res = generate_recommendations("epic superhero movie", _sample_retrieval(), client=fake_client)

    assert res["status"] == "ok"
    assert res["model_used"] == "openai/gpt-oss-20b"
    assert fake_client.chat.completions.last_kwargs["temperature"] == 0.2
    assert fake_client.chat.completions.last_kwargs["max_tokens"] == 500
    assert len(res["cards"]) == 1
    card = res["cards"][0]
    assert card["title"] == "Iron Man"
    assert card["rating"] == 7.7
    assert card["why_it_matches"] == "Epic superhero origin with action and sci-fi flair."
    assert card["watch_options"][0]["platform_group"] == "JioHotstar"


def test_generate_no_match_returns_relaxation_suggestions() -> None:
    no_match = {
        "status": "no_match",
        "message": "Nothing in the 3,000-title dataset matches all of those filters.",
        "relaxation_suggestions": ["Relax free_to_watch (3 match(es) found)"],
        "picks": [],
    }
    res = generate_recommendations("impossible query", no_match)
    assert res["status"] == "no_match"
    assert res["cards"] == []
    assert "Relax free_to_watch" in res["relaxation_suggestions"][0]
