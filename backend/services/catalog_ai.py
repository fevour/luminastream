"""LLM-powered catalog expansion (Gemini — optional).

`POST /api/catalog/expand` asks gemini-2.5-flash for new, real, well-known titles
that are not yet in the catalog. Every candidate is validated strictly
(real schema, known moods/platforms, dedupe, reasonable year/rating), inserted
into SQLite, and appended to backend/catalog_generated.json so it survives the
next catalog rebuild.

Without GEMINI_API_KEY this is a graceful no-op (status "skipped") and the app
keeps working offline on the curated catalog.
"""

import hashlib
import importlib
import json
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

from backend.services.llm_curator import MOOD_CATEGORIES

load_dotenv()

GEMINI_MODEL = "gemini-2.5-flash"
MAX_BATCH = 24
GENERATED_PATH = Path(__file__).resolve().parent.parent / "catalog_generated.json"

MOOD_KEYS = [m["key"] for m in MOOD_CATEGORIES]
MEDIA_TYPES = ["Movie", "Web Series", "Anime", "Documentary", "YouTube Series"]
PLATFORMS = [
    "Netflix",
    "Disney+",
    "Prime Video",
    "YouTube",
    "Crunchyroll",
    "Apple TV+",
    "SonyLIV",
]
PALETTE_GLOWS = ["#134074", "#13315c", "#8da9c4", "#0b2545"]  # current palette only


def gemini_enabled() -> bool:
    return bool(os.getenv("GEMINI_API_KEY"))


def _slug(value: str) -> str:
    return " ".join(str(value or "").lower().split())


def _prompt(count: int, existing_titles: list[str]) -> str:
    existing = ", ".join(sorted(existing_titles, key=str.lower))
    return (
        "You are the catalog curator for LuminaStream, a global movie / web series / anime / "
        "documentary / YouTube discovery app. Suggest genuinely released, widely known titles "
        f"that are NOT already in the catalog. Return ONLY a JSON array of {count} objects, each with keys:\n"
        '  "title" (string), "year" (integer), "media_type" (one of '
        + json.dumps(MEDIA_TYPES)
        + "),\n"
        '  "genres" (array of 1-3 strings), "synopsis" (1-2 sentences), "about" (2-3 sentences of context),\n'
        '  "platforms" (array of 1-2 from ' + json.dumps(PLATFORMS) + "),\n"
        '  "mood_tags" (array of 1-3 from ' + json.dumps(MOOD_KEYS) + "),\n"
        '  "rating" (number 6.5-9.5), "language" (string), "country" (string).\n'
        "Rules: only real titles; vary countries, decades, media types and platforms; spread across "
        "all mood tags; no commentary and no markdown outside the JSON.\n"
        f"Titles already in the catalog (never repeat these): {existing}"
    )


def _ask_gemini(count: int, existing_titles: list[str]) -> str:
    """One Gemini call returning raw JSON text. Raises on transport/auth errors."""
    from google import genai  # lazy import: package may be absent offline

    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=_prompt(count, existing_titles),
        config={"response_mime_type": "application/json", "temperature": 0.9},
    )
    return getattr(response, "text", "") or ""


def _parse_json_array(text: str) -> list:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    start, end = cleaned.find("["), cleaned.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        data = json.loads(cleaned[start : end + 1])
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def _canonical(value: str, allowed: list[str]) -> str | None:
    wanted = _slug(value)
    for option in allowed:
        if _slug(option) == wanted:
            return option
    return None


def normalize_candidate(raw: dict, existing_slugs: set[str]) -> dict | None:
    """Validate and sanitize one Gemini suggestion. Returns None when unusable."""
    if not isinstance(raw, dict):
        return None
    title = " ".join(str(raw.get("title") or "").split())
    if len(title) < 2 or len(title) > 120 or _slug(title) in existing_slugs:
        return None

    media_type = _canonical(raw.get("media_type", ""), MEDIA_TYPES) or "Movie"

    year = raw.get("year")
    try:
        year = int(year)
        if not 1900 <= year <= 2035:
            year = None
    except (TypeError, ValueError):
        year = None

    genres_raw = raw.get("genres") if isinstance(raw.get("genres"), list) else []
    genres = [str(g).strip() for g in genres_raw if str(g).strip()][:3] or ["Drama"]

    synopsis = " ".join(str(raw.get("synopsis") or "").split())[:420]
    if len(synopsis) < 20:
        return None
    about = " ".join(str(raw.get("about") or "").split())[:900] or synopsis

    platforms_raw = (
        raw.get("platforms") if isinstance(raw.get("platforms"), list) else []
    )
    platforms: list[str] = []
    for entry in platforms_raw:
        canonical = _canonical(str(entry), PLATFORMS)
        if canonical and canonical not in platforms:
            platforms.append(canonical)
    if not platforms:
        return None

    moods_raw = raw.get("mood_tags") if isinstance(raw.get("mood_tags"), list) else []
    moods: list[str] = []
    for entry in moods_raw:
        canonical = _canonical(str(entry), MOOD_KEYS)
        if canonical and canonical not in moods:
            moods.append(canonical)
    if not moods:
        moods = ["boredom-buster"]

    try:
        rating = round(max(5.0, min(9.8, float(raw.get("rating")))), 1)
    except (TypeError, ValueError):
        rating = 7.5

    language = " ".join(str(raw.get("language") or "English").split())[:40] or "English"
    country = " ".join(str(raw.get("country") or "USA").split())[:40] or "USA"

    digest = hashlib.sha256(title.lower().encode("utf-8")).digest()
    glow = PALETTE_GLOWS[digest[0] % len(PALETTE_GLOWS)]
    trailer = "https://www.youtube.com/results?search_query=" + quote_plus(
        f"{title} {year or ''} official trailer".strip()
    )
    return {
        "title": title,
        "year": year,
        "media_type": media_type,
        "genres": genres,
        "synopsis": synopsis,
        "about": about,
        "platforms": platforms,
        "mood_tags": moods,
        "poster_url": "",
        "iconic_backdrop_url": "",
        "trailer_url": trailer,
        "dominant_glow_color": glow,
        "rating": rating,
        "language": language,
        "country": country,
    }


