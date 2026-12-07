# Movie Buddy — System Architecture

> **Source of Truth:** [problemStatement.md](./problemStatement.md)  
> **Constraint:** Python 3.11 · 100% Free Tools Only · Render Free Tier (512 MB RAM) · `< 5s` Warm Response

---

## 1. High-Level Architecture Overview

Movie Buddy separates **Offline Ingestion** (run once when the dataset is updated) from **Online Retrieval & Generation** (executed per user chat request). This split keeps runtime memory well below Render's **512 MB RAM** limit and ensures warm query responses return in **under 5 seconds**.

```mermaid
flowchart LR
    subgraph OFFLINE["Offline Ingestion Pipeline (Build / Setup Time)"]
        direction TB
        XLSX["data/movie_buddy_starter_3000.xlsx<br/>Titles (3,000) + Where to watch (8,886)"]
        CLEAN["Phase 1: Load & Clean<br/>Normalize certs, Empty -> Unknown<br/>Join platform_group & as_of"]
        CHUNK["Phase 2: Chunk & Payload Prep<br/>1 Title = 1 Document<br/>search_text + Filter Metadata"]
        EMBED_OFF["Phase 3: FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5<br/>(384-dim, No PyTorch)"]
        XLSX --> CLEAN --> CHUNK --> EMBED_OFF
    end

    subgraph STORE["Local Persistent Artifacts"]
        direction TB
        CHROMA["ChromaDB (Local Persistent)<br/>3,000 Title Vectors + Scalar Metadata"]
        META["Title & Availability Store<br/>Full Card Fields + Where to Watch (IN)"]
    end

    subgraph ONLINE["Online Retrieval & RAG Pipeline (Runtime)"]
        direction TB
        UI["Phase 7: Web UI<br/>Welcome + 4 Prompts + Chat + Cards + Footer"]
        GUARD_IN["Phase 6: Input Guardrails<br/>Anti-Piracy · Off-Topic · Prompt Injection"]
        QPARSE["Phase 4a: Query Understanding<br/>Extract Filters + Vibe / More-Like Title"]
        RETRIEVE["Phase 4b: Hybrid Retrieval<br/>FastEmbed Query + ChromaDB + Relaxation"]
        GEN["Phase 5 & 6: Groq Free Tier + Guardrails<br/>Grounded 'Why it matches' · No Spoilers"]
        HYDRATE["Deterministic Card Hydration<br/>Title, Hook, Rating, Watch Options, TMDB Link"]

        UI --> GUARD_IN --> QPARSE --> RETRIEVE --> GEN --> HYDRATE --> UI
    end

    EMBED_OFF --> CHROMA
    CLEAN --> META
    CHROMA --> RETRIEVE
    META --> RETRIEVE
    META --> HYDRATE
```

### 1.1 End-to-End Flowchart (Offline Ingestion + Online Retrieval & Guardrails)

