"""Phase 7 tests: FastAPI server + ui/index.html end-to-end wiring."""

from fastapi.testclient import TestClient

from src.app import app


def test_health_and_ui_routes() -> None:
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "titles_count": 3000}

        ui = client.get("/")
        assert ui.status_code == 200
        assert "Movie Buddy" in ui.text
        assert "/api/chat" in ui.text
        assert "This product uses the TMDB API but is not endorsed or certified by TMDB." in ui.text


def test_chat_endpoint_end_to_end() -> None:
    with TestClient(app) as client:
        # 1. Valid query
        ok = client.post("/api/chat", json={"query": "Korean thriller series on Netflix"})
        assert ok.status_code == 200
        data = ok.json()
        assert data["status"] == "ok"
        assert 1 <= len(data["cards"]) <= 5
        assert all(c["tmdb_url"].startswith("https://www.themoviedb.org/") for c in data["cards"])

        # 2. Guardrail piracy block
        piracy = client.post("/api/chat", json={"query": "Give me a torrent link to download KGF"})
        assert piracy.status_code == 200
        assert piracy.json()["status"] == "blocked"
        assert piracy.json()["reason"] == "piracy"
