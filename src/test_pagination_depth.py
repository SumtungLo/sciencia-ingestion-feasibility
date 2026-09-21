"""
How DEEP can continuation_token paging go for one high-volume app?

`test_pagination.py` answered "does paging work at all" (1,000 reviews).
This answers the question that matters for recovering missed data: if a daily
fetch of N reviews doesn't reach far enough back, can we page down to the gap
and backfill it -- and is there a floor where the token stops working?

It pages Spotify newest-first with polite pacing and reports, per milestone:
  * cumulative unique reviews
  * how far back in time we have reached
  * whether the continuation token is still alive

Stops at TARGET_TOTAL, or earlier if the token dies or a page comes back empty.

Run:  ./.venv/bin/python src/test_pagination_depth.py
"""

from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

from google_play_scraper import Sort, reviews

APP_ID = "com.spotify.music"
TARGET_TOTAL = 10_000          # ceiling, so the test stays polite and bounded
PAGE_SIZE = 200
SLEEP_BETWEEN_PAGES = 2        # seconds; deliberately unhurried
LANG, COUNTRY = "en", "us"

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "pagination_depth_test.csv"


def to_utc(value):
    """Library returns naive LOCAL datetimes; reattach local zone -> UTC."""
    if not isinstance(value, datetime):
        return None
    return value.astimezone(timezone.utc)


def main() -> None:
    started_wall = datetime.now(timezone.utc)
    print(f"Depth test  app={APP_ID}  ceiling={TARGET_TOTAL}  page_size={PAGE_SIZE}")
    print(f"Started (UTC): {started_wall.isoformat()}")
    print("-" * 78)

    token = None
    seen_ids: set[str] = set()
    oldest_seen = newest_seen = None
    rows = []
    page_num = 0
    stop_reason = "reached ceiling"
    run_start = time.monotonic()

    while len(seen_ids) < TARGET_TOTAL:
        page_num += 1
        page_start = time.monotonic()
        try:
            result, token = reviews(
                APP_ID, lang=LANG, country=COUNTRY, sort=Sort.NEWEST,
                count=PAGE_SIZE, continuation_token=token,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"page {page_num:3d}  FAILED -> {type(exc).__name__}: {exc}")
            stop_reason = f"request failed: {type(exc).__name__}"
            break
        elapsed = time.monotonic() - page_start

        if not result:
            stop_reason = "empty page returned"
            print(f"page {page_num:3d}  returned 0 rows -- end of feed")
            break

        new_ids = [r["reviewId"] for r in result if r["reviewId"] not in seen_ids]
        seen_ids.update(r["reviewId"] for r in result)

        page_dates = [d for d in (to_utc(r.get("at")) for r in result) if d]
        if page_dates:
            page_oldest, page_newest = min(page_dates), max(page_dates)
            oldest_seen = page_oldest if oldest_seen is None else min(oldest_seen, page_oldest)
            newest_seen = page_newest if newest_seen is None else max(newest_seen, page_newest)

        span_hours = (newest_seen - oldest_seen).total_seconds() / 3600 if oldest_seen else 0
        rows.append({
            "page": page_num,
            "n_returned": len(result),
            "n_new": len(new_ids),
            "cumulative_unique": len(seen_ids),
            "oldest_reached_utc": oldest_seen.isoformat() if oldest_seen else "",
            "span_hours": round(span_hours, 2),
            "seconds": round(elapsed, 2),
            "token_alive": token is not None,
        })

        # Print every 5th page so the output stays readable.
        if page_num % 5 == 0 or page_num == 1:
            print(f"page {page_num:3d}  cumulative={len(seen_ids):6d}  "
                  f"oldest={oldest_seen:%Y-%m-%d %H:%M}Z  span={span_hours:8.1f}h "
                  f"({span_hours/24:6.1f}d)  {elapsed:5.2f}s")

        if token is None:
            stop_reason = "continuation token exhausted"
            break
        time.sleep(SLEEP_BETWEEN_PAGES)

    total = time.monotonic() - run_start
    print("-" * 78)
    print(f"Stopped because   : {stop_reason}")
    print(f"Pages             : {page_num}")
    print(f"Unique reviews    : {len(seen_ids)}  (duplicates across pages: "
          f"{sum(r['n_returned'] for r in rows) - len(seen_ids)})")
    if oldest_seen:
        span_h = (newest_seen - oldest_seen).total_seconds() / 3600
        print(f"Newest reached    : {newest_seen.isoformat()}")
        print(f"Oldest reached    : {oldest_seen.isoformat()}")
        print(f"Time span covered : {span_h:.1f}h  ({span_h/24:.1f} days)")
        if len(seen_ids):
            print(f"Density           : {len(seen_ids)/max(span_h,0.001):.1f} reviews/hour")
    print(f"Token still alive : {token is not None}")
    print(f"Wall time         : {total:.1f}s "
          f"(of which {max(page_num-1,0)*SLEEP_BETWEEN_PAGES}s deliberate sleep)")
    print(f"Request time only : {sum(r['seconds'] for r in rows):.1f}s")

    if rows:
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with OUT_PATH.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)
        print(f"Per-page detail -> {OUT_PATH.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