```mermaid
flowchart TD
    subgraph OFF["Offline Ingestion (Phases 1 to 3)"]
        XLSX["movie_buddy_starter_3000.xlsx<br/>Titles: 3,000 · Where to watch: 8,886"]
        CLEAN["Load & Clean Data<br/>Empty cert -> Unknown · Normalize UA<br/>Join Where to watch by platform_group"]
        CHUNK["Prepare 3,000 Chunks<br/>1 Title = 1 Document (search_text)<br/>+ Filter Metadata + India Watch List"]
        EMBED["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5<br/>(No PyTorch)"]
        STORE["Persist Local Artifacts<br/>ChromaDB (Vectors + Metadata)<br/>+ Title Lookup Store"]

        XLSX --> CLEAN --> CHUNK --> EMBED --> STORE
    end

    subgraph ON["Online Retrieval & Generation (Phases 4 to 7)"]
        USER["User Query in Chat UI<br/>(or 1 of 4 Example Prompts)"]
        PI{"Prompt Injection<br/>or Rule Override?"}
        DOM{"About Movies<br/>or Series?"}
        PIR{"Piracy / Torrent /<br/>Free Paid Link?"}

        REF_OFF["Polite Off-Topic Decline"]
        REF_PIR["Refuse Piracy +<br/>Suggest Legal India Platforms"]

        PARSE["Extract Intent & Filters<br/>language, type, era, length, platform_group,<br/>free_to_watch, cert, intensity, avoid, watch_with"]
        MODE{"More Like<br/>Title Query?"}
        SEED["Look Up Seed Title<br/>in 3,000-Title Dataset"]
        VIBE["Embed Query Vibe<br/>with FastEmbed ONNX"]

        RET["Hybrid Retrieval in ChromaDB<br/>Cosine Similarity + Metadata Filters<br/>(Unknown cert excluded if safe-only)"]
        HIT{"Matches >= 1?"}

        RELAX["Probe Relaxed Filters<br/>Suggest Which Filter to Relax"]
        GROQ["Groq Free-Tier LLM<br/>Generate 'Why it matches'<br/>(Hook + Overview Only, No Spoilers)"]
        CARD["Hydrate Up to 5 Cards<br/>Title, Type, Year, Language, Runtime/Seasons,<br/>Rating, Hook, Watch Options + as_of, TMDB Link<br/>+ Mandatory TMDB/JustWatch Footer"]

        USER --> PI
        PI -->|"Ignore override"| DOM
        DOM -->|"No"| REF_OFF
        DOM -->|"Yes"| PIR
        PIR -->|"Yes"| REF_PIR
        PIR -->|"No"| PARSE --> MODE

        MODE -->|"Yes"| SEED --> RET
        MODE -->|"No"| VIBE --> RET

        RET --> HIT
        HIT -->|"No (0 matches)"| RELAX
        HIT -->|"Yes (1 to 5 picks)"| GROQ --> CARD
    end

    STORE -->|"Load at startup (under 512 MB RAM)"| RET
    STORE -->|"Lookup seed & card fields"| SEED
    STORE -->|"Hydrate verified fields"| CARD
```

---

## 2. Offline Ingestion Pipeline (Phases 1–3)

Offline ingestion transforms [movie_buddy_starter_3000.xlsx](../data/movie_buddy_starter_3000.xlsx) into a clean, queryable **ChromaDB** vector collection and a fast local metadata/availability lookup store. Because embeddings are pre-computed offline, the production web server only embeds a single short user query at runtime.

```mermaid
flowchart TD
    SRC["Source Workbook<br/>data/movie_buddy_starter_3000.xlsx"]

    subgraph LOAD["Step 1: Load & Validate Sheets"]
        T_SHEET["Titles Sheet<br/>3,000 rows · 39 columns<br/>2,477 Movies + 523 Series"]
        W_SHEET["Where to watch Sheet<br/>8,886 rows · 7 columns<br/>region = IN · as_of = 2026-11-21"]
    end

    subgraph CLEAN_NORM["Step 2: Clean & Normalize"]
        C_CERT["Normalize certification_in<br/>Trim 'UA ' -> 'UA', 'U/A' -> 'UA'<br/>Empty (1,226 rows) -> 'Unknown'"]
        C_NULL["Handle Missing Fields<br/>285 empty runtime/length_bucket<br/>14 empty rating · 2 placeholder overviews"]
        C_TOK["Parse Multi-Label Tokens<br/>genres, mood, themes, watch_with<br/>content_notes, streaming_in"]
        W_GRP["Aggregate Where to watch by title_id<br/>Always use platform_group (22 groups)<br/>Keep access_type + as_of date"]
    end

    subgraph CHUNK_PREP["Step 3: Document & Metadata Structuring"]
        DOC["Embedding Document<br/>search_text (3,000/3,000 populated)<br/>Title + Year + Language + Genres + Hook + Overview"]
        SCALAR["Filterable Metadata<br/>type, language, industry, era, release_year<br/>runtime_min, length_bucket, intensity<br/>certification_in, free_to_watch, rating"]
        CARD_JSON["Display & Availability Payload<br/>hook, overview, poster_url, tmdb_url<br/>seasons, episodes, watch_options[]"]
    end

    subgraph VEC["Step 4: Embed & Persist"]
        FE["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5<br/>CPU-only · No PyTorch"]
        DB["ChromaDB Persistent Directory<br/>Collection: movie_buddy_titles"]
        LOOK["Processed Lookup Store<br/>JSON / SQLite indexed by title_id"]
    end

    SRC --> T_SHEET
    SRC --> W_SHEET
    T_SHEET --> C_CERT
    T_SHEET --> C_NULL
    T_SHEET --> C_TOK
    W_SHEET --> W_GRP

    C_CERT --> SCALAR
    C_NULL --> SCALAR
    C_TOK --> SCALAR
    W_GRP --> CARD_JSON
    C_NULL --> DOC
    C_NULL --> CARD_JSON

    DOC --> FE --> DB
    SCALAR --> DB
    CARD_JSON --> LOOK
```

