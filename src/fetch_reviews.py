"""
Fetch recent Google Play reviews for a fixed list of apps and save them as a CSV
sample, plus one log line per app in data/run_log.csv.

This is a feasibility test, not a production pipeline. It answers three questions
for Sciencia AI:
  1. Can we collect reviews across multiple apps?
  2. What fields come back?
  3. Can the process be repeated reliably?

Data source is the third-party library `google-play-scraper` (JoMingyu), which
scrapes the public Play Store web endpoints. It is NOT an official Google API,
so every call is wrapped defensively and every outcome is logged.

Run:  ./.venv/bin/python src/fetch_reviews.py
"""

from __future__ import annotations

import csv
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from google_play_scraper import Sort, reviews

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

# Apps to sample. Chosen to span different categories and very different review
# volumes, so we can see how the scraper behaves at both ends of the scale.
# Every app_id below was verified to resolve via google_play_scraper.app()
# before being added here; "total reviews" is the written-review count the Play
# Store reported for that app at the time of selection (all languages).
APPS = [
    # app_id,                            category label,  why it is in the list
    ("com.spotify.music",                "music",         "very high volume (~1.9M reviews)"),
    ("com.duolingo",                     "education",     "very high volume (~960k reviews)"),
    ("com.paypal.android.p2pmobile",     "finance",       "high volume (~440k reviews)"),
    ("com.ubercab",                      "ride-hailing",  "high volume (~440k reviews)"),
    ("com.king.candycrushsaga",          "game",          "very high volume (~2.1M reviews)"),
    ("com.simplemobiletools.calculator", "tools",         "LOW volume (~163 reviews total)"),
]

REVIEWS_PER_APP = 200      # target number of newest reviews per app
LANG = "en"                # review language filter
COUNTRY = "us"             # storefront
SORT_ORDER = Sort.NEWEST   # newest-first, so repeat runs should overlap at the tail
SLEEP_BETWEEN_APPS = 4     # seconds; be polite to an endpoint we do not own

# Columns removed before anything is written to disk. The scraper returns the
# reviewer's display name and profile photo URL; neither is needed for sentiment
# analysis, so we drop them rather than storing personal data we don't use.
PRIVACY_DROP_COLUMNS = ["userName", "userImage"]

# Datetime fields that the library returns as NAIVE LOCAL time -- see to_utc_iso()
# for why. We convert both to UTC before saving.
LOCAL_DATETIME_COLUMNS = ["at", "repliedAt"]

# Paths are resolved relative to this file, so the script works from any cwd.
REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "data" / "samples"
RUN_LOG_PATH = REPO_ROOT / "data" / "run_log.csv"

RUN_LOG_COLUMNS = [
    "run_timestamp",   # UTC timestamp shared by every row of one run
    "app_id",
    "category",
    "n_reviews",       # rows actually returned (0 on failure)
    "seconds_elapsed",
    "status",          # "ok" | "empty" | "error"
    "error",           # exception type + message, empty string when status == ok
]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def utc_now() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_utc_iso(value):
    """
    Convert one of the library's datetime values to an ISO 8601 UTC string.

    WHY THIS IS NEEDED: google-play-scraper builds `at` and `repliedAt` with
    `datetime.fromtimestamp(v)` (see constants/element.py:185). That call takes
    NO timezone argument, so Python interprets the Unix timestamp in the *local*
    timezone of whatever machine runs the scrape and returns a naive datetime.

    Stored as-is, the CSV would mix two clocks: `at` in local time and our own
    `fetched_at` in UTC. On this machine (EDT, UTC-4) that made review
    timestamps look 4 hours older than they are. It would also make sample files
    incomparable across machines, or across a daylight-saving change.

    Calling .astimezone() on a naive datetime interprets it as local time, so
    this reattaches the local zone and converts to UTC.
    """
    if value is None or not isinstance(value, datetime):
        return value
    return value.astimezone(timezone.utc).isoformat()


def timestamp_slug(dt: datetime) -> str:
    """UTC timestamp formatted for use inside a filename, e.g. 20260920T101530Z."""
    return dt.strftime("%Y%m%dT%H%M%SZ")


