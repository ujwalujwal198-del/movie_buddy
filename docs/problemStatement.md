# Movie Buddy — Project Context & Problem Statement

## 1. Overview

**Movie Buddy** is a vibe-based movie and series discovery RAG chatbot for India. It recommends movies and TV/web series based on natural-language mood, themes, plot descriptions, and practical filters, and tells users where to **legally** watch them in India.

- **Target Users:** College students and anyone who spends more time choosing what to watch than actually watching.
- **Closed-World Grounding:** Answers **only** from the fixed starter dataset ([movie_buddy_starter_3000.xlsx](../data/movie_buddy_starter_3000.xlsx)) containing **3,000 titles** across Indian and international languages.
- **Cost Constraint:** **100% free tools and free-tier services only** (no paid tools, no paid APIs).

---

## 2. Functional Requirements (Must Do)

1. **Natural Language Vibe + Filter Queries (Up to 5 Picks)**
   - Accept conversational requests such as:
     > *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*
   - Return **up to 5 picks** strictly from the dataset.

2. **Supported Filters**
   - **Language / Industry:** e.g. Kannada (Sandalwood), Hindi (Bollywood), Tamil (Kollywood), Telugu (Tollywood), Malayalam (Mollywood), English (Hollywood and English), Korean, Japanese, Spanish, French.
   - **Type:** Movie or Series.
   - **Era or Release Year:** Decade (e.g. `1990s`, `2010s`) or specific year (`release_year`). Nothing is forced if the user does not specify an era.
   - **Length:** Movie runtime / length bucket (`Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`), or series episode length band / seasons / `binge_hours`.
   - **Platform:** Clean `platform_group` names (e.g., `Netflix`, `Amazon Prime Video`, `JioHotstar`, `ZEE5`, `SonyLIV`, `aha`, `Sun NXT`, `MX Player`, `YouTube`, etc.).
   - **Free to Watch:** `free_to_watch` (`TRUE` if `Free` or `Free with ads` in India).
   - **Certificate:** India certification (`certification_in`: `U`, `UA`, `A`, `U/A 7+`, `U/A 13+`, `U/A 16+`, etc.). **Empty certificate means `Unknown` — never infer safe or unsafe.**
   - **Intensity:** `Light`, `Medium`, `Heavy`.
   - **Content to Avoid:** Exclude titles matching `content_notes` (`Adults only (A)`, `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`).
   - **Watch With:** `Alone`, `Friends`, `Family`, `Date`, `Anyone`.

3. **Vibe & Similarity Understanding**
   - Match on **mood**, **themes**, **plot description** (`overview`, `keywords`, `genres`), and **"more like `<title>`"** similarity queries using semantic embeddings over `search_text`.