### 2.1 Offline Ingestion Design Details

| Stage | Input | Key Transformations & Rules | Output |
| :--- | :--- | :--- | :--- |
| **1. Load & Validate** | `Titles` (3,000 rows), `Where to watch` (8,886 rows) | Verify `title_id` uniqueness (3,000), confirm `has_plot` and `search_text` presence, check `region == IN`. | Validated in-memory tables |
| **2. Clean & Normalize** | Raw columns | - Trim `certification_in` (`"UA "` -> `"UA"`, `"U/A"` -> `"UA"`).<br/>- Map empty `certification_in` (1,226 rows) to `"Unknown"` — **never treat as safe or unsafe**.<br/>- Preserve `None` for missing `runtime_min` (285 rows) and `rating` (14 rows) instead of coercing to `0`.<br/>- Tokenize comma-separated columns (`genres`, `mood`, `themes`, `watch_with`, `content_notes`, `streaming_in`). | Normalized title records |
| **3. Join Availability** | `Where to watch` | - Group all 8,886 rows by `title_id`.<br/>- **Always use `platform_group`** (22 clean names) instead of raw `platform` (53 strings).<br/>- Retain `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`) and `as_of` (`2026-11-21`).<br/>- Pre-compute `platform_groups` set and `free_to_watch` boolean (`Free` or `Free with ads`). | Enriched `title_id` availability map |
| **4. Chunking** | Normalized titles | - **1 title = 1 chunk** (no sliding-window splitting needed because `search_text` is already concise and bounded).<br/>- Keep `search_text` as the embedded document text.<br/>- Store scalar/filter fields in ChromaDB metadata and full display/watch records in a local lookup file (`processed_titles.json` or SQLite). | 3,000 structured chunks |
| **5. Embed & Persist** | `search_text` x 3,000 | - Embed using `fastembed.TextEmbedding("BAAI/bge-small-en-v1.5")` (384-dim ONNX).<br/>- Batch-upsert into persistent `ChromaDB` (`cosine` distance space). | `chroma_db/` + `processed_titles` artifact |

---

## 3. Online Retrieval & RAG Pipeline (Phases 4–7)

At runtime, the application stays stateless (no accounts, logins, or watch history). Every query passes through pre-retrieval guardrails, structured filter/vibe extraction, hybrid vector + metadata retrieval, optional filter relaxation, grounded Groq generation, and deterministic card hydration.

