# Observations — Google Play review ingestion feasibility test

**Date of test:** 2026-09-20
**Library:** `google-play-scraper==1.2.7` (JoMingyu, PyPI) — *not* an official Google API
**Environment:** Python 3.13.5 in `.venv`
**Scope:** 6 apps x 200 newest reviews, plus one 1,000-review pagination test

---

## 1. What worked

**All three questions the test was meant to answer came back positive.**

### Multiple apps (question 1)
6 of 6 apps succeeded on both runs, with zero errors:

| app_id | category | reviews | seconds |
|---|---|---|---|
| com.spotify.music | music | 200 | 0.40 |
| com.duolingo | education | 200 | 0.71 |
| com.paypal.android.p2pmobile | finance | 200 | 0.34 |
| com.ubercab | ride-hailing | 200 | 0.35 |
| com.king.candycrushsaga | game | 200 | 0.37 |
| com.simplemobiletools.calculator | tools (low volume) | 200 | 0.26 |

Full run: **22.5s for 1,200 reviews**, of which 20s was our own deliberate sleep
between apps. Actual request time was ~2.4s total. The network cost is trivial;
the pacing is entirely our choice.

App IDs were verified against `google_play_scraper.app()` before being hardcoded.
That check was worth doing — 4 of the candidates we tried (`com.lyft.android`,
`org.gnu.emacs`, `org.fdroid.fdroid`, `com.nutomic.syncthingandroid`) returned
`NotFoundError`, i.e. **a plausible-looking package name is not a valid one.**

### Fields (question 2)
11 fields returned, 9 kept after dropping `userName`/`userImage` for privacy,
plus 3 we add. Full table with measured missing rates in [`fields.md`](fields.md).
Headline: `content`, `score`, `at` and `reviewId` are **100% populated**, which
is the minimum viable set for sentiment analysis.

### Pagination (the extra test)
`continuation_token` works and is clean. 1,000 reviews for Spotify in 5 pages of 200:

* **1,000 rows returned, 1,000 unique reviewIds, 0 duplicates across pages.**
* Request time: **1.44s total** (~0.29s/page). Wall time 11.47s including 8s of sleep.
* Per-page detail in `data/pagination_test.csv`.

No throttling or degradation appeared over 5 consecutive pages. Deeper history
looks cheap to collect.

### Repeatability, same-session (question 3, partial — see section 4)
Two runs ~2 minutes apart, compared with `src/check_repeatability.py`:

* `reviewId` is **unique within every run** (0 duplicates in 1,200 rows, both runs).
* **100% overlap** for all 6 apps: 200/200 shared reviewIds, 0 new, 0 dropped.
* **Zero drift**: 0 of 1,200 shared reviews changed their `content`, 0 changed
  their `score`.

So the same query returns the same data — the scraper is deterministic over a
short interval. **This is a weak test of repeatability and should not be
reported as the answer** (see section 4).

---

## 2. What didn't work / surprises

**No failures occurred.** Nothing errored, nothing was rate-limited. But three
things behaved differently from what we assumed:

1. **`lang="en"` does not filter by review language.** It selects the storefront
   locale. 18 of 1,200 reviews (1.5%) are in non-Latin scripts (Persian,
   Ukrainian, Russian, Bengali, Korean, Arabic), and romanized non-English
   (e.g. `"bas primum ka masla ha"`) is present on top of that and can't be
   counted automatically. **Real rate is above 1.5%; a language filter is a
   prerequisite, not a nice-to-have.**

2. **The "low-volume" app was not actually a constraint.** The Play Store page
   for `com.simplemobiletools.calculator` reports **163 written reviews**, but
   the review endpoint happily returned **200**, reaching back to 2024-02-22.
   The store's displayed review count and what the API will serve **do not
   match** — so we can't use the public review count to predict how much data
   we'll get. We never found the bottom of any app's supply.

3. **Depth of a 200-review window varies by three orders of magnitude.** For
   Spotify, 200 newest reviews covers **5.5 hours**. For the calculator app it
   covers **2.5 years**. A fixed "fetch 200 per app" schedule would silently
   lose data for high-volume apps and re-fetch the same rows forever for small
   ones. **Any real pipeline needs a per-app cadence or an incremental
   watermark on `reviewId`/`at`, not a fixed count.**

