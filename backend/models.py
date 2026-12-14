"""SQLAlchemy models for LuminaStream: catalog titles, passive signals, metadata."""

import json
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base

# Passive behavioral signals and their fixed server-side weights (AI_ARCHITECTURE.md).
SIGNAL_WEIGHTS: dict[str, float] = {
    "hover": 1.0,  # card hovered > 800ms
    "flip": 2.5,  # 3D backside inspected
    "trailer_click": 4.0,  # trailer opened
    "mood_select": 3.0,  # AI mood pill / prompt used
}


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


class Meta(Base):
    """Small key/value store (e.g. catalog fingerprint for auto-rebuilds)."""

    __tablename__ = "meta"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class Media(Base):
    __tablename__ = "media"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    media_type: Mapped[str] = mapped_column(String(64), nullable=False, default="Movie")
    genres: Mapped[str] = mapped_column(Text, nullable=False, default="[]")  # JSON list
    synopsis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    about: Mapped[str] = mapped_column(Text, nullable=False, default="")
    platforms: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]"
    )  # JSON list
    mood_tags: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]"
    )  # JSON list
    poster_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    iconic_backdrop_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    trailer_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dominant_glow_color: Mapped[str] = mapped_column(
        String(16), nullable=False, default="#FF5A5F"
    )
    rating: Mapped[float] = mapped_column(Float, nullable=False, default=7.0)
    language: Mapped[str] = mapped_column(String(64), nullable=False, default="English")
    country: Mapped[str] = mapped_column(String(64), nullable=False, default="USA")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "year": self.year,
            "media_type": self.media_type,
            "genres": _parse_json_list(self.genres),
            "synopsis": self.synopsis,
            "about": self.about or self.synopsis,
            "platforms": _parse_json_list(self.platforms),
            "mood_tags": _parse_json_list(self.mood_tags),
            "poster_url": self.poster_url,
            "iconic_backdrop_url": self.iconic_backdrop_url,
            "trailer_url": self.trailer_url,
            "dominant_glow_color": self.dominant_glow_color,
            "rating": round(float(self.rating), 1),
            "language": self.language,
            "country": self.country,
        }


class UserSignal(Base):
    __tablename__ = "user_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    media_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("media.id"), nullable=True, index=True
    )
    signal_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    mood: Mapped[str | None] = mapped_column(String(128), nullable=True)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "media_id": self.media_id,
            "signal_type": self.signal_type,
            "mood": self.mood,
            "weight": self.weight,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
