# Google Play review ingestion — feasibility test and pipeline

The project has two stages:

1. **Feasibility test** (Sept 2026): can Google Play reviews be collected
   reliably as a data source for sentiment analysis at Sciencia AI? Answer: yes
   for a prototype (sections below, `notes/observations.md`).
2. **Ingestion pipeline** (Nov 2026): collect → process → store → validate →
   downstream layer, built on the SQLite database in `db/`
   (see [Pipeline](#pipeline-srcpipeline)).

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

## Pipeline (`src/pipeline/`)

Built after the feasibility test, following six milestones: larger dataset and
quality profile → processing rules → schema → end-to-end ingestion → retrieval
validation → downstream layer. Run from the project root:

```bash
./.venv/bin/python -m src.pipeline.run          # collect + ingest in one command
# or step by step:
./.venv/bin/python -m src.pipeline.collect      # 15 apps x 1,500 newest -> data/raw/run_<ts>.json
./.venv/bin/python -m src.pipeline.profile      # data quality report -> notes/data_quality.md
./.venv/bin/python -m src.pipeline.ingest       # raw files -> db/reviews.sqlite
./.venv/bin/python -m src.pipeline.validate     # 16 checks against the DB; exit 1 on failure
./.venv/bin/python -m src.pipeline.export       # sentiment_ready view -> data/sentiment_ready.csv
```

| Milestone | Where | Result |
|---|---|---|
| 1. Larger dataset + quality | `collect.py`, `profile.py`, `notes/data_quality.md` | 15 apps, 22,908 distinct reviews |
| 2. Processing rules | `process.py` (docstring lists each rule and why) | reject / normalise / flag; 0 rows rejected so far |
| 3. Schema | `schema.sql` | apps, collection_runs, run_apps, reviews, review_observations, review_changes, rejected_reviews |
| 4. End-to-end pipeline | `run.py`, `ingest.py` | idempotent: a file is skipped by SHA-256, reviews are upserted by `reviewId`, one transaction per file |
| 5. Retrieval validation | `validate.py` | 16/16 checks pass |
| 6. Downstream layer | `sentiment_ready` view, `export.py` | 17,506 English, non-short, de-duplicated rows (60% pos / 35% neg / 6% neutral) |

Results and known limitations: [`notes/pipeline_results.md`](notes/pipeline_results.md).

**Not built yet:** incremental collection (page until a known `reviewId`
instead of a fixed 1,500 per app — busy apps like Instagram and WhatsApp only
cover ~12 hours, so a daily run would leave gaps), scheduling, and run-level
monitoring for silent schema changes.

## Folder layout

```
.
├── README.md
├── requirements.txt              # pinned dependencies
├── .gitignore
├── src/
│   ├── fetch_reviews.py          # stage 1: 6 apps x 200 newest reviews
│   ├── check_repeatability.py    # stage 1: compares sample files across runs
│   ├── test_pagination.py        # stage 1: continuation_token test (1,000 reviews)
│   ├── test_pagination_depth.py  # stage 1: depth test (10,000 reviews, 13 days back)
│   └── pipeline/                 # stage 2
│       ├── config.py             # app list, paths, per-app count
│       ├── collect.py            # raw collection -> JSON per run
│       ├── process.py            # validation, normalisation, language detection
│       ├── schema.sql            # tables + sentiment_ready view
│       ├── ingest.py             # idempotent load into SQLite
│       ├── run.py                # collect + ingest
│       ├── profile.py            # data quality report
│       ├── validate.py           # retrieval checks
│       ├── export.py             # sentiment_ready -> CSV
│       ├── build_vocab.py        # builds en_vocab.txt
│       └── en_vocab.txt          # English word list for short-text language rule
├── data/                         # stage 1 files are tracked; the rest are generated and git-ignored
│   ├── samples/reviews_<UTC ts>.csv   # stage 1: one file per run, 1,200 rows each
│   ├── run_log.csv, pagination_test.csv, pagination_depth_test.csv
│   ├── raw/run_<UTC ts>.json     # stage 2 raw runs (NOT tracked, contain user names)
│   └── sentiment_ready.csv       # stage 2 export (NOT tracked, regenerate with export)
├── db/reviews.sqlite             # stage 2 database (NOT tracked, regenerate with ingest)
└── notes/
    ├── fields.md                 # stage 1: every field, type, missing rate, usefulness
    ├── observations.md           # stage 1: what worked, risks, open items
    ├── data_quality.md           # stage 2: auto-generated quality profile
    └── pipeline_results.md       # stage 2: results and limitations
```

## Privacy note

The scraper returns `userName` (often a real full name) and `userImage` (a
profile photo URL). Neither is needed for sentiment analysis.

* **Stage 1** (`fetch_reviews.py`) drops both before anything is written to disk.
* **Stage 2** keeps the raw JSON in `data/raw/` untouched, so those files
  **do contain user names and image URLs**. They are git-ignored and must not be
  shared. `process.py` drops both fields, so the database and
  `sentiment_ready` contain no user identifier.

Either way there is no user identifier downstream, so per-user analysis is not
possible.

## Status and limitations

Stage 1 was deliberately small: fixed app list, one page per app, no
scheduling, no database. Stage 2 adds the database and an idempotent pipeline
but still runs by hand with a fixed count per app. Known open items:

* Repeatability is measured over one 15.7-hour gap; longer and more varied
  gaps (weekends, several days) are untested.
* Review deletion was observed once (n=1) and its frequency is unmeasured.
* Sample files from runs 1–3 store `at` in naive local time; run 4 onward
  stores UTC (see `notes/fields.md`).
* Behaviour at production volume / from a server IP is untested — we sent very
  little traffic from one machine.
* The Terms-of-Service position on scraping the Play Store has not been decided.
