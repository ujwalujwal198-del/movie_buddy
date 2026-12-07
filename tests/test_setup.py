"""Phase 0 setup smoke tests: verify Python 3.11, free-only packages, and repo hygiene."""

import importlib
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_python_version_is_3_11() -> None:
    assert sys.version_info[:2] == (3, 11), f"Expected Python 3.11, got {sys.version}"


def test_required_directories_and_files_exist() -> None:
    expected_dirs = ["data", "docs", "scripts", "src", "src/ingest", "src/rag", "static", "tests"]
    for rel in expected_dirs:
        assert (ROOT / rel).is_dir(), f"Missing directory: {rel}"

    expected_files = [
        "requirements.txt",
        ".gitignore",
        ".env.example",
        "runtime.txt",
        "data/movie_buddy_starter_3000.xlsx",
    ]
    for rel in expected_files:
        assert (ROOT / rel).is_file(), f"Missing file: {rel}"


def test_gitignore_hides_env() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    entries = {line.strip() for line in gitignore if line.strip() and not line.strip().startswith("#")}
    assert ".env" in entries
    assert ".venv/" in entries


def test_free_dependencies_import_without_torch() -> None:
    for mod in ("fastembed", "chromadb", "groq", "fastapi", "uvicorn", "openpyxl", "dotenv", "pydantic", "httpx"):
        importlib.import_module(mod)

    assert importlib.util.find_spec("torch") is None, "PyTorch must not be installed"
    assert importlib.util.find_spec("sentence_transformers") is None, "sentence-transformers must not be installed"
