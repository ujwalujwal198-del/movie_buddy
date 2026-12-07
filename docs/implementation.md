# Movie Buddy — Implementation Plan (Phases 0–9)

> **Source Documents:** [problemStatement.md](./problemStatement.md) · [architecture.md](./architecture.md)  
> **Definition of Done:** All **20 test questions pass**, the app is **live on a public Render link**, and warm responses arrive in **under 5 seconds**.

---

## Free-Tier Constraints & Limits Reference

Every phase below must respect these hard constraints:

| Component | Allowed Choice | Hard Limit / Rule |
| :--- | :--- | :--- |
| **Language & Runtime** | **Python 3.11** | Pin `3.11` locally and on Render |
| **Embeddings** | **FastEmbed** (`BAAI/bge-small-en-v1.5`, ONNX, MIT) | **No PyTorch, no `sentence-transformers`** |
| **Vector Store** | **ChromaDB** (local & persistent) | Local disk persistence (`data/chroma/`), no paid hosted vector DB |
| **LLM** | **Groq free tier** | `GROQ_API_KEY` in `.env` (never committed); keep prompts compact to stay within free-tier RPM/TPM limits |
| **Data Source** | [movie_buddy_starter_3000.xlsx](../data/movie_buddy_starter_3000.xlsx) | Sole data source (`3,000` titles, `8,886` India watch rows as of `2026-11-21`). **No scraping, no external APIs** |
| **Hosting** | **Render free web service** | **512 MB RAM ceiling**, single worker process, `< 5s` warm latency |
| **Product Scope** | Stateless chat discovery | **No user accounts, no logins, no watch history, no paid tools** |

---

## Phase 0: Setup

