"""Build-time catalog enrichment (not imported by the app).

Uses the keyless, public TVmaze API (https://www.tvmaze.com/api) to fetch a
real poster + official summary for TV series, anime, K-dramas, and docs that
have a TVmaze entry. Writes backend/catalog_enrichment.json, which
seed_data.py merges so the app still runs 100% offline afterwards.

Usage:
  py tools/enrich_catalog.py            # full run (writes JSON + report)
  py tools/enrich_catalog.py --dry-run  # report only, no file written
"""

import argparse
import difflib
import html
import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.seed_data import SEED_TITLES  # noqa: E402

OUT = ROOT / "backend" / "catalog_enrichment.json"
UA = {
    "User-Agent": "LuminaStream/1.0 (local demo catalog enrichment)",
    "Accept": "application/json",
}
TVMAZE_SEARCH = "https://api.tvmaze.com/search/shows"


def norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def clean_summary(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def year_of(date_text: str) -> int | None:
    text = str(date_text or "")[:4]
    return int(text) if text.isdigit() else None


# Titles whose TVmaze namesake is a different property (verified wrong matches).
EXCLUDED = {"Titanic", "Arcane", "Soul"}


def pick_show(title: str, year: int | None, results: list[dict]):
    best = None
    for res in results:
        show = res.get("show") or {}
        name = show.get("name") or ""
        if not name:
            continue
        name_score = ratio(name, title)
        show_year = year_of(show.get("premiered") or "")
        delta = abs(show_year - year) if (year and show_year) else None
        confident = (name_score >= 0.92 and delta == 0) or (
            name_score >= 0.97 and delta is not None and delta <= 1
        )
        if not confident:
            continue
        score = name_score + (0.35 if delta == 0 else 0.12)
        if best is None or score > best[0]:
            best = (round(score, 2), show)
    return best


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", type=str, default="")
    args = parser.parse_args()

    titles = SEED_TITLES
    if args.only:
        wanted = {norm(x) for x in args.only.split("|")}
        titles = [t for t in titles if norm(t["title"]) in wanted]

    existing: dict = {}
    if OUT.exists():
        existing = json.loads(OUT.read_text("utf-8"))
    enriched: dict = dict(existing)

    strong, weak, misses = [], [], []

    with httpx.Client(timeout=20.0, headers=UA) as client:
        for index, item in enumerate(titles, 1):
            title, year = item["title"], item.get("year")
            try:
                res = client.get(TVMAZE_SEARCH, params={"q": title})
                results = res.json() if res.status_code == 200 else []
            except Exception:
                results = []
            time.sleep(0.15)

            # Review every plausible hit so low-confidence matches are visible.
            reviewed = []
            for entry in results[:4]:
                show = entry.get("show") or {}
                img = show.get("image") or {}
                reviewed.append(
                    {
                        "name": show.get("name"),
                        "year": year_of(show.get("premiered") or ""),
                        "score": round(ratio(show.get("name") or "", title), 2),
                        "img": bool(img.get("original") or img.get("medium")),
                    }
                )

            best = pick_show(title, year, results) if title not in EXCLUDED else None
            if not best:
                misses.append((title, year, reviewed))
                continue

            score, show = best
            image = show.get("image") or {}
            poster = image.get("original") or image.get("medium") or ""
            summary = clean_summary(show.get("summary") or "")
            if score < 0.97 or not poster:
                weak.append(
                    (
                        title,
                        year,
                        score,
                        show.get("name"),
                        year_of(show.get("premiered") or ""),
                        bool(poster),
                    )
                )
                continue

            enriched[title] = {
                "poster_url": poster,
                "about": summary,
                "source": f"TVmaze #{show.get('id')} — {show.get('url', '')}",
                "score": score,
            }
            strong.append(
                (
                    title,
                    show.get("name"),
                    year_of(show.get("premiered") or ""),
                    score,
                    len(summary),
                )
            )

    if not args.dry_run:
        OUT.write_text(
            json.dumps(enriched, indent=1, ensure_ascii=False), encoding="utf-8"
        )

    print(f"STRONG MATCHES: {len(strong)}")
    for row in strong:
        print("  OK ", row)
    print(f"\nNEEDS REVIEW: {len(weak)}")
    for row in weak:
        print("  ?? ", row)
    print(f"\nNO MATCH: {len(misses)}")
    for title, year, reviewed in misses:
        alt = (
            "; ".join(f"{r['name']} ({r['year']}) s={r['score']}" for r in reviewed[:2])
            or "-"
        )
        print(f"  --  {title} ({year})   [candidates: {alt}]")


if __name__ == "__main__":
    main()