```mermaid
flowchart TD
    U_REQ["User Natural Language Query<br/>e.g. 'Light Kannada or Hindi friendship movie,<br/>under 2 hrs, free to watch'"]

    subgraph IN_GUARD["Step 1: Input Guardrails"]
        PI["Prompt Injection Check<br/>Ignore instructions attempting to<br/>override system rules or dataset scope"]
        DOMAIN["Domain Check<br/>Is query about movies or series?"]
        PIRACY["Anti-Piracy Check<br/>Asks for torrents, downloads,<br/>or free links to paid titles?"]
    end

    DECLINE_OFF["Polite Off-Topic Decline<br/>Explain Movie Buddy only helps<br/>find movies and series"]
    DECLINE_PIR["Piracy Refusal + Legal Redirect<br/>Refuse illegal links; offer legal<br/>India watch options if title is in dataset"]

    subgraph Q_UNDERSTAND["Step 2: Query Understanding"]
        EXTRACT["Extract Structured Filters + Intent<br/>type, language, era/year, length, platform_group,<br/>free_to_watch, certificate, intensity, watch_with,<br/>content_to_avoid, vibe_text, seed_title"]
        MODE{"Query Mode?"}
        MORE_LIKE["More Like Title Mode<br/>Look up seed_title in local store;<br/>fetch its embedding/search_text;<br/>exclude seed_title from results"]
        VIBE_EMB["Vibe / Semantic Mode<br/>Embed vibe_text with FastEmbed<br/>BAAI/bge-small-en-v1.5 ONNX"]
    end

    subgraph HYBRID_RET["Step 3: Hybrid Retrieval & Relaxation"]
        CHROMA_Q["ChromaDB Query<br/>Top-K semantic candidates +<br/>scalar where-filters"]
        POST_F["Exact Post-Filtering & Ranking<br/>Multi-label tokens (platform_group, themes,<br/>watch_with, avoid content_notes)<br/>Cert guardrail (Unknown != U/safe)"]
        FOUND{"Matches >= 1?"}
        RELAX["Zero-Match Filter Relaxation<br/>Probe relaxed subsets (drop free_to_watch,<br/>widen length, relax platform/era)<br/>to identify which filter to relax"]
    end

    subgraph GEN_OUT["Step 4: Grounded Generation & Card Hydration"]
        GROQ["Groq Free-Tier LLM<br/>Generate concise 'Why it matches'<br/>Strictly from retrieved fields<br/>No spoilers (hook + overview only)"]
        VERIFY["Output Guardrail Check<br/>Verify title_ids exist in dataset<br/>Cap at max 5 picks"]
        CARDS["Render Result Cards + Footer<br/>Title, Type, Year, Language, Runtime/Seasons,<br/>Rating, Hook, Why it matches, India Platform +<br/>Access Type + as_of, TMDB Link"]
        NO_MATCH["Return Zero-Match Message<br/>State nothing in dataset matches<br/>Suggest specific filter(s) to relax"]
    end

    U_REQ --> PI --> DOMAIN
    DOMAIN -->|"No"| DECLINE_OFF
    DOMAIN -->|"Yes"| PIRACY
    PIRACY -->|"Yes"| DECLINE_PIR
    PIRACY -->|"No"| EXTRACT --> MODE

    MODE -->|"More like title"| MORE_LIKE --> CHROMA_Q
    MODE -->|"Vibe / Filter query"| VIBE_EMB --> CHROMA_Q

    CHROMA_Q --> POST_F --> FOUND
    FOUND -->|"Yes (1 to 5 picks)"| GROQ --> VERIFY --> CARDS
    FOUND -->|"No (0 picks)"| RELAX --> NO_MATCH
```

### 3.1 Online Request Sequence & Latency Budget (`< 5s` Warm)