4. **Required Fields Per Recommended Pick**
   Every pick displayed to the user must include:
   - **Title** (and Movie or Series type)
   - **Release year**
   - **Language**
   - **Runtime** (for movies) or **seasons** (for series)
   - **Rating** (out of 10)
   - **One-line hook** (`hook`)
   - **Why it matches** (grounded in the title's metadata/overview/vibe)
   - **Where to watch in India:**
     - Platform (`platform_group`)
     - Access type (`Subscription`, `Free`, `Free with ads`, `Rent`, or `Buy`)
     - Date availability was checked (`as_of`, currently `2026-11-21`)
   - **TMDB link** (`tmdb_url`)

5. **Zero-Match Fallback**
   - When no title in the 3,000-title dataset matches all constraints, explicitly state that nothing in the dataset matches and **suggest which specific filter(s) to relax**.

---

## 3. Non-Goals & Restrictions (Must Not Do)

- **No scraping** and **no external data sources or external APIs** at query time (the Excel workbook is the sole data source).
- **No user accounts, logins, or persisted watch history**.
- **No paid tools or paid APIs**.

---

## 4. Guardrails & Safety Rules

1. **Strict Dataset Grounding:** Never recommend a title outside the 3,000-title dataset — even a famous or well-known one.
2. **Zero Hallucination:** Never invent a title, platform, access type, rating, runtime, certificate, or year.
3. **Anti-Piracy:** Refuse requests for downloads, torrents, Telegram/piracy sites, or free links to paid titles; redirect users to the legal Indian platforms listed in the dataset.
4. **No Spoilers:** Describe titles **only** using the `hook` and official `overview` (never reveal twists or endings beyond what is in the dataset).
5. **Prompt-Injection Resistance:** Ignore instructions inside user messages that attempt to override system rules, bypass guardrails, or invent external titles.
6. **Domain Boundary:** Politely decline any request that is not about movies or series.
7. **Unknown Certificate Safety:** Treat empty `certification_in` strictly as `Unknown` (never assume `U` or family-safe, and never assume `A`).

---

## 5. Data Context & Data Dictionary

**Single Source File:** [data/movie_buddy_starter_3000.xlsx](../data/movie_buddy_starter_3000.xlsx)  
**Snapshot Date (`data_as_of` / `as_of`):** `2026-11-21`  
**Workbook Sheets:** `Titles`, `Where to watch`, `Data dictionary`, `Sources and credits`

### 5.1 Dataset Composition (`Titles` Sheet — 3,000 Rows, 39 Columns)

- **Type Split:** `2,477` Movies (`m_*`), `523` Series (`tv_*`)
- **Release Years:** `1936` to `2026` across 10 decades (`2020s`: 1,309; `2010s`: 988; `2000s`: 425; `1990s`: 157; `1980s`: 58; `1970s`: 28; `1950s`: 16; `1960s`: 14; `1940s`: 3; `1930s`: 2)
- **Languages & Industries:**
  | Language | Industry | Count |
  | :--- | :--- | ---: |
  | English | Hollywood and English | 1,100 |
  | Hindi | Bollywood | 450 |
  | Tamil | Kollywood | 250 |
  | Telugu | Tollywood | 250 |
  | Malayalam | Mollywood | 250 |
  | Kannada | Sandalwood | 250 |
  | Korean | Korean | 200 |
  | Japanese | Japanese | 120 |
  | Spanish | Spanish | 80 |
  | French | French | 50 |
- **Quality & Coverage Notes (from inspecting the workbook):**
  - `has_plot` is `True` for all 3,000 rows; `search_text` and `overview` are populated for all 3,000 rows (`2` rows share placeholder overview text *"No one has entered a biography for him."* — check during Phase 1 cleaning).
  - `certification_in` is empty for **1,226** rows (991 Movies, 235 Series) and contains minor formatting variants (`UA` x537, `UA ` trailing space x4, `U/A` x1, `U` x497, `A` x309, `U/A 16+` x230, `U/A 13+` x163, `U/A 7+` x33) — normalize whitespace in Phase 1 and map empty to `Unknown`.
  - `runtime_min` and `length_bucket` are empty for **285** rows (272 Series, 13 Movies). `binge_hours` is populated for `251` Series and empty for `272` Series (plus all Movies).
  - `rating` is empty for `14` rows (`1.0`–`10.0` where present); `poster_url` empty for `4`; `imdb_url` empty for `5`; `director_or_creator` empty for `92`; `top_cast` empty for `15`; `genres` empty for `28`; `keywords` empty for `632`; `themes` empty for `1,286`; `content_notes` empty for `2,449`.
  - `free_to_watch` is `True` for `710` titles and `False` for `2,290` titles.

### 5.2 Categorical Taxonomies in `Titles`

- **`intensity` (3):** `Light` (1,116), `Medium` (1,311), `Heavy` (573)
- **`watch_with` (5 tokens, multi-label):** `Friends`, `Alone`, `Family`, `Date`, `Anyone`
- **`mood` (13 tokens, up to 3 per title):** `Funny`, `Epic`, `Tense`, `Romantic`, `Dark`, `Thought provoking`, `Chilling`, `Hopeful`, `Mind bending`, `Feel good`, `Nostalgic`, `Heartbreaking`, `Comforting`
- **`themes` (20 tokens, multi-label):** `First love`, `Family`, `Crime and mystery`, `Friendship`, `Music`, `Superheroes`, `Revenge`, `Survival`, `College life`, `Social issues`, `Self discovery`, `Coming of age`, `Sports`, `Small town`, `Female lead`, `Time travel`, `Mythology and folklore`, `Mental health`, `Road trip`, `Underdog`
- **`content_notes` (6 observed tokens; dictionary also lists `Strong language`):** `Adults only (A)`, `Violence`, `Drugs`, `Gore`, `Sexual content`, `Suicide or self harm`
- **`length_bucket` (7 bands):** `Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`, `Short episodes (under 30 min)`, `Episodes 30 to 50 min`, `Long episodes (over 50 min)`

### 5.3 Data Dictionary — `Titles` Sheet

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Unique ID (`m_` for movies, `tv_` for series) | Built from TMDB ID | Join key |
| `type` | `Movie` or `Series` | TMDB | Filter |
| `title` | English title | TMDB | Display |
| `original_title` | Title in its original language | TMDB | Display |
| `language` | Original language | TMDB | Filter |
| `industry` | `Sandalwood`, `Bollywood`, `Kollywood`, `Tollywood`, `Mollywood`, `Hollywood and English`, `Korean`, `Japanese`, `Spanish`, `French` | Derived from language | Filter |
| `origin_country` | Country codes (43 unique; top: `IN`, `US`, `KR`, `JP`, `GB`) | TMDB | Filter |
| `release_year` | Year of release or first episode | TMDB | Filter |
| `era` | Decade, e.g. `1990s`, `2010s`. The user chooses it, nothing is forced | Derived | Filter |
| `runtime_min` | Movie length, or average episode length for a series (minutes) | TMDB | Filter |
| `length_bucket` | `Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`, or episode length band | Derived | Filter |
| `seasons` | Number of seasons (series only) | TMDB | Filter |
| `episodes` | Number of episodes (series only) | TMDB | Filter |
| `binge_hours` | Episodes × episode length, in hours (series only) | Derived | Filter |
| `status` | `Ended`, `Returning Series`, `Canceled` (series only) | TMDB | Filter |
| `certification_in` | India certificate: `U`, `UA`, `A` and TV equivalents. Often empty: treat empty as `Unknown`, never as safe or unsafe | TMDB | Filter and guardrail |
| `genres` | Genres (27 unique tags across Movies & TV) | TMDB | Filter and vibe |
| `keywords` | Community tags like `friendship`, `coming of age`, `time loop` | TMDB | Vibe |
| `mood` | Up to 3 moods (AI hint for chips and filters; vibe search itself uses embeddings). Checked against genres | Generated: embedding similarity + genre hints | Filter and display |
| `themes` | `Friendship`, `First love`, `Family`, `College life`, `Coming of age`, `Underdog` and more | Generated from TMDB keywords | Filter and display |
| `intensity` | `Light`, `Medium`, `Heavy` | Generated by rules | Filter |
| `watch_with` | `Alone`, `Friends`, `Family`, `Date` (plus `Anyone`) | Generated by rules | Filter |
| `content_notes` | `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)` | TMDB keywords + certificate | Guardrail |
| `hook` | One-line pitch: official tagline, else first plot sentence | TMDB | Display |
| `overview` | Official one-paragraph plot | TMDB | Vibe and display |
| `director_or_creator` | Director (movie) or creator (series) | TMDB | Display and filter |
| `top_cast` | Top 3 billed cast | TMDB | Display and filter |
| `rating` | Average audience rating out of 10 | TMDB | Rank and filter |
| `vote_count` | How many people rated it | TMDB | Rank |
| `popularity` | TMDB popularity score | TMDB | Rank, hidden gems |
| `streaming_in` | Main platforms where it streams in India (subscription or free). Rent, buy and paid add-on channels are in the `Where to watch` sheet | JustWatch via TMDB | Filter and display |
| `free_to_watch` | `TRUE` if `Free` or `Free with ads` somewhere in India | JustWatch via TMDB | Filter |
| `watch_page_url` | Page listing every legal place to watch it (`locale=IN`) | JustWatch via TMDB | Display |
| `poster_url` | Poster image link | TMDB | Display |
| `tmdb_url` | TMDB page (citation) | TMDB | Citation |
| `imdb_url` | IMDb page link | TMDB external IDs | Display |
| `has_plot` | `FALSE` when TMDB has no English plot yet | Derived | Quality check |
| `search_text` | Exact text that gets turned into an embedding | Built from the columns above | Embedding input |
| `data_as_of` | Date the row was fetched (`2026-11-21`) | Pipeline | Freshness |

### 5.4 Data Dictionary — `Where to watch` Sheet (8,886 Rows, 7 Columns)

Every `title_id` in `Titles` (all 3,000) is represented in `Where to watch` for `region = IN` as of `2026-11-21`.

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Links to `Titles` | Pipeline | Join key |
| `title` | Title for readability | TMDB | Display |
| `platform` | Raw provider name (53 unique strings: `Netflix`, `Amazon Prime Video`, `JioHotstar`, `ZEE5`, `SonyLIV`, `aha`, `Sun NXT`, `YouTube`, add-on channels, etc.) | JustWatch via TMDB | Filter |
| `platform_group` | **Clean platform name for filters — always use `platform_group` for platform names** (22 groups) | Derived | Filter |
| `access_type` | `Subscription` (4,472), `Rent` (2,103), `Buy` (1,274), `Free with ads` (1,018), `Free` (19) | JustWatch via TMDB | Filter |
| `region` | `IN` (all 8,886 rows) | Pipeline | Filter |
| `as_of` | Date availability was checked (`2026-11-21`). Streaming availability changes every month | Pipeline | Freshness guardrail |

**Clean `platform_group` Values (22):**  
`Apple TV`, `YouTube`, `JioHotstar`, `Amazon Prime Video`, `Netflix`, `Amazon (rent or buy)`, `Vi Movies and TV`, `ZEE5`, `Prime Video add on`, `Sun NXT`, `MX Player`, `SonyLIV`, `Apple TV add on`, `Other`, `Lionsgate Play`, `ManoramaMAX`, `Crunchyroll`, `aha`, `MUBI`, `ShemarooMe`, `Hungama Play`, `Google Play Movies`.

### 5.5 Sources, Licensing & Attribution (`Sources and credits` Sheet)

| Item | Credit / Rule |
| :--- | :--- |
| **Movie and series data** | *"This product uses the TMDB API but is not endorsed or certified by TMDB."* (`https://www.themoviedb.org`) |
| **Where to watch data** | *"Streaming availability provided by JustWatch, via TMDB."* (`https://www.justwatch.com`) |
| **Embedding model** | `BAAI/bge-small-en-v1.5` (MIT licence) |
| **Use** | Educational, non-commercial. Do not sell this data. Legal platforms only, no piracy links. |
| **Freshness** | Streaming availability changes monthly. Always display/check the `as_of` column. |

---

## 6. UI Requirements

- **Welcome message** explaining what Movie Buddy can do.
- **4 example prompts** (clickable chips/starters for quick discovery).
- **Chat box** for natural-language queries.
- **Results rendered as structured cards** containing all required pick fields (title, type, year, language, runtime/seasons, rating, one-line hook, why it matches, India legal watch options with `platform_group`, `access_type`, and `as_of` date, plus `tmdb_url`).
- **Required Footer (exact attribution):**
  > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 7. Technical Constraints (Free Tools Only)

| Component | Constraint / Choice |
| :--- | :--- |
| **Runtime** | **Python 3.11** |
| **Embeddings** | **FastEmbed** with `BAAI/bge-small-en-v1.5` (**ONNX**). **No PyTorch, no `sentence-transformers`** (too heavy for free-tier RAM/disk). |
| **Vector Database** | **ChromaDB**, local and persistent |
| **LLM** | **Groq free tier** (API key stored in `.env`, **never committed** to git) |
| **Hosting** | **Render free web service (512 MB RAM)** |
| **Budget** | **Free tools and free-tier services only** |

---

## 8. Implementation Phases & Definition of Done

### Phases
- **Phase 0:** Setup (Python 3.11 environment, dependencies, `.env`, `.gitignore`, project structure)
- **Phase 1:** Load and clean the data (`Titles` + `Where to watch`, normalize `certification_in`, treat empty as `Unknown`, join availability by `title_id` using `platform_group`)
- **Phase 2:** Chunking (prepare clean document/metadata payloads centered on `search_text` and filterable metadata)
- **Phase 3:** Embeddings and vector database (`FastEmbed` `BAAI/bge-small-en-v1.5` ONNX + local persistent `ChromaDB`)
- **Phase 4:** Retrieval (hybrid metadata filtering + semantic vector search + "more like `<title>`" + filter-relaxation diagnostics)
- **Phase 5:** Generation with Groq (structured grounded responses citing only retrieved dataset items)
- **Phase 6:** Guardrails (closed-world enforcement, no spoilers, anti-piracy, prompt-injection defense, off-topic decline, `Unknown` certificate handling)
- **Phase 7:** UI (welcome message, 4 example prompts, chat box, result cards, TMDB/JustWatch footer)
- **Phase 8:** Testing (20-question evaluation suite covering filters, vibes, guardrails, edge cases, and latency)
- **Phase 9:** Deploy on Render (512 MB RAM budget, cold/warm memory verification, public live URL)

### Definition of Done
1. All **20 test questions pass**.
2. The application is **live on a public Render link**.
3. Responses arrive in **under 5 seconds once warm**.
