"""Phase 7: Lightweight FastAPI server connecting ui/index.html to Phases 4-6."""

from __future__ import annotations

from contextlib import asynccontextmanager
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


class ChatRequest(BaseModel):
    query: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load FastEmbed ONNX, ChromaDB, and titles.json once at startup."""
    app.state.retriever = MovieBuddyRetriever()
    yield


app = FastAPI(title="Movie Buddy", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, Any]:
    retriever: MovieBuddyRetriever = app.state.retriever
    return {"status": "ok", "titles_count": len(retriever.titles_by_id)}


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

    retriever: MovieBuddyRetriever = app.state.retriever
    retrieval = retriever.retrieve(guard["sanitized_query"])
    generated = generate_recommendations(guard["sanitized_query"], retrieval)
    safe = enforce_output_guardrails(
        generated,
        retrieval.get("picks", []),
        retriever.titles_by_id,
        spoiler_requested=guard.get("spoiler_requested", False),
    )
    return safe
