"""Run Phase 2 chunking and print stats plus two sample chunks."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.ingest.chunker import run_chunking
from src.ingest.load_clean import DEFAULT_PROCESSED_DIR


def main() -> None:
    report = run_chunking()
    print("=== CHUNKING REPORT ===")
    print(json.dumps(report, indent=2))

    chunks = json.loads((DEFAULT_PROCESSED_DIR / "chunks.json").read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in chunks}

    # Show 2 diverse sample chunks (1 Movie, 1 Series)
    sample_ids = ["m_1726", "tv_1434"]
    print("\n=== TWO SAMPLE CHUNKS ===")
    for cid in sample_ids:
        print(json.dumps(by_id[cid], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
