"""LuminaStream FastAPI application.

Serves the bright 3D card-flip frontend at `/` and the AI discovery API:
GET  /api/shelves                      AI-curated shelves (taste re-ranked)
GET  /api/discover?mood=&platform=    Mood/platform discovery
GET  /api/media/{id}                   Single title detail
POST /api/signals                     Passive behavioral signal (hover/flip/...)
POST /api/sync/tmdb                   Optional TMDB live sync (no key = no-op)

Runs 100% offline on the pre-seeded catalog; GEMINI_API_KEY / TMDB_API_KEY in
.env only enrich results. The SQLite DB is auto-created and seeded on import
so the app works under a bare TestClient as well as under uvicorn.
"""

import random
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.database import BASE_DIR, get_db, init_db
from backend.models import SIGNAL_WEIGHTS, Media, UserSignal
from backend.services import catalog_ai, llm_curator, ml_recommender, tmdb_sync

load_dotenv()

FRONTEND_DIR = BASE_DIR / "frontend"
INDEX_FILE = FRONTEND_DIR / "index.html"

# Auto-create + seed ./data/luminastream.db at import time (idempotent).
init_db()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="LuminaStream", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SignalIn(BaseModel):
    signal_type: Literal["hover", "flip", "trailer_click", "mood_select"]
    media_id: int | None = None
    mood: str | None = None


def _norm(value: str) -> str:
    return "-".join(value.strip().lower().replace("_", " ").split())


def _has_tag(item: dict, tag: str) -> bool:
    wanted = _norm(tag)
    return any(_norm(str(t)) == wanted for t in item.get("mood_tags", []))


def _by_rating(items: list[dict], limit: int = 12) -> list[dict]:
    return sorted(items, key=lambda i: (-float(i["rating"]), i["title"]))[:limit]


def _shuffle_bands(items: list[dict], rng: random.Random) -> list[dict]:
    """Order by match-% level but shuffle within equal-% bands.

    Keeps percentages non-increasing down the shelf while varying the order
    each refresh (e.g. tied 95% picks swap places).
    """
    bands: dict[int, list[dict]] = {}
    for item in items:
        bands.setdefault(int(item.get("match_percent", 0)), []).append(item)
    ordered: list[dict] = []
    for pct in sorted(bands, reverse=True):
        band = bands[pct]
        rng.shuffle(band)
        ordered.extend(band)
    return ordered


def _pick_shelf(
    pool: list[dict], limit: int, used: set[int], rng: random.Random
) -> list[dict]:
    """Pick a shelf's titles, preferring ones not already featured this refresh.

    `pool` is already ranked by fit; bands are shuffled so each seed surfaces a
    different mix from the top similarity tiers, and titles shown in an earlier
    shelf are only reused when the pool runs short.
    """
    ordered = _shuffle_bands(pool, rng)
    fresh = [item for item in ordered if item["id"] not in used]
    repeats = [item for item in ordered if item["id"] in used]
    chosen = (fresh + repeats)[:limit]
    # Repeats can land after lower-% fresh picks; re-sort on match % (stable,
    # so the shuffled order inside each equal-% band is preserved).
    chosen.sort(key=lambda item: -int(item.get("match_percent", 0)))
    used.update(item["id"] for item in chosen)
    return chosen


def _shelf(key: str, title: str, items: list[dict], mood: str | None = None) -> dict:
    enriched = llm_curator.enrich_items([dict(i) for i in items], mood=mood)
    return {
        "key": key,
        "title": title,
        "subtitle": llm_curator.shelf_subtitle(key, mood=mood),
        "items": enriched,
    }


@app.get("/")
def root():
    return FileResponse(INDEX_FILE)


@app.get("/api/moods")
def moods():
    return {
        "count": len(llm_curator.MOOD_CATEGORIES),
        "moods": llm_curator.MOOD_CATEGORIES,
    }


@app.get("/health")
@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(Media)) or 0
    return {
        "status": "ok",
        "titles": int(count),
        "moods": len(llm_curator.MOOD_CATEGORIES),
        "signals": int(db.scalar(select(func.count()).select_from(UserSignal)) or 0),
        "gemini_enabled": llm_curator.gemini_enabled(),
        "tmdb_enabled": tmdb_sync_has_key(),
    }


def tmdb_sync_has_key() -> bool:
    import os

    return bool(os.getenv("TMDB_API_KEY"))


LEAD_ROTATION_POOL = 8  # top fresh picks the AI-vibe lead can rotate through