```mermaid
sequenceDiagram
    actor User as "User Browser"
    participant UI as "Phase 7 UI<br/>(Chat & Cards)"
    participant Guard as "Guardrails &<br/>Query Parser"
    participant Ret as "FastEmbed ONNX +<br/>ChromaDB"
    participant Groq as "Groq Free-Tier<br/>LLM API"

    User->>UI: Submit query or click 1 of 4 example prompts
    UI->>Guard: Validate prompt (injection, off-topic, piracy)
    alt Blocked by guardrail
        Guard-->>UI: Safe refusal or legal platform redirect
        UI-->>User: Display refusal message + footer
    else Valid movie or series query
        Guard->>Groq: Extract JSON filters and vibe (~0.4-0.8s)
        Groq-->>Guard: Structured filters + vibe query or seed title
        Guard->>Ret: Embed query (~50ms) + ChromaDB top-K + post-filter (~40ms)
        alt 0 matches found
            Ret->>Ret: Probe relaxed filter combinations (~30ms)
            Ret-->>UI: Zero-match report + suggested filter to relax
            UI-->>User: Show relaxation suggestion + footer
        else 1 to 5 matches found
            Ret-->>Guard: Top 1 to 5 verified dataset records
            Guard->>Groq: Generate "Why it matches" from retrieved metadata (~1.0-2.0s)
            Groq-->>Guard: Grounded explanations (no spoilers)
            Guard-->>UI: Hydrate deterministic card fields from local store
            UI-->>User: Render up to 5 cards + TMDB/JustWatch footer (< 5s total)
        end
    end
```

### 3.2 Key Guardrail & Retrieval Rules

1. **Certificate Safety (`certification_in`):**
   - When a user asks for family-friendly or child-safe titles (e.g., `U` or `U/A 7+`), exclude both explicit adult ratings (`A`, `U/A 16+`) **and** `Unknown` (the 1,226 empty rows), because an unknown certificate must never be assumed safe.
   - Only include `Unknown` when the user does not restrict by certificate or explicitly accepts unrated titles.
2. **Content Exclusion (`content_notes`):**
   - Requests like *"no gore"*, *"no violence"*, *"no sexual content"*, or *"avoid suicide themes"* translate into strict exclusion filters against `content_notes` (`Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)`).
3. **"More Like `<Title>`" Handling:**
   - First check if `<Title>` exists in the 3,000-title dataset (case-insensitive / fuzzy match on `title` and `original_title`).
   - If found: use its stored vector/metadata to retrieve top similar titles in `ChromaDB` (filtering out the seed `title_id` itself) and apply any additional user filters (e.g., language or platform).
   - If the seed title is **not** in the 3,000-title dataset: inform the user it is not in the dataset (never fabricate metadata for it) and offer semantic search using the user's description of what they liked about it, strictly returning picks from the dataset.
4. **Deterministic Field Hydration vs. LLM Generation:**
   - **LLM responsibility (Groq):** Query filter/vibe parsing (JSON) and generating the short `"Why it matches"` rationale strictly from the retrieved record's `hook`, `overview`, `mood`, `themes`, and `genres`.
   - **Deterministic code responsibility:** Rendering `title`, `type`, `release_year`, `language`, `runtime_min` / `seasons`, `rating`, `hook`, `Where to watch` (`platform_group`, `access_type`, `as_of`), and `tmdb_url`. This eliminates numerical/link hallucinations.

---

## 4. UI & Attribution Architecture (Phase 7)

