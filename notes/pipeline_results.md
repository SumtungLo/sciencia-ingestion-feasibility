# Pipeline results (outline steps 1-6)

Run: `python -m src.pipeline.collect` -> `profile` -> `ingest` -> `validate` -> `export`
(or `python -m src.pipeline.run` for collect+ingest in one command).

| Step | Code | Output |
|---|---|---|
| 1 Larger dataset + quality | collect.py, profile.py | data/raw/*.json, notes/data_quality.md |
| 2 Processing rules | process.py (rules documented in its docstring) | |
| 3 Schema | schema.sql | db/reviews.sqlite |
| 4 End-to-end pipeline | run.py, ingest.py | idempotent; 1 txn per file |
| 5 Retrieval validation | validate.py | 16/16 checks pass |
| 6 Downstream layer | `sentiment_ready` view, export.py | data/sentiment_ready.csv |

## Numbers
- 15 apps, 2 collection runs ~2 min apart: 22,893 + 21,493 fetched, **22,908 distinct reviews** stored, 0 rejected.
- Repeat collection: 21,478 overlap, 0 text/score changes, 1 thumbsUp change, 0 reply changes.
- Re-ingesting a run adds 0 reviews; same file twice is skipped by SHA-256.
- Quality: 75% no dev reply, 17% no appVersion, 13% repeated texts ("good" x990), 2.6% <=3 chars, 3% non-Latin,
  score bimodal (58.6% 5-star, 24% 1-star).
- sentiment_ready: 17,506 rows (60% pos / 35% neg / 6% neutral).

## Known limitations
- Language detection (fixed): langdetect mislabelled short English as so/af/pl/ro (only 14,844 of 22,908 rows = 65% tagged `en`). Now lingua restricted to 22 languages + an English-vocabulary rule for <=4-word texts: **20,626 rows (90%) `en`**, sentiment_ready 14,506 -> **17,506 rows**. Residual misses are rare words/typos ("Beneficial", "gud", "so cute 🥰"); emoji-only text is `und`.
- Only 2 runs, minutes apart: change/edit behaviour over days is covered by the earlier feasibility study, not re-tested here.
- Window depth varies hugely by app (Instagram/WhatsApp 1,500 reviews = ~12h; Calculator = 10 years); busy apps need deeper paging for gap-free daily runs.
- First raw run kept 1,600/app (collect.py trimmed to n afterwards), so run sizes differ.
- Third-party scraper, undocumented endpoints; ToS decision still open.