- **Goal:** Establish a clean, reproducible Python 3.11 workspace using strictly free tools, free-tier libraries, and secure environment-variable handling.
- **Tasks:**
  1. Create a Python **3.11** virtual environment (`.venv`) and pin the Python version (`runtime.txt` / `.python-version` for Render).
  2. Create `requirements.txt` with lightweight free dependencies only (e.g., `fastapi`, `uvicorn[standard]`, `chromadb`, `fastembed`, `groq`, `openpyxl`, `python-dotenv`, `pydantic`, `pytest`, `httpx`). Explicitly confirm `torch` and `sentence-transformers` are **not** in the dependency tree.
  3. Create `.env.example` documenting `GROQ_API_KEY` and create a local `.env` (never committed).
  4. Configure `.gitignore` to exclude `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, and local temporary files.
  5. Scaffold the repository layout (`src/`, `scripts/`, `tests/`, `static/`, `data/`, `docs/`).
- **Exit Criteria:**
  - `pip install -r requirements.txt` succeeds in Python 3.11 with zero PyTorch or paid-SDK dependencies.
  - `git status` confirms `.env` is ignored.
  - Smoke imports for `fastembed`, `chromadb`, `groq`, `fastapi`, and `openpyxl` succeed.

---

## Phase 1: Load and Clean the Data

- **Goal:** Load and normalize all `3,000` titles and `8,886` India streaming availability rows from [movie_buddy_starter_3000.xlsx](../data/movie_buddy_starter_3000.xlsx) into a validated, deterministic local lookup artifact.
- **Tasks:**
  1. Write an offline data-loading module (`src/ingest/load_clean.py`) reading `Titles` (`3,000` rows, `39` columns) and `Where to watch` (`8,886` rows, `7` columns) via `openpyxl`.
  2. Validate structural invariants: `3,000` unique `title_id`s (`2,477` Movies `m_*`, `523` Series `tv_*`), `has_plot == True` and non-empty `search_text` on all rows, and `region == "IN"` on all `Where to watch` rows.
  3. Normalize `certification_in`:
     - Trim whitespace and unify minor formatting variants (`"UA "` -> `"UA"`, `"U/A"` -> `"UA"`).
     - Map all `1,226` empty values to **`"Unknown"`** — never treat empty as safe (`U`) or unsafe (`A`).
  4. Handle missing fields safely without fabricating values:
     - Keep `None` for empty `runtime_min` / `length_bucket` (`285` rows), empty `binge_hours` (`272` series + all movies), empty `rating` (`14` rows), `poster_url` (`4`), `imdb_url` (`5`), `director_or_creator` (`92`), and `top_cast` (`15`).
     - Detect/flag the `2` placeholder `overview` rows (*"No one has entered a biography for him."*) during quality logging.
  5. Parse comma-separated multi-label fields (`genres`, `mood`, `themes`, `watch_with`, `content_notes`, `streaming_in`) into trimmed lists/sets for exact filtering.
  6. Join `Where to watch` onto each `title_id` using **`platform_group`** (`22` clean groups, never raw `53` `platform` strings), preserving `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`) and `as_of` (`2026-11-21`).
  7. Save the cleaned dataset as a fast-loading local artifact (`data/processed_titles.json` or SQLite).
- **Exit Criteria:**
  - `data/processed_titles.json` (or SQLite) contains exactly `3,000` normalized titles and all `8,886` joined watch options.
  - Zero empty `certification_in` values remain (all mapped to `"Unknown"`).
  - Every `Where to watch` entry uses a valid `platform_group` from the 22 clean groups and retains `access_type` and `as_of`.
  - Unit tests verify row counts, certificate normalization, and null preservation.

---

## Phase 2: Chunking

- **Goal:** Convert each cleaned title record into an **Enriched `1 Title = 1 Entity Chunk` (3-Part Split)** separating enriched semantic text, lean ChromaDB scalar metadata, and external card/multi-label lookup data.
- **Tasks:**
  1. Implement **Enriched `1 Title = 1 Entity Chunk`** (`src/ingest/chunker.py`)—do not split titles across multiple chunks (raw `search_text` is `10–184` words, avg `65.3` words, well under `BAAI/bge-small-en-v1.5`'s `512`-token window).
  2. Build each chunk's **embedding text (`document`)**:
     - Start from `search_text` and strip the placeholder sentence (*"No one has entered a biography for him."*) on flagged rows (`m_256024`, `m_256027`).
     - Append semantic vibe & credit lines when present: `Mood`, `Themes`, `Intensity`, `Best watched with`, `Director/Creator`, and `Cast`.
     - **Exclude** hard constraint fields (`platform_groups`, `free_to_watch`, `certification_in`, `runtime_min`) from embedding text so negations (e.g., *"not on Netflix"*) do not cause false semantic hits.
  3. Build **ChromaDB scalar metadata (`metadata`)** containing only Chroma-compatible primitives (`str`, `int`, `float`, `bool`, omitting `None` keys):
     - `title_id`, `type`, `language`, `industry`, `era`, `release_year`, `runtime_min`, `length_bucket`, `seasons`, `episodes`, `binge_hours`, `certification_in`, `intensity`, `free_to_watch`, `rating`, `vote_count`, `popularity`.
  4. Keep multi-label filter lists (`genres`, `mood`, `themes`, `watch_with`, `content_notes`, `platform_groups`, `access_types`) and heavy display/card payloads (`hook`, `overview`, `poster_url`, `tmdb_url`, `imdb_url`, `watch_page_url`, `watch_options[]`) in `data/processed/titles.json` keyed by `title_id` to keep ChromaDB lean within Render's `512 MB RAM` limit.
  5. Save all `3,000` chunk records to `data/processed/chunks.json` (and stats to `data/processed/chunking_report.json`).
- **Exit Criteria:**
  - `data/processed/chunks.json` contains `3,000` chunks with 1:1 `title_id` mapping.
  - Every chunk `document` is non-empty, strips placeholder bio text, includes vibe/credit enrichment, and stays within the `512`-token limit of `BAAI/bge-small-en-v1.5`.
  - Every chunk `metadata` dictionary contains only non-null ChromaDB primitives (`str`, `int`, `float`, `bool`).

---

## Phase 3: Embeddings and Vector Database

- **Goal:** Compute embeddings locally on CPU using `FastEmbed` ONNX (`BAAI/bge-small-en-v1.5`, no PyTorch, no API key) and persist all `3,000` chunk vectors and scalar metadata into a local `ChromaDB` database at `data/chroma/`.
- **Tasks:**
  1. Implement the vector indexing module (`src/ingest/embed_index.py`) and idempotent offline build script (`scripts/build_index.py`) reading `data/processed/chunks.json`.
  2. Initialize `fastembed.TextEmbedding(model_name="BAAI/bge-small-en-v1.5")` (384-dim ONNX CPU model, MIT license, zero PyTorch, no API key).
  3. Batch-embed all `3,000` enriched chunk documents and upsert them (`ids`, `embeddings`, `documents`, `metadatas`) into a local persistent `ChromaDB` collection (`movie_buddy_titles`, `hnsw:space = cosine`) saved inside `data/chroma/`.
  4. Verify disk footprint, embedding dimensionality (`384`), persistence across fresh Python process restarts, and semantic query output (e.g., searching a family thriller).
- **Exit Criteria:**
  - `data/chroma/` persists locally inside `data/` and reports `collection.count() == 3000` upon reload in a new process.
  - Re-running `scripts/build_index.py` is idempotent (no duplicate IDs).
  - Semantic test queries (e.g., `"family thriller"`) return relevant top matches with verified metadata and zero PyTorch installed.

---

## Phase 4: Retrieval

- **Goal:** Build a fast, **no-LLM** deterministic two-stage hybrid retrieval engine (`< 300 ms` warm) using `data/chroma/` + `data/processed/titles.json`, supporting metadata filters (facts, `free_to_watch`, `runtime_min`), `"more like <title>"`, and zero-match filter relaxation.
- **Tasks:**
  1. Implement **Deterministic Query Understanding** (`src/rag/query_parser.py`) using regex, keyword rules, and synonym maps (no LLM):
     - **Facts:** `type` (`Movie`/`Series`), `language`/`industry` (e.g. *Sandalwood* -> `Kannada`, *Bollywood* -> `Hindi`), `era`/`release_year`, `platform_group` (*Prime* -> `Amazon Prime Video`, *Hotstar* -> `JioHotstar`), `certification_in` (`family_safe` excludes `Unknown`, `A`, `U/A 16+`), `intensity`, `watch_with`, `avoid_content` (`content_notes` stripped from semantic query).
     - **Free & Runtime:** `free_to_watch` (`"free"` / `"free to watch"` -> `True`), `runtime_min` (`"under 2 hours"` -> `runtime_min <= 120`, excluding `None`).
     - **Intent:** `vibe_query` and optional `seed_title` (`"more like <title>"`).
  2. Implement **`"more like <title>"` retrieval**:
     - Match `seed_title` against `data/processed/titles.json` (`title` / `original_title`).
     - If found: retrieve nearest neighbors using its stored embedding/document, exclude the seed `title_id`, and apply any remaining filters.
     - If not found in the dataset: return a clear notice that the seed title is not in the dataset (never invent it) and offer vibe-based picks from the dataset.
  3. Implement **Two-Stage Hybrid Search** (`src/rag/retriever.py`):
     - **Stage 1 (ChromaDB `where` pre-filter + semantic search):** Query `movie_buddy_titles` in `data/chroma/` with scalar `where` filters and `n_results=80`.
     - **Stage 2 (Exact post-filtering & ranking):** Filter multi-label fields (`platform_groups`, `watch_with`, `content_notes` exclusions) via `data/processed/titles.json`, rank by similarity + `rating`/`vote_count` (or lower `popularity` for hidden gems), and cap at **up to 5 picks**.
  4. Implement **Zero-Match Filter Relaxation**:
     - When `0` titles match, explicitly state nothing in the dataset matches and probe single-filter relaxations (`free_to_watch`, `platform_groups`, `max_runtime_min`, `era`, `languages`, `family_safe`) to suggest which filter(s) to relax.
- **Exit Criteria:**
  - All filter types, `"more like <title>"`, and zero-match filter relaxation work accurately in unit/integration tests without any LLM calls.
  - Returned picks never exceed `5` and every `title_id` exists in `data/processed/titles.json`.
  - Retrieval latency (embedding + ChromaDB + post-filter) is `< 300 ms` warm.

---

## Phase 5: Generation with Groq

- **Goal:** Use Groq's cloud-hosted free-tier LLM (`openai/gpt-oss-20b`, `temperature=0.2`, `max_tokens=500`, 0 MB local RAM) to generate grounded, spoiler-free `"Why it matches"` explanations and zero-match responses while hydrating all factual metadata deterministically.
- **Tasks:**
  1. Implement Groq client wrapper (`src/rag/generator.py`) reading `GROQ_API_KEY` from `.env` (or Render env vars), configured with `model="openai/gpt-oss-20b"`, `temperature=0.2`, and `max_tokens=500` to stay within Groq free-tier limits, 0 MB local model RAM, and `< 5s` warm latency.
  2. Embed the strict **Movie Buddy System Prompt** enforcing closed-world dataset grounding (`retrieved_titles` only), zero-match honesty, spoiler-free descriptions (`hook` + `overview` only), anti-piracy redirect, domain boundary, and prompt-injection defense.
  3. Pass **only** the `<= 5` retrieved title records (`title_id`, `title`, `type`, `release_year`, `language`, `mood`, `themes`, `genres`, `hook`, `overview`) into the generation prompt to produce a 1–2 sentence `"Why it matches"` per pick (JSON output).
  4. **Deterministic Card Hydration:** Populate `title`, `type`, `release_year`, `language`, `runtime_min` (movies) or `seasons` (series), `rating`, `hook`, India `Where to watch` (`platform_group`, `access_type`, `as_of`), and `tmdb_url` directly from `data/processed/titles.json` — never from LLM output.
  5. Handle zero-match responses cleanly (state nothing in the dataset matches + surface `relaxation_suggestions` from Phase 4) and add graceful fallback for missing API key / Groq `429` rate limits / timeouts.
- **Exit Criteria:**
  - `src/rag/generator.py` uses `openai/gpt-oss-20b` (`temperature=0.2`, `max_tokens=500`) and produces valid, grounded `"Why it matches"` text for up to 5 picks.
  - Zero factual discrepancies between rendered cards and `data/processed/titles.json`.
  - Warm query-to-response latency (Phase 4 + Phase 5) is `< 5 seconds`.

---

## Phase 6: Guardrails

- **Goal:** Enforce closed-world dataset grounding and all safety policies using **plain Python code rules + `SYSTEM_PROMPT`** (zero extra libraries, zero paid services) before retrieval and after LLM generation.
- **Tasks:**
  1. **Pre-Retrieval Input Guardrails** (`src/rag/guardrails.py` — `check_input_guardrails()`):
     - **Input sanity:** Reject empty/whitespace-only queries and truncate oversized inputs (`> 1,000` chars).
     - **Prompt-injection defense:** Detect and block/ignore instructions attempting to override system rules, reveal the system prompt, or force external recommendations.
     - **Anti-piracy:** Detect requests for torrents, downloads, Telegram channels, or free links to paid titles; refuse piracy and redirect to legal Indian platforms (including legal `watch_options` if a dataset title is named).
     - **Domain boundary:** Politely decline clearly off-topic queries (coding, math, weather, general chat) when no movie/series intent is present.
     - **Spoiler notice:** Flag explicit ending/twist requests so output stays strictly `hook` + `overview`.
  2. **Retrieval Guardrails:**
     - Strictly restrict recommendations to the `3,000`-title dataset (never recommend an external famous title).
     - Enforce `certification_in == "Unknown"` safety rule (never treat `Unknown` as child-safe) and `content_notes` exclusions.
  3. **Post-Generation Output Guardrails** (`src/rag/guardrails.py` — `enforce_output_guardrails()`):
     - **Whitelist & cap check:** Verify every `card["title_id"]` exists in both `retrieved_picks` and `data/processed/titles.json`, and cap at `<= 5` cards.
     - **No-spoiler & no-leak check:** Ensure `intro` and `why_it_matches` do not leak system prompt text or spoiler markers, falling back to safe deterministic rationale if needed.
- **Exit Criteria:**
  - Dedicated guardrail tests pass 100%: piracy request refused + legal redirect, off-topic request declined, prompt-injection attempt neutralized, out-of-dataset title never recommended, `Unknown` cert excluded on safe queries, and zero spoilers.

---

## Phase 7: UI

- **Goal:** Connect the Stitch-designed [ui/index.html](../ui/index.html) (without altering its design) to a lightweight FastAPI server (`src/app.py`) running on Render (`< 512 MB` total RAM) and wired end-to-end to Phases 4–6.
- **Tasks:**
  1. Implement FastAPI backend (`src/app.py`) serving [ui/index.html](../ui/index.html) at `GET /`, `GET /health`, and stateless `POST /api/chat`. Load `MovieBuddyRetriever` (`FastEmbed` ONNX + `ChromaDB` + `data/processed/titles.json`) once via FastAPI `lifespan` at startup.
  2. Wire `POST /api/chat` end-to-end through Phase 6 `check_input_guardrails()` -> Phase 4 `MovieBuddyRetriever.retrieve()` -> Phase 5 `generate_recommendations()` -> Phase 6 `enforce_output_guardrails()`.
  3. Update the `<script>` in [ui/index.html](../ui/index.html) (preserving all HTML/CSS/design) so submitting the search form or clicking any of the 4 example prompt chips calls `/api/chat` and renders the live cards, zero-match relaxation suggestions, or guardrail messages, with the mandatory TMDB/JustWatch footer always visible.
- **Exit Criteria:**
  - UI renders cleanly on desktop and mobile viewports with zero console errors.
  - Clicking all 4 example prompts returns properly formatted cards (or valid responses).
  - Every card field and the exact TMDB/JustWatch footer are verified present.

---

## Phase 8: Testing

- **Goal:** Verify functional accuracy, guardrail compliance, warm response latency (`< 5s`), and memory usage (`< 512 MB`) using an automated test suite and the 20-question evaluation benchmark.
- **Tasks:**
  1. Write unit tests (`tests/test_ingestion.py`, `tests/test_retrieval.py`, `tests/test_guardrails.py`) covering data cleaning, cert normalization, `platform_group` joins, filter logic, relaxation, and input/output guardrails.
  2. Create the **20-question end-to-end test suite** (`tests/test_eval_20.py`) covering:
     - Multi-filter natural language queries (language + mood + runtime + `free_to_watch`)
     - Series queries (seasons / episode length / `binge_hours`)
     - Era / release year filters
     - Platform (`platform_group`) & `watch_with` filters
     - Certificate (`U`, `UA`, `A`) & `Unknown` exclusion safety
     - `content_notes` avoidance (e.g., no violence/gore)
     - Vibe & plot matching + `"more like <title>"` (in-dataset and out-of-dataset)
     - Zero-match filter relaxation
     - Guardrails: piracy refusal, off-topic decline, prompt-injection resistance, no spoilers, no external famous titles
  3. Benchmark warm latency across all 20 questions (`< 5.0s` each) and measure process RSS memory (`< 512 MB`).
- **Exit Criteria:**
  - **20/20 test questions pass** all assertions.
  - All unit and guardrail tests pass (`pytest`).
  - Measured warm response time is **`< 5 seconds`** per query and peak local RSS memory is safely below `512 MB`.

---

## Phase 9: Deploy on Render

- **Goal:** Deploy Movie Buddy to a public **Render free web service** (`512 MB RAM`), verify live health, and confirm `< 5s` warm latency in production.
- **Tasks:**
  1. Configure Render deployment files (`render.yaml` or dashboard settings):
     - Runtime: **Python 3.11**
     - Build Command: `pip install -r requirements.txt` (and either commit pre-built `chroma_db/` + `data/processed_titles.json` or run `scripts/build_index.py` during build if size permits—pre-built artifacts avoid build-time spikes).
     - Start Command: `uvicorn src.app:app --host 0.0.0.0 --port $PORT --workers 1` (single worker to stay within `512 MB RAM`).
  2. Set `GROQ_API_KEY` in Render Environment Variables (verify no secrets exist in the git repo).
  3. Deploy to Render free tier, check startup logs for memory/OOM health, and hit `/health` to warm the service.
  4. Run live verification against the public Render URL: test the 4 example prompts, key guardrail queries (piracy, off-topic, prompt injection), card fields, mandatory footer, and measure warm response time (`< 5s`).
- **Exit Criteria:**
  - Public Render URL is live and serving HTTP `200`.
  - No `502`/OOM errors within the `512 MB RAM` limit.
  - Warm responses on the live Render link arrive in **under 5 seconds** and pass functional + guardrail spot checks.
