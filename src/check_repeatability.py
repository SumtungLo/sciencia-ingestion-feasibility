"""
Compare every sample CSV in data/samples/ to answer question 3: is the process
repeatable?

It loads each run, then reports PER APP:
  * how many reviews each run returned
  * how many reviewIds each pair of consecutive runs has in common (overlap)
  * how many reviewIds are new in the later run
  * whether `content` and `score` are identical for reviewIds seen in both runs
    (i.e. does the same review come back unchanged?)
  * whether reviewId is unique within a single run

With only one sample file present it still reports per-run counts and within-run
uniqueness, and says plainly that cross-run comparison needs a second run.

Run:  ./.venv/bin/python src/check_repeatability.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "data" / "samples"


def load_runs() -> list[tuple[str, pd.DataFrame]]:
    """
    Load every reviews_*.csv in data/samples/, sorted by filename.

    Filenames embed a UTC timestamp (reviews_YYYYMMDDTHHMMSSZ.csv), so sorting
    by name is the same as sorting by run time. Returns (run_label, dataframe).
    """
    paths = sorted(SAMPLES_DIR.glob("reviews_*.csv"))
    runs = []
    for path in paths:
        df = pd.read_csv(path)
        # Strip the prefix/suffix so the label is just the timestamp.
        label = path.stem.replace("reviews_", "")
        runs.append((label, df))
    return runs


def report_within_run(runs: list[tuple[str, pd.DataFrame]]) -> None:
    """Per run and per app: row counts and whether reviewId is unique."""
    print("=" * 78)
    print("WITHIN-RUN CHECKS  (rows per app, and reviewId uniqueness)")
    print("=" * 78)

    for label, df in runs:
        dupes_overall = int(df["reviewId"].duplicated().sum())
        print(f"\nRun {label}   rows={len(df)}   duplicate reviewIds in whole file={dupes_overall}")
        print(f"  {'app_id':34s} {'rows':>5s} {'unique_ids':>11s} {'dupes':>6s}")
        for app_id, group in df.groupby("app_id"):
            n_rows = len(group)
            n_unique = group["reviewId"].nunique()
            n_dupes = n_rows - n_unique
            flag = "" if n_dupes == 0 else "   <-- NOT UNIQUE"
            print(f"  {app_id:34s} {n_rows:5d} {n_unique:11d} {n_dupes:6d}{flag}")


def report_between_runs(runs: list[tuple[str, pd.DataFrame]]) -> None:
    """
    Per app, compare each consecutive pair of runs: overlap, new ids, and whether
    the shared reviews came back with identical content and score.
    """
    print()
    print("=" * 78)
    print("BETWEEN-RUN CHECKS  (consecutive run pairs)")
    print("=" * 78)

    if len(runs) < 2:
        print("\nOnly one sample file found, so there is nothing to compare yet.")
        print("Run src/fetch_reviews.py again (ideally a day or two later), then")
        print("re-run this script to fill in the repeatability numbers.")
        return

    for (label_a, df_a), (label_b, df_b) in zip(runs, runs[1:]):
        print(f"\n--- {label_a}  ->  {label_b} ---")
        header = (f"  {'app_id':34s} {'run_A':>6s} {'run_B':>6s} {'overlap':>8s} "
                  f"{'new_in_B':>9s} {'gone':>5s} {'content_diff':>13s} {'score_diff':>11s}")
        print(header)

        # Compare every app that appears in either run.
        app_ids = sorted(set(df_a["app_id"]).union(df_b["app_id"]))
        for app_id in app_ids:
            a = df_a[df_a["app_id"] == app_id]
            b = df_b[df_b["app_id"] == app_id]

            ids_a, ids_b = set(a["reviewId"]), set(b["reviewId"])
            shared = ids_a & ids_b
            new_in_b = ids_b - ids_a       # reviews posted since run A (or shifted into the window)
            gone_from_b = ids_a - ids_b    # reviews that fell out of the newest-N window

            # For the shared ids, check whether content/score came back identical.
            # Index by reviewId so the two runs line up row for row.
            content_diff = score_diff = 0
            if shared:
                a_idx = a.drop_duplicates("reviewId").set_index("reviewId").loc[sorted(shared)]
                b_idx = b.drop_duplicates("reviewId").set_index("reviewId").loc[sorted(shared)]
                # fillna so NaN == NaN counts as "same" rather than a spurious difference.
                content_diff = int((a_idx["content"].fillna("") != b_idx["content"].fillna("")).sum())
                score_diff = int((a_idx["score"].fillna(-1) != b_idx["score"].fillna(-1)).sum())

            print(f"  {app_id:34s} {len(a):6d} {len(b):6d} {len(shared):8d} "
                  f"{len(new_in_b):9d} {len(gone_from_b):5d} {content_diff:13d} {score_diff:11d}")

        print("  (content_diff / score_diff = number of SHARED reviewIds whose text or "
              "star rating\n   changed between the two runs; 0 is what we want.)")


def main() -> None:
    runs = load_runs()
    if not runs:
        print(f"No reviews_*.csv files found in {SAMPLES_DIR}.")
        print("Run src/fetch_reviews.py first.")
        sys.exit(1)

    print(f"Found {len(runs)} sample file(s) in {SAMPLES_DIR.relative_to(REPO_ROOT)}:")
    for label, df in runs:
        print(f"  reviews_{label}.csv  ({len(df)} rows, {df['app_id'].nunique()} apps)")
    print()

    report_within_run(runs)
    report_between_runs(runs)


if __name__ == "__main__":
    main()