def _catalog_size(db) -> int:
    from backend.models import Media

    return int(db.query(Media).count())


def _sync_fingerprint(db) -> None:
    """Record the new catalog fingerprint so the next startup does not rebuild
    the tables (which would wipe the user's taste signals)."""
    from backend import seed_data
    from backend.database import _catalog_fingerprint
    from backend.models import Meta

    importlib.reload(seed_data)
    fingerprint = _catalog_fingerprint(seed_data.SEED_TITLES)
    meta = db.get(Meta, "catalog_version")
    if meta is None:
        db.add(Meta(key="catalog_version", value=fingerprint))
    else:
        meta.value = fingerprint
    db.commit()


def expand_catalog(db, count: int = 12, persist_path: Path | None = None) -> dict:
    """Generate up to `count` new titles with Gemini and store them.

    Returns {"status": "ok"|"skipped"|"error", ...}. Never raises for missing
    keys or provider errors so the API stays responsive offline.
    """
    from backend.models import Media

    if not gemini_enabled():
        return {
            "status": "skipped",
            "reason": "GEMINI_API_KEY is not set in .env — add a key to let Gemini grow the catalog.",
            "added": [],
            "total": _catalog_size(db),
        }

    count = max(1, min(MAX_BATCH, int(count)))
    existing_titles = [row[0] for row in db.query(Media.title).all()]
    existing_slugs = {_slug(title) for title in existing_titles}

    try:
        raw_text = _ask_gemini(count, existing_titles)
    except Exception as exc:  # network down / bad key / quota -> graceful error
        return {
            "status": "error",
            "reason": f"Gemini request failed: {exc}",
            "added": [],
            "total": len(existing_titles),
        }

    raw_items = _parse_json_array(raw_text)
    accepted: list[dict] = []
    for raw in raw_items:
        candidate = normalize_candidate(raw, existing_slugs)
        if candidate is None:
            continue
        existing_slugs.add(_slug(candidate["title"]))
        accepted.append(candidate)
        if len(accepted) >= count:
            break

    if not accepted:
        return {
            "status": "error",
            "reason": "Gemini returned no valid new titles. Try again.",
            "added": [],
            "total": len(existing_titles),
        }

    target = Path(persist_path) if persist_path else GENERATED_PATH
    stored: dict = {}
    if target.exists():
        try:
            stored = json.loads(target.read_text(encoding="utf-8"))
        except ValueError:
            stored = {}
    for candidate in accepted:
        db.add(
            Media(
                title=candidate["title"],
                year=candidate["year"],
                media_type=candidate["media_type"],
                genres=json.dumps(candidate["genres"]),
                synopsis=candidate["synopsis"],
                about=candidate["about"],
                platforms=json.dumps(candidate["platforms"]),
                mood_tags=json.dumps(candidate["mood_tags"]),
                poster_url=candidate["poster_url"],
                iconic_backdrop_url=candidate["iconic_backdrop_url"],
                trailer_url=candidate["trailer_url"],
                dominant_glow_color=candidate["dominant_glow_color"],
                rating=candidate["rating"],
                language=candidate["language"],
                country=candidate["country"],
            )
        )
        stored[candidate["title"]] = candidate
    db.commit()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(stored, indent=1, ensure_ascii=False), encoding="utf-8"
    )

    if persist_path is None:
        _sync_fingerprint(db)

    return {
        "status": "ok",
        "added": [c["title"] for c in accepted],
        "ignored": max(0, len(raw_items) - len(accepted)),
        "total": _catalog_size(db),
    }
