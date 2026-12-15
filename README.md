# LuminaStream

**AI-first global movie, web series, and YouTube discovery** — a bright, well-lit
3D card-flip web app powered by a FastAPI backend, a Scikit-learn taste
recommender, and an optional Gemini-powered AI curator. It runs **100% offline**
out of the box on a curated catalog of 218 global titles across **12 AI mood
categories**; API keys are optional enhancements, never requirements.

Hover (or tap) any card to flip it in 3D: watch the trailer inline, read the
story, and see an **AI Insight** explaining why it matches your vibe. Behind the
scenes, every hover, flip, trailer click, and mood pick is logged as a weighted
signal that continuously re-ranks your shelves.

## Tech Stack & Features

**Tech stack**

- **Backend:** Python 3.10+, FastAPI, Uvicorn, SQLAlchemy 2, SQLite, Pydantic
- **ML:** Scikit-learn (`TfidfVectorizer` + cosine similarity), NumPy, pandas
- **Optional AI:** Google Gemini via `google-genai`; TMDB sync via `httpx`
- **Frontend:** Vanilla HTML5, CSS3, and ES6 modules — no Node.js or build step
- **Data:** 218-title global catalog (Python seed + JSON enrichment/editorial/generated files); SQLite database auto-created on startup

**Core features**

- **Adaptive recommendations:** five AI-curated shelves re-rank on every refresh from passive signals (hover, flip, trailer click, mood select) with a 14-day half-life decay
- **Mood & platform discovery:** 12 AI mood categories, platform filter (All / Netflix / Disney+ / YouTube / Prime Video / Crunchyroll), vibe autosuggest, and **Surprise Me**
- **Bright 3D card-flip UI:** daylight "Oxford Navy & Mint Cream" palette, dynamic ambient poster lighting, frosted glass surfaces, and carousel shelves
- **AI Insight everywhere:** one-sentence "why this fits your vibe" on cards and in the hero — Gemini-written when `GEMINI_API_KEY` is set, deterministic similarity fallback otherwise
- **Trailers & similarity drawer:** inline YouTube trailer modal (with YouTube fallback) and a "More Like This" drawer with the top 6 cosine-similar titles
- **AI Brain popover:** live inferred genre/mood meters, signal count, and one-click **Reset AI Memory**
- **Offline-first by design:** generated SVG posters for titles without verified artwork; both API keys are optional enhancements

## Quick Start

```bash
git clone https://github.com/fevour/luminastream.git && cd luminastream
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

Open **<http://localhost:8000>** — no API keys, database setup, or internet
connection required. See [Install & Run](#install--run) for details and
[How to Use](#how-to-use) for a tour.

## The "Oxford Navy & Mint Cream" Palette

LuminaStream deliberately avoids dark mode. The whole interface is built on
five colors (defined as CSS custom properties in `frontend/styles.css`), with
frosted-glass surfaces (`backdrop-filter: blur(18px)`), Plus Jakarta Sans +
Inter typography, and **dynamic ambient backlighting** — each title's glow
tints a soft aura behind the hero and the active card as you hover it.

| Token | Hex | Role |
| --- | --- | --- |
| `--color-oxford-navy` | `#0b2545` | Primary crisp typography, 3D card-back glass frame, high-contrast badges |
| `--color-prussian-blue` | `#13315c` | Secondary headings, active pill borders, 3D card-back gradient base |
| `--color-regal-navy` | `#134074` | Primary accent, "▶ Watch Trailer" CTAs, active focus rings |
| `--color-pewter-blue` | `#8da9c4` | Frosted-glass accents, progress meters, ambient glow aura, tags |
| `--color-mint-cream` | `#eef4ed` | Well-lit airy daylight canvas & luminous glass surface tint |

### UI components

- **Header** — sticky frosted glass with a segmented platform control
  (All / Netflix / Disney+ / YouTube / Prime Video / Crunchyroll) and an
  **AI Brain** popover showing live passive-learning progress meters plus a
  **Reset AI Memory** action (`DELETE /api/signals`).