The web UI is a lightweight single-page chat interface backed by Python 3.11 (e.g., FastAPI + lightweight HTML/JS or minimal Streamlit/Gradio — **preferring FastAPI + static HTML/CSS/JS** for the lowest RAM footprint on Render's 512 MB limit).

- **Header & Welcome Message:** Concise intro explaining Movie Buddy's vibe + India legal streaming focus.
- **4 Example Prompts:** One-click starter chips covering diverse filters (e.g., light Kannada/Hindi friendship under 2 hrs free to watch; intense Korean thriller series on Netflix; comforting Malayalam family movie; more like a dataset favorite).
- **Chat Box:** Free-text input; stateless session history kept in client memory or lightweight request context (no accounts, no login, no persisted watch history).
- **Result Cards (Up to 5):**
  - Title & `Movie` / `Series` badge
  - Release year, Language, Runtime (movies) or Seasons (series), TMDB Rating (`/ 10`)
  - One-line `hook`
  - Grounded `"Why it matches"`
  - India **Where to watch** list: `platform_group` · `access_type` · Checked `as_of` (`2026-11-21`)
  - Clickable `tmdb_url` link
- **Mandatory Footer:**
  > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 5. Deployment & Resource Budget (Render Free Tier — 512 MB RAM)

```mermaid
flowchart TD
    subgraph BUILD["Render Build Step (Offline Artifacts Ready)"]
        REPO["Git Repository<br/>src/ + data/ + pre-built chroma_db/<br/>(.env excluded via .gitignore)"]
        PIP["Install Python 3.11 Dependencies<br/>fastapi · uvicorn · chromadb<br/>fastembed · groq · openpyxl"]
    end

    subgraph RUNTIME["Render Free Web Service (512 MB RAM Ceiling)"]
        APP["FastAPI + Uvicorn (1 Worker)<br/>~60 MB base Python + app"]
        ONNX["FastEmbed Singleton<br/>BAAI/bge-small-en-v1.5 ONNX<br/>~120-180 MB RAM"]
        CDB["ChromaDB Local Persistent<br/>3,000 vectors x 384 dims<br/>~40-70 MB RAM"]
        ENV["Render Env Vars (Secrets)<br/>GROQ_API_KEY"]
    end

    EXT["Groq Cloud Free-Tier API<br/>External LLM Inference<br/>0 MB Local GPU/RAM"]

    REPO --> PIP --> APP
    APP --- ONNX
    APP --- CDB
    ENV --> APP
    APP <-->|"HTTPS JSON"| EXT
```

### Memory & Latency Safeguards
- **No PyTorch / `sentence-transformers`:** Using `FastEmbed` (ONNX Runtime) avoids ~1.5–2 GB of PyTorch dependencies and keeps total warm RAM around **250–320 MB**, safely inside Render's **512 MB** limit.
- **Single-Worker Process + Startup Warmup:** Load `FastEmbed` and `ChromaDB` once at server startup (`lifespan` hook) so warm requests do not re-initialize models and stay **under 5 seconds**.
- **Pre-built Vector Store:** Running offline ingestion locally (or during build) avoids peak memory spikes during web-server boot.
- **Secrets Hygiene:** `GROQ_API_KEY` lives in `.env` locally (`.gitignore`d) and in Render environment variables in production — never committed.

---

## 6. Alignment with Project Phases

| Phase | Architectural Component |
| :--- | :--- |
| **0. Setup** | Python 3.11 venv, free-only `requirements.txt`, `.env` + `.gitignore` |
| **1. Load & Clean** | Offline ingestion loader for `Titles` + `Where to watch`, cert normalization (`Unknown`), `platform_group` aggregation |
| **2. Chunking** | 1-title-per-document structuring (`search_text` + filter metadata + display/watch payload) |
| **3. Embeddings & Vector DB** | `FastEmbed` `BAAI/bge-small-en-v1.5` (ONNX) -> local persistent `ChromaDB` |
| **4. Retrieval** | Query parser + FastEmbed query + ChromaDB hybrid filter + "more like" + zero-match filter relaxation |
| **5. Generation** | Groq free-tier LLM generating grounded `"Why it matches"` + deterministic card hydration |
| **6. Guardrails** | Input/output checks: dataset-only, no hallucination, anti-piracy, no spoilers, prompt-injection defense, domain boundary, `Unknown` cert safety |
| **7. UI** | Lightweight web UI: welcome message, 4 example prompts, chat box, cards, mandatory TMDB/JustWatch footer |
| **8. Testing** | Automated 20-question test suite (filters, vibes, "more like", zero-match, guardrails, `< 5s` warm latency) |
| **9. Deploy** | Render free web service (512 MB RAM), public URL verification |
