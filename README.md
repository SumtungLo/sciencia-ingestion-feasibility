# Google Play review ingestion — feasibility test

A small, live test of whether we can reliably collect Google Play reviews as a
data source for sentiment analysis at Sciencia AI.

Reviews are collected with **[`google-play-scraper`](https://pypi.org/project/google-play-scraper/)**
(JoMingyu) — a third-party library that scrapes public Play Store endpoints.
**It is not an official Google API**, which is exactly why this test exists.

## Purpose

Answer three questions before committing to this source:

1. **Can we collect reviews across multiple apps?** → Yes. 6/6 apps, 0 failures.
2. **What fields are available?** → 11 fields; `content`, `score`, `at` and
   `reviewId` are 100% populated. See [`notes/fields.md`](notes/fields.md).
3. **Can the process be repeated reliably?** → Yes. Over a 15.7-hour gap, zero
   reviews changed text or score, and `reviewId` stayed stable and unique.
   See section 4 of [`notes/observations.md`](notes/observations.md).

## Findings summary

| | Result |
|---|---|
| Apps tested | 6 (music, education, finance, ride-hailing, game, low-volume tools) |
| Success rate | **6/6 on both runs, 0 errors** |
| Reviews per run | 1,200 (200/app) |
| Speed | 1,200 reviews in ~2.4s of request time (22s wall clock incl. deliberate sleep) |
| Pagination | **Works.** 1,000 reviews in 5 pages, 1,000 unique IDs, 0 duplicates, 1.44s |
| Rate limiting | **None observed** — but only ~17 requests were sent, so this proves little |
| Repeatability (2 min apart) | 100% overlap, 0 content changes, 0 score changes, `reviewId` unique |
| Repeatability (15.7h apart) | **0 retroactive edits** across all apps; `reviewId` stable and unique; order strictly newest-first |
| Deep paging | 10,000 reviews, 0 duplicates, back 13 days, token still alive |

**Three things that surprised us:**

* `lang="en"` selects the *storefront*, not the review language — ≥1.5% of rows
  are not English. A language filter is required before sentiment scoring.
* The Play Store's displayed review count is not what the endpoint serves
  (an app listing 163 reviews returned 200), so we can't predict yield from it.
* A 200-review window covers **5.5 hours** for Spotify but **2.5 years** for a
  small app. At a daily cadence 200 is too shallow to connect consecutive runs
  for the busiest apps — the unreached reviews are still retrievable by paging
  deeper, so this is a fetch-depth problem, not data loss.
* The feed **withholds roughly the last 24 hours** of reviews, so "today's
  sentiment" is not achievable from this source.

**Main risk:** the library depends on undocumented endpoints Google can change
without notice, and the likely failure mode is silent (a field going null), not
a crash. The Terms-of-Service question also needs a business decision before
this becomes production infrastructure. Full discussion in
[`notes/observations.md`](notes/observations.md).

## Setup

Python 3.13 with a virtualenv at `.venv` (already created; not in git).

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

Dependencies are pinned in `requirements.txt` — `google-play-scraper==1.2.7`
and `pandas==3.0.6` plus their transitive deps.

## How to run

All scripts are run with the venv's interpreter directly (no activation needed)
and work from any working directory.

```bash
# 1. Collect 200 newest reviews for each configured app.
#    Writes data/samples/reviews_<UTC timestamp>.csv and appends to data/run_log.csv
./.venv/bin/python src/fetch_reviews.py

# 2. Compare every sample file collected so far.
#    Reports per-app overlap, new reviews, and whether old reviews changed.
./.venv/bin/python src/check_repeatability.py

# 3. One-off: check that continuation_token paging works, and time it.
#    Writes data/pagination_test.csv
./.venv/bin/python src/test_pagination.py

# 4. One-off: how DEEP can paging go? (50 pages of Spotify, polite 2s pacing)
#    Writes data/pagination_depth_test.csv
./.venv/bin/python src/test_pagination_depth.py
```

**To extend the repeatability test:** run step 1 once a day and re-run step 2.
Section 4 of `notes/observations.md` currently covers three runs spanning
15.7 hours; more runs across several days would strengthen it.

To change which apps are sampled, edit the `APPS` list at the top of
`src/fetch_reviews.py`. Verify any new package name resolves via
`google_play_scraper.app()` first — several plausible-looking IDs don't exist.

## Folder layout

```
.
├── README.md                     # this file
├── requirements.txt              # pinned dependencies from .venv
├── .gitignore
├── src/
│   ├── fetch_reviews.py          # main collector: 6 apps x 200 newest reviews
│   ├── check_repeatability.py    # compares sample files across runs
│   ├── test_pagination.py        # one-off continuation_token test (1,000 reviews)
│   └── test_pagination_depth.py  # one-off depth test (10,000 reviews, 13 days back)
├── data/
│   ├── samples/
│   │   └── reviews_<UTC ts>.csv  # one file per run, 1,200 rows each
│   ├── run_log.csv               # append-only: one line per app per run
│   ├── pagination_test.csv       # per-page stats from the pagination test
│   └── pagination_depth_test.csv # per-page stats from the depth test
└── notes/
    ├── fields.md                 # every field, type, missing rate, usefulness
    └── observations.md           # what worked, what didn't, risks, open items
```

## Privacy note

The scraper returns `userName` (often a real full name) and `userImage` (a
profile photo URL). **Both are dropped in `fetch_reviews.py` before anything is
written to disk** — neither is needed for sentiment analysis. As a side effect
there is no user identifier in the data, so per-user analysis is not possible.

## Status and limitations

This is a **feasibility test, not a pipeline**. It is deliberately small:
fixed app list, one page per app, no scheduling, no deduplication across runs,
no database. Known open items:

* Repeatability is measured over one 15.7-hour gap; longer and more varied
  gaps (weekends, several days) are untested.
* Review deletion was observed once (n=1) and its frequency is unmeasured.
* Sample files from runs 1–3 store `at` in naive local time; run 4 onward
  stores UTC (see `notes/fields.md`).
* Behaviour at production volume / from a server IP is untested — we sent very
  little traffic from one machine.
* The Terms-of-Service position on scraping the Play Store has not been decided.