def fetch_one_app(app_id: str, count: int) -> list[dict]:
    """
    Fetch up to `count` newest reviews for a single app.

    google_play_scraper.reviews() returns (list_of_review_dicts, continuation_token).
    We ignore the token here: one page of `count` reviews is enough for the sample,
    and pagination is tested separately in src/test_pagination.py.

    Note the library may return FEWER than `count` rows -- either because the app
    genuinely has fewer reviews in this lang/country, or because the Play Store
    capped the page. Both cases are recorded rather than treated as an error.
    """
    result, _continuation_token = reviews(
        app_id,
        lang=LANG,
        country=COUNTRY,
        sort=SORT_ORDER,
        count=count,
    )
    return result


def append_run_log(rows: list[dict]) -> None:
    """
    Append one line per app to data/run_log.csv, writing the header only if the
    file does not exist yet. Appending (not overwriting) is what makes the log
    useful across repeated runs.
    """
    RUN_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    file_exists = RUN_LOG_PATH.exists()

    with RUN_LOG_PATH.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=RUN_LOG_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerows(rows)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> None:
    run_started = utc_now()
    run_timestamp = run_started.isoformat()
    run_slug = timestamp_slug(run_started)

    print(f"Run started (UTC): {run_timestamp}")
    print(f"Target: {REVIEWS_PER_APP} newest reviews/app, lang={LANG}, country={COUNTRY}")
    print("-" * 78)

    all_records: list[dict] = []   # every review from every app, flattened
    log_rows: list[dict] = []      # one row per app for run_log.csv

    for index, (app_id, category, _note) in enumerate(APPS):
        # Politeness delay between apps (not before the first one).
        if index > 0:
            time.sleep(SLEEP_BETWEEN_APPS)

        started = time.monotonic()
        fetched_at = utc_now().isoformat()   # stamped per app, at fetch time

        # One app failing must not stop the run -- that is part of what we are
        # testing, since an unofficial scraper can break on any single app.
        try:
            records = fetch_one_app(app_id, REVIEWS_PER_APP)
            elapsed = time.monotonic() - started

            # Tag every record so rows from different apps/runs stay distinguishable
            # once they are all in one CSV.
            for record in records:
                record["app_id"] = app_id
                record["category"] = category
                record["fetched_at"] = fetched_at
                # Normalise the library's naive local-time datetimes to UTC, so
                # every timestamp in the saved CSV is on the same clock.
                for column in LOCAL_DATETIME_COLUMNS:
                    record[column] = to_utc_iso(record.get(column))

            all_records.extend(records)

            status = "ok" if records else "empty"
            error = ""
            print(f"[{status:5s}] {app_id:34s} {len(records):4d} reviews  {elapsed:6.2f}s")

        except Exception as exc:  # noqa: BLE001 - we want *any* failure recorded, not raised
            elapsed = time.monotonic() - started
            records = []
            status = "error"
            error = f"{type(exc).__name__}: {exc}"
            print(f"[error] {app_id:34s} FAILED after {elapsed:6.2f}s -> {error}")
            traceback.print_exc()

        log_rows.append({
            "run_timestamp": run_timestamp,
            "app_id": app_id,
            "category": category,
            "n_reviews": len(records),
            "seconds_elapsed": round(elapsed, 2),
            "status": status,
            "error": error,
        })

    print("-" * 78)

    # ---- Save the sample CSV -------------------------------------------------
    if all_records:
        df = pd.DataFrame(all_records)

        # Privacy: drop reviewer identity columns before anything touches disk.
        # errors="ignore" keeps this safe if the library ever stops returning them.
        df = df.drop(columns=PRIVACY_DROP_COLUMNS, errors="ignore")

        SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SAMPLES_DIR / f"reviews_{run_slug}.csv"
        df.to_csv(out_path, index=False)

        print(f"Saved {len(df)} rows x {len(df.columns)} cols -> {out_path.relative_to(REPO_ROOT)}")
        print(f"Columns: {list(df.columns)}")
    else:
        print("No reviews collected from any app; no sample CSV written.")

    # ---- Save the run log ----------------------------------------------------
    append_run_log(log_rows)
    print(f"Appended {len(log_rows)} rows -> {RUN_LOG_PATH.relative_to(REPO_ROOT)}")

    total_seconds = (utc_now() - run_started).total_seconds()
    ok_count = sum(1 for r in log_rows if r["status"] == "ok")
    print(f"Done in {total_seconds:.1f}s. {ok_count}/{len(APPS)} apps succeeded.")


if __name__ == "__main__":
    main()
