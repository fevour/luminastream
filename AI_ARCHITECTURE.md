# LuminaStream AI & ML Architecture

LuminaStream operates on a **three-layer autonomous intelligence pipeline** designed to adapt to user preferences through passive behavioral signals without requiring manual filtering or mandatory API keys.

## 1. Layer 1: Content-Based ML Engine (`backend/services/ml_recommender.py`)
- **Algorithm:** TF-IDF Vectorization (`TfidfVectorizer`) + Cosine Similarity (`cosine_similarity`) via `scikit-learn`.
- **Feature Representation:** Each title in the global catalog is encoded as a weighted text-feature document combining:
  - `mood_tags` (3x weight — e.g., `boredom-buster`, `pure-motivation`, `mind-bending`)
  - `genres` & `media_type` (2x weight — e.g., `Web Series`, `YouTube Series`, `Sci-Fi`, `Documentary`)
  - `synopsis` & `platforms` (1x weight)
- **Real-Time Implicit Behavioral Adaptation:**
  - Every passive interaction logs a weighted `UserSignal` in SQLite:
    - `hover` (card hovered > 800ms): `+1.0`
    - `flip` (3D backside inspected): `+2.5`
    - `trailer_click` (trailer opened): `+4.0`
    - `mood_select` (AI mood pill or prompt used): `+3.0`
  - The recommender computes a **time-decayed User Taste Vector** from the user's recent signal history and re-ranks all shelves dynamically on every page refresh.

## 2. Layer 2: Autonomous LLM Curator (`backend/services/llm_curator.py`)
- **Primary Mode (Optional Key):** Connects to `gemini-2.5-flash` via the official `google-genai` SDK when `GEMINI_API_KEY` is present in `.env`. Generates dynamic shelf headlines, natural-language vibe matching, and 1-sentence personalized explanations for why each movie fits the user's mood.
- **Zero-Key Fallback Mode:** When no API key is configured, an intelligent rule-and-similarity curator synthesizes contextual AI insights directly from the TF-IDF feature weights and mood tags so the UI remains 100% functional out of the box.

## 3. Layer 3: Global Catalog & Optional Live Sync (`backend/services/tmdb_sync.py`)
- **Out-of-the-Box Seed (`backend/seed_data.py`):** Ships with 218 curated global movies, web series, anime, documentaries, and YouTube series across Netflix, Disney+, Prime Video, Crunchyroll, Apple TV+, SonyLIV, and YouTube.
- **Optional LLM Expansion (`backend/services/catalog_ai.py`):** With `GEMINI_API_KEY` set, `POST /api/catalog/expand` (or `tools/expand_catalog_llm.py`) asks `gemini-2.5-flash` for new real titles, validates/dedupes them, inserts them into SQLite, and appends them to `backend/catalog_generated.json`. Without a key it is a graceful no-op.
- **Optional Live Expansion:** Adding `TMDB_API_KEY` to `.env` unlocks live synchronization with The Movie Database (TMDB) v3 API for real-time global trending releases and regional OTT watch-provider links.