- **Hero spotlight** — the current **AI Picked For Your Current Vibe** lead with
  dynamic ambient backlighting, a combobox autosuggest ("Tell AI your mood or
  vibe…"), a **Surprise Me** button, and horizontal mood tabs (text-only labels).
  The lead is chosen at random from the top fresh candidates (ignoring match-%
  order) and the previous lead is remembered in `localStorage`, so every tab
  refresh shows a different top pick; the other 11 shelf items stay in match-%
  order.
- **Shelf grids** — the five AI-curated shelves (and any platform/mood filter
  result) render as responsive card matrices: `repeat(auto-fill, minmax(168px, 1fr))`,
  wrapping into as many rows as needed so you scroll down, never sideways.
  Picks rotate on every visit (`seed` query param): titles are shuffled within
  equal match-% bands, and shelves avoid repeating titles already featured in an
  earlier shelf. The **Shuffle shelves** button requests a fresh rotation.
- **3D tilt & flip cards** — `perspective: 1200px`; front shows the poster
  (real image when available, otherwise a generated navy/pewter geometric SVG
  poster), OTT badge, rating, and AI match %; the back flips onto a
  prussian-navy glass backplate with the iconic scene, "▶ Watch Trailer",
  "More Like This", a 3-line synopsis/about excerpt, and an AI insight badge.
- **Trailer modal** — inline YouTube embed where a verified video ID exists;
  otherwise a clean fallback panel that opens YouTube. Trailer clicks log
  `trailer_click`.
- **Similarity drawer** — right-edge panel with full details and the top 6
  cosine-similarity picks from `GET /api/media/{id}`.
- **Skeletons, toasts & empty state** — shimmer cards while loading, subtle
  bottom-right toasts as the AI adapts, and a reset-filter empty state when a
  query has no matches.

The 12 AI moods — *Boredom Buster, Pure Motivation, Mind-Bending, Comfort Watch,
Feel Good, Thrilling, Dark & Gritty, Laugh Out Loud, Romantic, Curious & Learn,
Emotional,* and *Adventure* — are defined in one place
(`backend/services/llm_curator.py`) and served to the frontend by `GET /api/moods`.

## Architecture — Three AI Layers

See [`AI_ARCHITECTURE.md`](AI_ARCHITECTURE.md) for the full specification.

1. **Content-Based ML Engine** (`backend/services/ml_recommender.py`)
   Scikit-learn `TfidfVectorizer` (1–2 grams) + cosine similarity over weighted
   feature documents: mood tags ×3, genres & media type ×2, synopsis &
   platforms ×1. Passive signals (`hover` +1.0 after 800 ms, `flip` +2.5,
   `trailer_click` +4.0, `mood_select` +3.0) are stored in SQLite and decayed
   with a 14-day half-life into a **User Taste Vector** that re-ranks every
   shelf on each refresh.
2. **Autonomous LLM Curator** (`backend/services/llm_curator.py`)
   With `GEMINI_API_KEY` set, `gemini-2.5-flash` (via the official
   `google-genai` SDK) writes dynamic shelf subtitles and personalized
   one-sentence insights. Without a key, a deterministic rule-and-similarity
   fallback synthesizes the same insights from each title's features — the UI
   is identical in structure and fully functional.
3. **Global Catalog, LLM Expansion & Optional Live Sync**
   (`backend/seed_data.py`, `backend/services/catalog_ai.py`, `backend/services/tmdb_sync.py`)
   218 curated titles (106 movies, 56 web series, 21 anime, 18 documentaries,
   17 YouTube series) across Hollywood, K-Dramas, Indian cinema, Japanese
   animation, European and world cinema, on Netflix, Disney+, Prime Video,
   Crunchyroll, Apple TV+, SonyLIV and YouTube. The catalog is fingerprinted:
   whenever the seed changes, the SQLite tables are rebuilt automatically on
   startup so upgrades appear immediately.
   - **AI catalog expansion:** with `GEMINI_API_KEY` set, `POST /api/catalog/expand`
     (or the **Expand with AI** button in the AI Brain popover, or
     `py tools/expand_catalog_llm.py --count 12`) asks `gemini-2.5-flash` for new
     real titles. Every suggestion is validated (dedupe against the catalog,
     known media types / moods / platforms, sane year and rating), inserted into
     SQLite, and saved to `backend/catalog_generated.json` so it survives rebuilds.
     Without a key the endpoint returns `status: "skipped"` and the app keeps
     working offline.
   - With `TMDB_API_KEY` set, `POST /api/sync/tmdb` appends live TMDB trending
     titles; without one it is a graceful no-op.

### Images & catalog enrichment

- **Posters**: TMDB CDN paths in `seed_data.py` plus TVmaze posters in
  `backend/catalog_enrichment.json` (generated once by `tools/enrich_catalog.py`
  from the keyless public TVmaze API — 56 verified matches, with false
  positives filtered out; refreshed for the expanded catalog). 98 of the 218
  titles ship a verified real image URL (every URL checked for HTTP 200; two
  dead links were removed), and the remaining 120 use generated SVG posters.
- **Generated posters**: every title without a verified image gets a
  deterministic, per-title SVG poster (geometric navy/prussian/pewter art with
  the real title, year, type, and genres), so no card is ever a blank tile.
- **Long-form "about" text**: TVmaze official summaries for matched series and
  hand-written editorial blurbs in `backend/catalog_editorial.json` for the
  original 137 titles; the 81 later additions use their two-sentence synopsis.
  All 218 titles have an `about` paragraph shown in the detail drawer and on the
  back of each card.
- **Match % calibration**: fit is relative to the best candidate for the same
  query (cosine ÷ top cosine, blended 78/22 with normalised rating) and mapped
  to 62–98%; ranking and the displayed percentage share one score, so order and
  percentages always agree.

Shelves served by the API: **"If You Are Bored, Watch This"**, **"If You Want
Pure Motivation, Watch This"**, **"AI Picked For Your Current Vibe"**,
**"Global OTT Blockbusters"**, and **"Binge-Worthy Web & YouTube Series"**.

## Project Structure

```
backend/
  main.py                  FastAPI app: routes, shelves assembly, static frontend
  database.py              SQLite engine/session; auto-creates, seeds & fingerprint-rebuilds data/luminastream.db
  models.py                Media + UserSignal + Meta models; signal weights
  seed_data.py             218-title global catalog seed (+ generated-title merge)
  catalog_enrichment.json  TVmaze posters + official summaries (generated by tools/enrich_catalog.py)
  catalog_editorial.json   hand-written "about" text for the original titles
  catalog_generated.json   LLM-generated titles (created on first AI expansion)
  services/
    ml_recommender.py      TF-IDF + cosine taste engine
    llm_curator.py         Gemini curator + zero-key fallback
    catalog_ai.py          Gemini catalog expansion (validation, dedupe, persistence)
    tmdb_sync.py           Optional TMDB trending sync
frontend/
  index.html               Shell: header, AI Brain popover, hero, combobox, tabs, drawer, modal, toasts
  styles.css               Oxford Navy & Mint Cream daylight system, glass, 3D tilt/flip, shelf grids, ambient glow
  app.js                   ES6 module: shelves, grids, combobox, drawer, signals, modal, brain meters, generated SVG posters
tools/
  enrich_catalog.py        Build-time script: refreshes TVmaze posters/summaries (not used at runtime)
  expand_catalog_llm.py    CLI: ask Gemini for new titles and add them to the catalog
data/                      SQLite DB (auto-created, gitignored)
```

## Install & Run

### Prerequisites

- **Python 3.10+** (tested on 3.14). Git is only needed to clone the repo.
- No Node.js, no database server, no API keys.
- On Windows, prefer the `py` launcher if bare `python` opens the Microsoft Store
  (the examples below show the standard commands, with `py` equivalents in the note).

### Steps

```bash
# 1. Get the code
git clone https://github.com/fevour/luminastream.git
cd luminastream

# 2. (Recommended) create an isolated environment
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the app (auto-creates and seeds data/luminastream.db on first start)
uvicorn backend.main:app --reload --port 8000
```

Open **<http://localhost:8000>** in your browser. Stop the server with `Ctrl+C`.

> **Windows note:** if `python` or `pip` doesn't work, use
> `py -m pip install -r requirements.txt` and
> `py -m uvicorn backend.main:app --reload --port 8000`.

### Verify it works

```bash
python -c "from fastapi.testclient import TestClient; from backend.main import app; c = TestClient(app); assert c.get('/').status_code == 200; assert c.get('/api/shelves').status_code == 200; print('ALL CHECKS PASSED')"
```

You should see `ALL CHECKS PASSED`.

### Useful extras

- **Reset the database:** stop the server and delete `data/luminastream.db`; it is
  recreated and re-seeded on the next start.
- **Refresh posters/summaries from TVmaze (optional, needs internet):**
  `py tools/enrich_catalog.py` rewrites `backend/catalog_enrichment.json`.
- **Interactive API docs:** FastAPI serves Swagger UI at <http://localhost:8000/docs>.

### Troubleshooting

| Symptom | Fix |
| --- | --- |
| `ModuleNotFoundError: No module named 'backend'` | Run the commands from the project root (the folder containing `backend/` and `frontend/`). |
| `Address already in use` on port 8000 | Start on another port: `uvicorn backend.main:app --port 8001`. |
| No posters load | You are offline or the image CDN is blocked — titles fall back to generated SVG posters automatically. |
| Port 8000 serves an older page | The `--reload` watcher can miss changes on Windows; stop the server and start it again. |

## How to Use

1. **Land on the spotlight** — the hero shows the current #1 AI pick with a
   short synopsis and an AI Insight. Click **▶ Watch Trailer**, **More Like This**,
   or **Surprise Me** (opens a random title).
2. **Pick a mood** — use the tabs under the hero (*Bored, Pure Motivation,
   Mind-Bending, Feel-Good, Comedy, Binge-Worthy, Learn, Adrenaline*) to switch
   to a ranked Discover shelf. Click **All** (or **Reset Filters** in the empty
   state) to return to the five curated shelves.
3. **Filter by platform** — the segmented control in the header
   (*All / Netflix / Disney+ / YouTube / Prime Video / Crunchyroll*) shows only
   titles on that service. Combining a mood and a platform that have no overlap
   shows an empty-state card with a reset button.
4. **Describe your vibe** — type in *"Tell AI your mood or vibe…"* to get
   suggestions: pick a mood to filter, or pick a title to open its details.
   Pressing Enter with no matches shows the empty state.
5. **Flip a card** — hover (or tap / press Enter on) any card. The back shows a
   synopsis, an AI Insight, **▶ Watch Trailer** (opens the trailer modal and
   logs the click), and **More Like This**.
6. **Open the drawer** — *More Like This* (on a card, in the hero, or on a
   similar row) slides out full details: poster, chips, an **About** paragraph,
   the AI Insight, and the top 6 cosine-similar titles. Click any of them to
   navigate.
7. **Teach the AI** — hovering a card for 800 ms, flipping it, opening a
   trailer, or selecting a mood logs a passive signal. Refresh or click
   **Shuffle shelves** to see the order adapt.
8. **Check the AI Brain** — the header's **AI Brain** button opens live meters
   for your inferred genres and moods plus the signal count. **Reset AI Memory**
   clears everything (`DELETE /api/signals`). With `GEMINI_API_KEY` configured,
   the same popover shows **Expand with AI**: Gemini proposes new titles, they
   are validated, added to the catalog, and the shelves refresh.
9. **Layout** — every shelf is a responsive grid, so titles wrap into multiple
   rows and you scroll the page vertically. Narrower windows automatically use
   fewer columns.

## Optional API Keys (`.env`)

Copy `.env.example` to `.env` and fill in keys **only if you want the live
enhancements** — the app needs neither key to run:

```env
# OPTIONAL: App runs 100% offline/locally without these keys.
GEMINI_API_KEY=
TMDB_API_KEY=
```

- `GEMINI_API_KEY` — enables `gemini-2.5-flash` shelf subtitles, insights, and
  **AI catalog expansion** (`POST /api/catalog/expand`, the **Expand with AI**
  button, or `py tools/expand_catalog_llm.py --count 12`).
- `TMDB_API_KEY` — enables `POST /api/sync/tmdb` live trending sync.

Never commit `.env`; it is gitignored. Keys are read at runtime via
`python-dotenv` and are never hardcoded.

### Grow the catalog with Gemini

1. Add `GEMINI_API_KEY=your-key` to `.env` and restart the server.
2. Open **AI Brain → Expand with AI** (asks for 12 titles), or run:

   ```bash
   py tools/expand_catalog_llm.py --count 24
   ```

   or call the API:

   ```bash
   curl -X POST "http://localhost:8000/api/catalog/expand?count=12"
   ```

Gemini returns candidates as strict JSON; LuminaStream then:

- rejects duplicates of existing titles and malformed entries,
- restricts `media_type`, `mood_tags` and `platforms` to the app's vocabulary,
- clamps year/rating and attaches a palette glow colour + trailer search link,
- inserts the accepted titles into SQLite and appends them to
  `backend/catalog_generated.json` so they survive future catalog rebuilds.

Candidates get generated SVG posters until real art is added. Without a key the
endpoint answers `{"status": "skipped", ...}` and nothing changes.

## API

| Route | Description |
| --- | --- |
| `GET /` | Frontend (`frontend/index.html` + `/static/*`) |
| `GET /health`, `GET /api/health` | Catalog/signal counts and which AI layers are active |
| `GET /api/shelves?seed=N&avoid=ID` | The five AI-curated shelves with match % and AI insights; `seed` rotates picks (default deterministic). The **AI Picked For Your Current Vibe** lead ignores match-% order and is drawn from the top 8 fresh candidates; `avoid` (the previous lead's id) guarantees a different title on the next refresh |
| `GET /api/moods` | The 12 AI mood categories (key, label, description, glow) |
| `GET /api/discover?mood=...&platform=...&strict=1&seed=N` | Mood/platform discovery, taste-ranked (strict = exact platform match, seed = shuffled ties) |
| `GET /api/media/{id}` | Title detail: `about` text, match %, AI insight, and top 6 cosine-similar titles |
| `GET /api/profile` | Live passive-learning summary for the AI Brain meters |
| `POST /api/signals` | Log a passive signal: `{"signal_type": "hover"\|"flip"\|"trailer_click"\|"mood_select", "media_id": 12, "mood": "mind-bending"}` |
| `DELETE /api/signals` | Reset the AI memory (clears all learned signals) |
| `POST /api/catalog/expand?count=12` | Ask Gemini for new titles, validate and add them (no-op `skipped` without a key) |
| `POST /api/sync/tmdb` | Optional TMDB trending sync (no-op without a key) |

## Notes

- **Offline-first:** posters, backdrops, and trailers load from external CDNs
  when online; if any URL fails, the UI falls back to a designed gradient
  typographic poster, and trailer links open YouTube search results. The API
  and recommender never depend on the network unless you configure live sync
  or a Gemini key.
- **No accounts:** signals are stored locally in SQLite as a single-user taste
  profile — learning is passive and decays over time, like real taste.