### Errors and rate limiting encountered
**None.** No HTTP errors, no throttling, no CAPTCHA, across 17 review requests
and 12 app-metadata lookups in a ~10-minute window. This is a small sample of
traffic from a single IP and should not be read as "there are no limits" — only
that we did not reach them at this volume.

---

## 3. Risks of depending on an unofficial scraper

Ranked by how much they should worry us.

1. **It can break without notice.** The library parses undocumented internal
   Play Store endpoints. Google can change the response shape at any time and
   owes us nothing. There is no deprecation window, no changelog, no SLA. The
   realistic failure mode is not a clean error — it's *a field silently
   becoming null* or the schema shifting under us, which would quietly poison
   downstream sentiment numbers. **Mitigation: schema assertions on every run
   (assert `content`/`score`/`reviewId` are non-null and `score` is in 1–5),
   and alert on the run log rather than trusting it to fail loudly.**

2. **Terms of Service.** Automated scraping of the Play Store is not a use
   Google sanctions, and the library is not licensed by them. Before this
   becomes a production dependency, **someone needs to make an explicit
   decision about ToS exposure** — that's a call for the business, not for this
   script. Worth raising with the manager before the pipeline is built.

3. **IP blocking / rate limiting at real volume.** We saw none, but we sent
   very little traffic from one residential IP. A scheduled job pulling
   thousands of reviews daily is a different traffic profile. **We have no
   evidence about behaviour at production volume** — that needs its own test
   before we commit.

4. **Maintainer risk.** A single-maintainer open-source package sitting between
   us and our data. If it stops being maintained after a Play Store change, the
   pipeline stops. **Mitigation: pin the version (done — `==1.2.7`) and accept
   that we may have to fix or fork it ourselves.**

5. **No completeness guarantee.** We can't verify we're getting *all* reviews,
   only what the endpoint chooses to return. Point 2 in section 2 (163 reported
   vs 200 returned) shows the counts aren't self-consistent. Any claim like
   "sentiment across all reviews" would be unsupportable.

6. **Silent data-quality drift.** `replyContent` presence ranges from 0% to
   51.5% depending on the app; mixing developer replies into review text would
   badly skew results for some apps and not others. This is a data-modelling
   trap, not a library bug, but it's the kind of thing that only shows up once
   numbers look wrong.

### Overall read
**Technically, this is feasible and cheap.** Collection worked first time,
across categories, with pagination, and is reproducible. The blockers are not
technical — they are the ToS question and the absence of any stability
guarantee. A reasonable next step is to treat it as viable for a prototype
while (a) getting a ToS decision and (b) testing behaviour at production volume.

---

## 4. Repeatability results over time — TO BE FILLED IN

> **This section is deliberately incomplete.** The only cross-run comparison so
> far is between two runs **2 minutes apart** (section 1), which proves the
> query is deterministic but says nothing about the behaviour that actually
> matters: whether we can collect *new* reviews reliably over days, and whether
> old reviews stay stable.
>
> **To fill this in:** run `./.venv/bin/python src/fetch_reviews.py` once a day
> for the next 2–3 days, then run
> `./.venv/bin/python src/check_repeatability.py` and paste the
> BETWEEN-RUN table below.

**What to look for when the data is in:**

| Question | Where to read it | What a good result looks like |
|---|---|---|
| Do new reviews show up? | `new_in_B` column | > 0 for the high-volume apps; possibly 0 for the calculator app |
| Do old reviews fall out of the window? | `gone` column | Expected for high-volume apps — this is how we'd size the fetch cadence |
| Does review text change retroactively? | `content_diff` | **0.** Anything above 0 means users edit reviews and we need an update strategy, not append-only |
| Do star ratings change retroactively? | `score_diff` | **0**, same reasoning |
| Is `reviewId` still a safe key? | within-run `dupes` | **0** |
| Any failures over time? | `data/run_log.csv` | all rows `status=ok`; any `error` rows are a finding |

### Run-over-run results

_(paste the output of `src/check_repeatability.py` here)_

### Notes on what changed

_(e.g. any app that failed, any rate limiting that appeared once runs were
spread over days, any field that started coming back empty)_
