"""CLI: grow the LuminaStream catalog with Gemini.

Requires GEMINI_API_KEY in .env (optional feature — the app runs fine without it).

Usage:
  py tools/expand_catalog_llm.py --count 12

Generated titles are validated, inserted into the local database, and appended
to backend/catalog_generated.json so they survive the next catalog rebuild.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.database import SessionLocal, init_db  # noqa: E402
from backend.services import catalog_ai  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Expand the LuminaStream catalog with Gemini."
    )
    parser.add_argument(
        "--count",
        type=int,
        default=12,
        help=f"titles to request (1-{catalog_ai.MAX_BATCH})",
    )
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        result = catalog_ai.expand_catalog(db, count=args.count)

    print(f"status: {result['status']}")
    if result.get("reason"):
        print("reason:", result["reason"])
    for title in result.get("added", []):
        print("  +", title)
    print("catalog total:", result.get("total"))
    if result["status"] == "error":
        sys.exit(1)


if __name__ == "__main__":
    main()