@app.get("/api/shelves")
def shelves(
    seed: int | None = Query(default=None),
    avoid: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """AI-curated shelves. Pass `seed` for a fresh (but reproducible) shuffle:
    each page load gets a different rotation of top picks, and shelves avoid
    repeating the same titles so the categories don't all look alike.

    The lead of "AI Picked For Your Current Vibe" deliberately ignores match-%
    order: it is drawn at random from the top fresh candidates so the spotlight
    changes on every refresh. `avoid` (the previously shown lead id) guarantees
    the next lead is a different title.
    """
    chosen_seed = seed if seed is not None else 0
    rng = random.Random(chosen_seed)
    ranked = ml_recommender.rank_for_taste(db)
    used: set[int] = set()
    series_pool = [i for i in ranked if i.get("media_type") != "Movie"]
    result = {
        "seed": chosen_seed,
        "shelves": [
            _shelf(
                "bored",
                "If You Are Bored, Watch This",
                _pick_shelf(
                    [i for i in ranked if _has_tag(i, "boredom-buster")],
                    12,
                    used,
                    rng,
                ),
                mood="boredom-buster",
            ),
            _shelf(
                "motivation",
                "If You Want Pure Motivation, Watch This",
                _pick_shelf(
                    [i for i in ranked if _has_tag(i, "pure-motivation")],
                    12,
                    used,
                    rng,
                ),
                mood="pure-motivation",
            ),
            _shelf(
                "ai_vibe",
                "AI Picked For Your Current Vibe",
                _ai_vibe_pick(ranked, used, rng, avoid),
            ),
            _shelf(
                "blockbusters",
                "Global OTT Blockbusters",
                _pick_shelf(_by_rating(ranked, 45), 12, used, rng),
            ),
            _shelf(
                "binge_series",
                "Binge-Worthy Web & YouTube Series",
                _pick_shelf(_by_rating(series_pool, 45), 12, used, rng),
            ),
        ],
    }
    return result


def _ai_vibe_pick(
    ranked: list[dict], used: set[int], rng: random.Random, avoid: int | None
) -> list[dict]:
    """Random lead from the top fresh candidates, then 11 more matches by fit."""
    fresh = [item for item in ranked if item["id"] not in used]
    if avoid is not None and len(fresh) > 1:
        fresh = [item for item in fresh if item["id"] != avoid]
    lead_pool = fresh[:LEAD_ROTATION_POOL]
    lead = rng.choice(lead_pool) if lead_pool else None
    if lead is None:
        return _pick_shelf(ranked, 12, used, rng)
    used.add(lead["id"])
    pool = [item for item in ranked if item["id"] != lead["id"]]
    rest = _pick_shelf(pool, 11, used, rng)
    return [lead] + rest


@app.get("/api/discover")
def discover(
    mood: str | None = Query(default=None),
    platform: str | None = Query(default=None),
    strict: bool = Query(default=False),
    seed: int | None = Query(default=None),
    limit: int = Query(default=24, ge=1, le=100),
    db: Session = Depends(get_db),
):
    # The ML layer falls back to the full ranking when a filter has no hits.
    # In strict mode (explicit platform filtering in the UI) we honor the
    # platform exactly, so "no matches" surfaces as an honest empty state.
    results = ml_recommender.discover(
        db,
        mood=mood,
        platform=platform,
        limit=100 if (strict or seed is not None) else limit,
    )
    if strict:
        wanted = (platform or "").strip().lower()
        if wanted:
            results = [
                item
                for item in results
                if any(
                    str(p).strip().lower() == wanted for p in item.get("platforms", [])
                )
            ]
    if seed is not None:
        # Fresh rotation among equal-match tiers, highest percentages still first.
        results = _shuffle_bands(results, random.Random(seed))
    results = results[:limit]
    enriched = llm_curator.enrich_items(results, mood=mood)
    return {
        "mood": mood,
        "platform": platform,
        "strict": strict,
        "seed": seed,
        "count": len(enriched),
        "results": enriched,
    }


@app.get("/api/media/{media_id}")
def media_detail(media_id: int, db: Session = Depends(get_db)):
    media = db.get(Media, media_id)
    if media is None:
        raise HTTPException(status_code=404, detail=f"Media {media_id} not found")
    item = media.to_dict()
    match_percent = None
    for candidate in ml_recommender.rank_for_taste(db):
        if candidate["id"] == media_id:
            match_percent = candidate.get("match_percent")
            break
    if match_percent is not None:
        item["match_percent"] = match_percent
    llm_curator.enrich_items([item])
    item["similar"] = _similar_items(db, media_id, limit=6)
    return item


def _similar_items(db: Session, media_id: int, limit: int = 6) -> list[dict]:
    """Top cosine-similarity neighbours from the existing TF-IDF index (no retrain)."""
    index = ml_recommender.get_index(db)
    if not index or not index["items"]:
        return []
    ids = [entry["id"] for entry in index["items"]]
    if media_id not in ids:
        return []
    position = ids.index(media_id)
    scores = cosine_similarity(index["matrix"][position], index["matrix"]).ravel()
    peak = float(scores.max()) if len(scores) else 0.0
    candidates = []
    for idx in range(len(ids)):
        if ids[idx] == media_id:
            continue
        entry = dict(index["items"][idx])
        relative = max(0.0, float(scores[idx])) / peak if peak > 0 else 0.0
        rating_part = max(0.0, min(1.0, (float(entry["rating"]) - 7.0) / 2.5))
        fit = 0.82 * relative + 0.18 * rating_part
        entry["match_percent"] = int(round(62 + 36 * fit))
        candidates.append((fit, entry))
    candidates.sort(
        key=lambda pair: (-pair[0], -float(pair[1]["rating"]), pair[1]["title"])
    )
    similar = [entry for _, entry in candidates[:limit]]
    return llm_curator.enrich_items(similar)


@app.post("/api/signals", status_code=201)
def create_signal(payload: SignalIn, db: Session = Depends(get_db)):
    if payload.media_id is not None and db.get(Media, payload.media_id) is None:
        raise HTTPException(
            status_code=404, detail=f"Media {payload.media_id} not found"
        )
    signal = UserSignal(
        media_id=payload.media_id,
        signal_type=payload.signal_type,
        mood=payload.mood,
        weight=SIGNAL_WEIGHTS[payload.signal_type],
    )
    db.add(signal)
    db.commit()
    db.refresh(signal)
    return {"status": "ok", "signal": signal.to_dict(), "weights": SIGNAL_WEIGHTS}


@app.post("/api/catalog/expand")
def expand_catalog(
    count: int = Query(default=12, ge=1, le=catalog_ai.MAX_BATCH),
    db: Session = Depends(get_db),
):
    """Ask Gemini for new titles and insert the validated ones into the catalog.

    Without GEMINI_API_KEY this returns 200 with status "skipped" and the
    curated catalog is untouched.
    """
    return catalog_ai.expand_catalog(db, count=count)


@app.post("/api/sync/tmdb")
def sync_tmdb(db: Session = Depends(get_db)):
    return tmdb_sync.sync_trending(db)


def _top_scores(scores: dict[str, float], limit: int = 4) -> list[dict]:
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    peak = ranked[0][1] if ranked else 1.0
    return [
        {
            "name": name,
            "score": round(value, 1),
            "percent": int(round(100 * value / peak)),
        }
        for name, value in ranked
    ]


@app.get("/api/profile")
def profile(db: Session = Depends(get_db)):
    """Live passive-learning summary for the AI Brain popover."""
    signals = db.scalars(
        select(UserSignal).order_by(desc(UserSignal.created_at)).limit(200)
    ).all()
    media = {row.id: row.to_dict() for row in db.scalars(select(Media)).all()}
    genre_scores: dict[str, float] = {}
    mood_scores: dict[str, float] = {}
    total_weight = 0.0
    for signal in signals:
        weight = float(signal.weight)
        total_weight += weight
        item = media.get(signal.media_id) if signal.media_id is not None else None
        if item is None:
            if signal.mood:
                mood_scores[signal.mood] = mood_scores.get(signal.mood, 0.0) + weight
            continue
        for genre in item["genres"]:
            genre_scores[genre] = genre_scores.get(genre, 0.0) + weight
        for tag in item["mood_tags"]:
            mood_scores[tag] = mood_scores.get(tag, 0.0) + weight
    return {
        "signal_count": len(signals),
        "learned_weight": round(total_weight, 1),
        "active_catalog": len(media),
        "top_genres": _top_scores(genre_scores),
        "top_moods": _top_scores(mood_scores),
    }


@app.delete("/api/signals")
def reset_signals(db: Session = Depends(get_db)):
    deleted = db.query(UserSignal).delete()
    db.commit()
    return {"status": "ok", "deleted": int(deleted)}


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
