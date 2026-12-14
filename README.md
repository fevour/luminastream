# LuminaStream

**AI-first global movie, web series, and YouTube discovery** — a bright, well-lit
3D card-flip web app powered by a FastAPI backend, a Scikit-learn taste
recommender, and an optional Gemini-powered AI curator. It runs **100% offline**
out of the box on a pre-seeded catalog of 137 global titles across **12 AI mood
categories**; API keys are optional enhancements, never requirements.

Hover (or tap) any card to flip it in 3D: watch the trailer inline, read the
story, and see a one-line **AI Insight** explaining why it matches your vibe.
Behind the scenes, every hover, flip, trailer click, and mood pick is logged as
a weighted signal that continuously re-ranks your shelves.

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
- **Hero spotlight** — the #1 AI pick with dynamic ambient backlighting, a
  combobox autosuggest ("Tell AI your mood or vibe…"), a 🎲 **AI Surprise Me**
  button, and horizontal mood tabs.
- **Carousel shelves** — the five AI-curated shelves with scroll buttons. Picks
  rotate on every visit (`seed` query param): titles are shuffled within equal
  match-% bands, and shelves avoid repeating titles already featured in an
  earlier shelf, so the categories never look alike. The **Shuffle shelves**
  button requests a fresh rotation on demand.
- **3D tilt & flip cards** — `perspective: 1200px`; front shows the poster
  (geometric navy/pewter SVG-style fallback), OTT badge, ⭐ rating, and AI
  match %; the back flips onto a Prussion-navy glass backplate with the iconic
  scene, "▶ Watch Trailer", "More Like This", a 2-line synopsis, and an AI
  insight badge.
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
3. **Global Catalog & Optional Live Sync** (`backend/seed_data.py`, `backend/services/tmdb_sync.py`)
   137 pre-seeded titles (Hollywood, K-Dramas, anime, Indian cinema, European
   thrillers, motivational documentaries, YouTube originals) across Netflix,
   Disney+, Prime Video, Crunchyroll, and YouTube. The catalog is fingerprinted:
   whenever the seed changes, the SQLite tables are rebuilt automatically on
   startup so upgrades appear immediately. With `TMDB_API_KEY` set,
   `POST /api/sync/tmdb` appends live TMDB trending titles; without one it is
   a graceful no-op.

### Images & catalog enrichment

- **Posters**: TMDB CDN paths in `seed_data.py` plus TVmaze posters in
  `backend/catalog_enrichment.json` (generated once by `tools/enrich_catalog.py`
  from the keyless public TVmaze API — 56 verified matches, with false
  positives filtered out). 74 of 137 titles ship a real image URL.
- **Generated posters**: every title without a verified image gets a
  deterministic, per-title SVG poster (geometric navy/prussian/pewter art with
  the real title, year, type, and genres), so no card is ever a blank tile.
- **Long-form "about" text**: TVmaze official summaries for matched series and
  hand-written editorial blurbs in `backend/catalog_editorial.json` for the
  rest — all 137 titles have an `about` paragraph (avg ~280 chars) shown in the
  detail drawer and on the back of each card.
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
  seed_data.py             137-title global catalog seed
  services/
    ml_recommender.py      TF-IDF + cosine taste engine
    llm_curator.py         Gemini curator + zero-key fallback
    tmdb_sync.py           Optional TMDB trending sync
frontend/
  index.html               Shell: header, AI Brain popover, hero, combobox, tabs, drawer, modal, toasts
  styles.css               Oxford Navy & Mint Cream daylight system, glass, 3D tilt/flip, carousels, ambient glow
  app.js                   ES6 module: shelves, carousels, combobox, drawer, signals, modal, brain meters
data/                      SQLite DB (auto-created, gitignored)
```

## Setup & Run

```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

Then open <http://localhost:8000>. On Windows, use the `py` launcher if bare
`python` hits the Microsoft Store stub (e.g. `py -m pip install -r requirements.txt`,
`py -m uvicorn backend.main:app --reload --port 8000`).

### Verify the endpoints

```bash
python -c "from fastapi.testclient import TestClient; from backend.main import app; c = TestClient(app); assert c.get('/').status_code == 200; assert c.get('/api/shelves').status_code == 200; print('ALL CHECKS PASSED')"
```

## Optional API Keys (`.env`)

Copy `.env.example` to `.env` and fill in keys **only if you want the live
enhancements** — the app needs neither key to run:

```env
# OPTIONAL: App runs 100% offline/locally without these keys.
GEMINI_API_KEY=
TMDB_API_KEY=
```

- `GEMINI_API_KEY` — enables `gemini-2.5-flash` shelf subtitles and insights.
- `TMDB_API_KEY` — enables `POST /api/sync/tmdb` live trending sync.

Never commit `.env`; it is gitignored. Keys are read at runtime via
`python-dotenv` and are never hardcoded.

## API

| Route | Description |
| --- | --- |
| `GET /` | Frontend (`frontend/index.html` + `/static/*`) |
| `GET /health`, `GET /api/health` | Catalog/signal counts and which AI layers are active |
| `GET /api/shelves?seed=N` | The five AI-curated shelves with match % and AI insights; `seed` rotates picks (default deterministic) |
| `GET /api/moods` | The 12 AI mood categories (key, label, description, glow) |
| `GET /api/discover?mood=...&platform=...&strict=1&seed=N` | Mood/platform discovery, taste-ranked (strict = exact platform match, seed = shuffled ties) |
| `GET /api/media/{id}` | Title detail: `about` text, match %, AI insight, and top 6 cosine-similar titles |
| `GET /api/profile` | Live passive-learning summary for the AI Brain meters |
| `POST /api/signals` | Log a passive signal: `{"signal_type": "hover"\|"flip"\|"trailer_click"\|"mood_select", "media_id": 12, "mood": "mind-bending"}` |
| `DELETE /api/signals` | Reset the AI memory (clears all learned signals) |
| `POST /api/sync/tmdb` | Optional TMDB trending sync (no-op without a key) |

## Notes

- **Offline-first:** posters, backdrops, and trailers load from external CDNs
  when online; if any URL fails, the UI falls back to a designed gradient
  typographic poster, and trailer links open YouTube search results. The API
  and recommender never depend on the network unless you configure live sync
  or a Gemini key.
- **No accounts:** signals are stored locally in SQLite as a single-user taste
  profile — learning is passive and decays over time, like real taste.
