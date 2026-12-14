"""Layer 1: content-based ML recommender (TF-IDF + cosine similarity).

Shapes: catalog documents -> TF-IDF matrix (n_titles, vocab); the user's
time-decayed taste vector is (1, vocab); cosine_similarity returns (1, n_titles).
Feature weights: mood_tags x3, genres + media_type x2, synopsis + platforms x1.
"""

import hashlib
import json
from datetime import datetime, timezone

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.models import Media, UserSignal

DECAY_HALF_LIFE_DAYS = 14.0  # a signal's influence halves every ~2 weeks
MAX_SIGNALS = 200  # recent signals considered when building the taste vector

_cache: dict = {"fingerprint": None, "vectorizer": None, "matrix": None, "items": []}


def build_feature_document(item: dict) -> str:
    """Weighted text document for one title (mood x3, genre/type x2, synopsis/platform x1)."""

    def clean(values) -> str:
        return " ".join(str(v).replace("-", " ") for v in values)

    mood_doc = clean(item.get("mood_tags", []))
    genre_type_doc = (
        clean(item.get("genres", [])) + " " + clean([item.get("media_type", "")])
    )
    body_doc = item.get("synopsis", "") + " " + clean(item.get("platforms", []))
    return f"{mood_doc} {mood_doc} {mood_doc} {genre_type_doc} {genre_type_doc} {body_doc}".strip()


def _fingerprint(items: list[dict]) -> str:
    payload = json.dumps(items, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def get_index(db: Session):
    """Fit (or reuse) the TF-IDF index over the whole catalog. Returns None if empty."""
    items = [
        row.to_dict() for row in db.scalars(select(Media).order_by(Media.id)).all()
    ]
    if not items:
        _cache.update(fingerprint=None, vectorizer=None, matrix=None, items=[])
        return None
    fingerprint = _fingerprint(items)
    if _cache["fingerprint"] != fingerprint:
        docs = [build_feature_document(item) for item in items]
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2), sublinear_tf=True, lowercase=True
        )
        matrix = vectorizer.fit_transform(docs)  # shape: (n_titles, vocab)
        _cache.update(
            fingerprint=fingerprint, vectorizer=vectorizer, matrix=matrix, items=items
        )
    return _cache


def _decay_factor(created_at: datetime | None, now: datetime) -> float:
    if created_at is None:
        return 1.0
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (now - created_at).total_seconds() / 86400.0)
    return 0.5 ** (age_days / DECAY_HALF_LIFE_DAYS)


def _weighted_terms(value: str, weight: int = 3) -> str:
    """Repeat a space-split phrase so its tokens are weighted in the TF-IDF query."""
    words = value.replace("-", " ").split()
    return " ".join(words * weight)


def build_taste_vector(db: Session, index: dict):
    """Time-decayed sum of vectors from recent UserSignals. None when no signals yet."""
    signals = db.scalars(
        select(UserSignal).order_by(desc(UserSignal.created_at)).limit(MAX_SIGNALS)
    ).all()
    if not signals:
        return None
    items = index["items"]
    row_by_id = {item["id"]: pos for pos, item in enumerate(items)}
    vocab_size = index["matrix"].shape[1]
    taste = np.zeros((1, vocab_size))
    now = datetime.now(timezone.utc)
    for signal in signals:
        weight = float(signal.weight) * _decay_factor(signal.created_at, now)
        if weight <= 0:
            continue
        if signal.media_id in row_by_id:
            taste += weight * index["matrix"][row_by_id[signal.media_id]].toarray()
        elif signal.mood:
            taste += (
                weight
                * index["vectorizer"]
                .transform([_weighted_terms(signal.mood)])
                .toarray()
            )
    if not np.linalg.norm(taste):
        return None
    return taste


def _mood_vector(index: dict, mood: str):
    vec = (
        index["vectorizer"].transform([_weighted_terms(mood)]).toarray()
    )  # shape: (1, vocab)
    return vec if np.linalg.norm(vec) else None


def _rating_norm(rating: float, low: float, high: float) -> float:
    if high <= low:
        return 0.5
    return max(0.0, min(1.0, (float(rating) - low) / (high - low)))


def _calibrated_blend(sims, items: list[dict]) -> list[float]:
    """Calibrated 0..1 fit score per item (percent = 62 + 36 * score).

    Raw TF-IDF cosine similarities are small (rarely above ~0.4), so the old
    formula compressed almost every result into a narrow 60-70% band. Fit is
    therefore relative: each title's cosine is measured against the best
    candidate for the same query, then blended with its normalised audience
    rating. Sorting and the displayed match % share this one score, so the
    order and the percentages always agree.
    """
    ratings = [float(item["rating"]) for item in items]
    r_low, r_high = min(ratings), max(ratings)
    peak = float(max(sims)) if sims is not None and len(sims) else 0.0
    scores: list[float] = []
    for pos, item in enumerate(items):
        rating_part = _rating_norm(item["rating"], r_low, r_high)
        if sims is not None and peak > 0:
            relative = max(0.0, float(sims[pos])) / peak
            blended = 0.78 * relative + 0.22 * rating_part
        else:
            blended = rating_part
        scores.append(blended)
    return scores


def _rank(db: Session, mood: str | None = None) -> list[dict]:
    """All catalog items ranked by taste/mood similarity, each with match_percent."""
    index = get_index(db)
    if index is None:
        return []
    query = build_taste_vector(db, index)
    if mood:
        mood_vec = _mood_vector(index, mood)
        if mood_vec is not None:
            query = mood_vec if query is None else query + mood_vec
    similarities = None
    if query is not None:
        similarities = cosine_similarity(
            query, index["matrix"]
        ).ravel()  # shape: (n_titles,)

    fit_scores = _calibrated_blend(similarities, index["items"])
    ranked = []
    for pos, item in enumerate(index["items"]):
        entry = dict(item)
        entry["_score"] = fit_scores[pos]
        entry["match_percent"] = int(round(62 + 36 * fit_scores[pos]))
        ranked.append(entry)
    ranked.sort(key=lambda e: (-e["_score"], -float(e["rating"]), e["title"]))
    return ranked


def rank_for_taste(db: Session) -> list[dict]:
    """Catalog re-ranked by the user's current taste vector (rating order if no signals)."""
    return [
        {k: v for k, v in item.items() if not k.startswith("_")} for item in _rank(db)
    ]


def _norm_tag(value: str) -> str:
    return "-".join(value.strip().lower().replace("_", " ").split())


def discover(
    db: Session, mood: str | None = None, platform: str | None = None, limit: int = 24
) -> list[dict]:
    """Mood/platform discovery. Mood-tag matches lead; otherwise falls back to full ranking."""
    ranked = _rank(db, mood=mood)
    if platform:
        wanted = platform.strip().lower()
        by_platform = [
            i
            for i in ranked
            if any(p.strip().lower() == wanted for p in i.get("platforms", []))
        ]
        if by_platform:
            ranked = by_platform
    if mood:
        wanted = _norm_tag(mood)
        by_mood = [
            i
            for i in ranked
            if any(
                _norm_tag(tag) in wanted or wanted in _norm_tag(tag)
                for tag in i.get("mood_tags", [])
            )
        ]
        if by_mood:
            ranked = by_mood
    results = [
        {k: v for k, v in item.items() if not k.startswith("_")}
        for item in ranked[:limit]
    ]
    return results
