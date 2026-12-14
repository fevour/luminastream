"""SQLite database setup, session handling, and auto-reseeding catalog store.

The catalog is fingerprinted from the seed data: whenever the seed changes (new
titles, moods, colors, etc.), `init_db` transparently rebuilds the media table
so upgraded catalogs appear immediately without manual DB deletion.
"""

import hashlib
import json
from pathlib import Path

from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "luminastream.db"
DATABASE_URL = f"sqlite:///{DB_PATH.as_posix()}"


class Base(DeclarativeBase):
    pass


engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _media_row(data: dict):
    from backend.models import Media

    return Media(
        title=data["title"],
        year=data.get("year"),
        media_type=data.get("media_type", "Movie"),
        genres=json.dumps(data.get("genres", [])),
        synopsis=data.get("synopsis", ""),
        about=data.get("about", ""),
        platforms=json.dumps(data.get("platforms", [])),
        mood_tags=json.dumps(data.get("mood_tags", [])),
        poster_url=data.get("poster_url", ""),
        iconic_backdrop_url=data.get("iconic_backdrop_url", ""),
        trailer_url=data.get("trailer_url", ""),
        dominant_glow_color=data.get("dominant_glow_color", "#FF5A5F"),
        rating=float(data.get("rating", 7.0)),
        language=data.get("language", "English"),
        country=data.get("country", "USA"),
    )


def _catalog_fingerprint(titles: list[dict]) -> str:
    payload = json.dumps(titles, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def init_db() -> int:
    """Create tables and seed the global catalog.

    Auto-rebuilds the media table when the seed fingerprint changes (or the DB
    is empty), so new titles/moods appear immediately. Returns the number of
    seeded rows (0 when the catalog is already current).
    """
    from backend.models import Media, Meta, UserSignal
    from backend.seed_data import SEED_TITLES

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        fingerprint = _catalog_fingerprint(SEED_TITLES)
        stored = db.scalar(select(Meta.value).where(Meta.key == "catalog_version"))
        count = db.scalar(select(func.count()).select_from(Media)) or 0
        if stored == fingerprint and count > 0:
            return 0
        # Catalog (or its schema) changed: rebuild tables from scratch so new
        # columns/titles/moods appear immediately. Taste signals reset with the catalog.
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        db.add_all([_media_row(item) for item in SEED_TITLES])
        db.add(Meta(key="catalog_version", value=fingerprint))
        db.commit()
        return len(SEED_TITLES)
    finally:
        db.close()
