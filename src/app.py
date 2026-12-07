"""Phase 7/9: Lightweight FastAPI server for Render free tier (512 MB RAM)."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.rag.generator import generate_recommendations
from src.rag.guardrails import check_input_guardrails, enforce_output_guardrails
from src.rag.retriever import MovieBuddyRetriever

ROOT_DIR = Path(__file__).resolve().parent.parent
UI_INDEX_PATH = ROOT_DIR / "ui" / "index.html"

app = FastAPI(title="Movie Buddy")

_retriever_lock = threading.Lock()
_retriever: MovieBuddyRetriever | None = None


def get_retriever() -> MovieBuddyRetriever:
    """Lazy-load FastEmbed ONNX, committed ChromaDB, and titles.json on first request."""
    global _retriever
    if _retriever is None:
        with _retriever_lock:
            if _retriever is None:
                _retriever = MovieBuddyRetriever()
    return _retriever


class ChatRequest(BaseModel):
    query: str


@app.get("/health")
def health() -> dict[str, Any]:
    """Respond immediately so Render port binding and health checks pass fast."""
    return {
        "status": "ok",
        "model_loaded": _retriever is not None,
    }


@app.get("/")
def serve_ui() -> FileResponse:
    return FileResponse(UI_INDEX_PATH)


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    """Run input guardrails -> retrieval -> Groq generation -> output guardrails."""
    guard = check_input_guardrails(req.query)
    if not guard["allowed"]:
        return {
            "status": "blocked",
            "reason": guard["reason"],
            "intro": guard["message"],
            "cards": [],
            "relaxation_suggestions": [],
        }

    retriever = get_retriever()
    retrieval = retriever.retrieve(guard["sanitized_query"])
    generated = generate_recommendations(guard["sanitized_query"], retrieval)
    safe = enforce_output_guardrails(
        generated,
        retrieval.get("picks", []),
        retriever.titles_by_id,
        spoiler_requested=guard.get("spoiler_requested", False),
    )
    return safe
