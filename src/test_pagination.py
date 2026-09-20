"""
One-off check: can we page past a single request using continuation_token, and
how long does 1000 reviews take?

The main fetch script only pulls one page of 200 per app. For a real pipeline we
would need deeper history, so this script walks the continuation token for one
high-volume app and reports:
  * whether each page returned rows
  * how long each page took
  * whether any reviewId was returned twice across pages (a sign of unstable
    paging, which would corrupt a pipeline that assumes pages don't overlap)

It writes a small per-page summary to data/pagination_test.csv. It deliberately
does NOT write the 1000 reviews into data/samples/, so the sample files stay
small and check_repeatability.py keeps comparing like with like.

Run:  ./.venv/bin/python src/test_pagination.py
"""

from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

from google_play_scraper import Sort, reviews

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

APP_ID = "com.spotify.music"   # high-volume app, so 1000 reviews definitely exist
TARGET_TOTAL = 1000            # how many reviews to accumulate
PAGE_SIZE = 200                # rows requested per page
SLEEP_BETWEEN_PAGES = 2        # seconds between page requests
LANG, COUNTRY = "en", "us"

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "pagination_test.csv"


def main() -> None:
    started_utc = datetime.now(timezone.utc)
    print(f"Pagination test  app={APP_ID}  target={TARGET_TOTAL}  page_size={PAGE_SIZE}")
    print(f"Started (UTC): {started_utc.isoformat()}")
    print("-" * 78)

    token = None               # None on the first call; the API returns the next one
    seen_ids: set[str] = set()  # every reviewId seen so far, to detect overlap
    collected = 0
    page_rows = []             # summary rows for the output CSV
    run_start = time.monotonic()
    page_num = 0
    stop_reason = "reached target"

    while collected < TARGET_TOTAL:
        page_num += 1
        page_start = time.monotonic()

        try:
            # First call passes continuation_token=None; every later call passes
            # the token returned by the previous page.
            result, token = reviews(
                APP_ID,
                lang=LANG,
                country=COUNTRY,
                sort=Sort.NEWEST,
                count=PAGE_SIZE,
                continuation_token=token,
            )
        except Exception as exc:  # noqa: BLE001 - record the failure, don't crash the test
            elapsed = time.monotonic() - page_start
            print(f"page {page_num:2d}  FAILED after {elapsed:5.2f}s -> {type(exc).__name__}: {exc}")
            page_rows.append({
                "page": page_num, "n_returned": 0, "n_new": 0,
                "n_duplicate": 0, "cumulative_unique": len(seen_ids),
                "seconds": round(elapsed, 2), "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            })
            stop_reason = "request failed"
            break

        elapsed = time.monotonic() - page_start

        # How much of this page is genuinely new vs. already seen on an earlier page?
        ids = [r["reviewId"] for r in result]
        new_ids = [i for i in ids if i not in seen_ids]
        n_duplicate = len(ids) - len(new_ids)
        seen_ids.update(ids)
        collected += len(result)

        print(f"page {page_num:2d}  returned={len(result):4d}  new={len(new_ids):4d}  "
              f"dupes={n_duplicate:3d}  cumulative_unique={len(seen_ids):4d}  {elapsed:5.2f}s")

        page_rows.append({
            "page": page_num, "n_returned": len(result), "n_new": len(new_ids),
            "n_duplicate": n_duplicate, "cumulative_unique": len(seen_ids),
            "seconds": round(elapsed, 2), "status": "ok", "error": "",
        })

        # An empty page or a missing token means there is nothing more to fetch.
        if not result:
            stop_reason = "empty page returned"
            break
        if token is None:
            stop_reason = "no continuation token returned"
            break

        time.sleep(SLEEP_BETWEEN_PAGES)

    total_seconds = time.monotonic() - run_start

    print("-" * 78)
    print(f"Stopped because: {stop_reason}")
    print(f"Pages fetched      : {page_num}")
    print(f"Rows returned      : {collected}")
    print(f"Unique reviewIds   : {len(seen_ids)}  (duplicates across pages: {collected - len(seen_ids)})")
    print(f"Total wall time    : {total_seconds:.2f}s "
          f"(includes {max(page_num - 1, 0) * SLEEP_BETWEEN_PAGES}s of deliberate sleep)")
    fetch_only = sum(r["seconds"] for r in page_rows)
    print(f"Request time only  : {fetch_only:.2f}s")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(page_rows[0].keys()))
        writer.writeheader()
        writer.writerows(page_rows)
    print(f"Per-page summary -> {OUT_PATH.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
