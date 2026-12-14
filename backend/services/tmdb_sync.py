"""Layer 3: optional live TMDB synchronization.

Without TMDB_API_KEY (the default, offline mode) this is a graceful no-op and
the app runs entirely on the pre-seeded catalog. With a key, trending titles
are fetched and appended to the catalog, de-duplicated by title.
"""

import json
import os

import httpx
from dotenv import load_dotenv
from sqlalchemy.orm import Session

load_dotenv()

TMDB_BASE = "https://api.themoviedb.org/3"
_GLOW_CYCLE = ["#FF5A5F", "#F59E0B", "#2563EB", "#10B981"]


def _year_of(result: dict) -> int | None:
    date = result.get("release_date") or result.get("first_air_date") or ""
    try:
        return int(str(date)[:4])
    except ValueError:
        return None


def sync_trending(db: Session, limit: int = 10) -> dict:
    api_key = os.getenv("TMDB_API_KEY")
    if not api_key:
        return {
            "status": "skipped",
            "reason": "TMDB_API_KEY is not set in .env — running on the pre-seeded local catalog.",
            "synced": 0,
        }
    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.get(
                f"{TMDB_BASE}/trending/all/week",
                params={"api_key": api_key, "page": 1},
            )
            response.raise_for_status()
            results = response.json().get("results", [])
    except (
        Exception
    ) as exc:  # network down, bad key, TMDB outage -> never crash the app
        return {"status": "error", "reason": f"TMDB request failed: {exc}", "synced": 0}

    from backend.models import Media

    existing = {str(row[0]).lower() for row in db.query(Media.title).all()}
    added = 0
    for idx, result in enumerate(results):
        if added >= limit:
            break
        title = result.get("title") or result.get("name")
        if not title or title.lower() in existing:
            continue
        poster_path = result.get("poster_path") or ""
        backdrop_path = result.get("backdrop_path") or poster_path
        media_type = "Web Series" if result.get("media_type") == "tv" else "Movie"
        db.add(
            Media(
                title=title,
                year=_year_of(result),
                media_type=media_type,
                genres=json.dumps(["Trending", media_type]),
                synopsis=result.get("overview", ""),
                platforms=json.dumps(["TMDB"]),
                mood_tags=json.dumps(["trending", "boredom-buster"]),
                poster_url=f"https://image.tmdb.org/t/p/w500{poster_path}"
                if poster_path
                else "",
                iconic_backdrop_url=f"https://image.tmdb.org/t/p/w780{backdrop_path}"
                if backdrop_path
                else "",
                trailer_url=(
                    "https://www.youtube.com/results?search_query="
                    + title.replace(" ", "+")
                    + "+official+trailer"
                ),
                dominant_glow_color=_GLOW_CYCLE[idx % len(_GLOW_CYCLE)],
                rating=float(result.get("vote_average") or 7.0),
                language=result.get("original_language", "en"),
                country="Global",
            )
        )
        existing.add(title.lower())
        added += 1
    db.commit()
    return {
        "status": "ok",
        "reason": f"Synced {added} trending TMDB title(s).",
        "synced": added,
    }
