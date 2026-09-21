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

### Repeatability, same session (question 3 — full results in section 4)
Two runs ~2 minutes apart, compared with `src/check_repeatability.py`:

* `reviewId` is **unique within every run** (0 duplicates in 1,200 rows, both runs).
* **100% overlap** for all 6 apps: 200/200 shared reviewIds, 0 new, 0 dropped.
* **Zero drift**: 0 of 1,200 shared reviews changed their `content`, 0 changed
  their `score`.

So the same query returns the same data — the scraper is deterministic over a
short interval, but a 2-minute gap says nothing about collecting *new* reviews.
**Section 4 has the real answer**, from a third run 15.7 hours later.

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
   covers **2.5 years**. A fixed "fetch 200 per app" schedule is therefore too
   shallow for high-volume apps and re-fetches the same rows forever for small
   ones. Section 4 confirms this with real numbers: at a daily cadence, 200
   reviews does not reach back far enough to connect consecutive runs for
   Spotify or Uber. The unreached reviews remain retrievable by paging deeper —
   the problem is fetch depth, not data loss. **A real pipeline should page
   until it reaches a known `reviewId` rather than use a fixed count.**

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

## 4. Repeatability results over time

**Runs compared:** three so far.

| Run | Timestamp (UTC) | Gap from previous |
|---|---|---|
| 1 | 2026-09-20 22:11:43 | — |
| 2 | 2026-09-20 22:14:02 | 2 minutes |
| 3 | 2026-09-21 13:55:18 | **15.7 hours** |

All three runs: 6/6 apps succeeded, 200 reviews each, `status=ok` for all 18
rows in `data/run_log.csv`. No errors and no rate limiting at any point.

### Raw output of `src/check_repeatability.py`

```
Found 3 sample file(s) in data/samples:
  reviews_20260920T221143Z.csv  (1200 rows, 6 apps)
  reviews_20260920T221402Z.csv  (1200 rows, 6 apps)
  reviews_20260921T135518Z.csv  (1200 rows, 6 apps)

==============================================================================
WITHIN-RUN CHECKS  (rows per app, and reviewId uniqueness)
==============================================================================

Run 20260920T221143Z   rows=1200   duplicate reviewIds in whole file=0
  app_id                              rows  unique_ids  dupes
  com.duolingo                         200         200      0
  com.king.candycrushsaga              200         200      0
  com.paypal.android.p2pmobile         200         200      0
  com.simplemobiletools.calculator     200         200      0
  com.spotify.music                    200         200      0
  com.ubercab                          200         200      0

Run 20260920T221402Z   rows=1200   duplicate reviewIds in whole file=0
  app_id                              rows  unique_ids  dupes
  com.duolingo                         200         200      0
  com.king.candycrushsaga              200         200      0
  com.paypal.android.p2pmobile         200         200      0
  com.simplemobiletools.calculator     200         200      0
  com.spotify.music                    200         200      0
  com.ubercab                          200         200      0

Run 20260921T135518Z   rows=1200   duplicate reviewIds in whole file=0
  app_id                              rows  unique_ids  dupes
  com.duolingo                         200         200      0
  com.king.candycrushsaga              200         200      0
  com.paypal.android.p2pmobile         200         200      0
  com.simplemobiletools.calculator     200         200      0
  com.spotify.music                    200         200      0
  com.ubercab                          200         200      0

==============================================================================
BETWEEN-RUN CHECKS  (consecutive run pairs)
==============================================================================

--- 20260920T221143Z  ->  20260920T221402Z ---
  app_id                              run_A  run_B  overlap  new_in_B  gone  content_diff  score_diff
  com.duolingo                          200    200      200         0     0             0           0
  com.king.candycrushsaga               200    200      200         0     0             0           0
  com.paypal.android.p2pmobile          200    200      200         0     0             0           0
  com.simplemobiletools.calculator      200    200      200         0     0             0           0
  com.spotify.music                     200    200      200         0     0             0           0
  com.ubercab                           200    200      200         0     0             0           0
  (content_diff / score_diff = number of SHARED reviewIds whose text or star rating
   changed between the two runs; 0 is what we want.)

--- 20260920T221402Z  ->  20260921T135518Z ---
  app_id                              run_A  run_B  overlap  new_in_B  gone  content_diff  score_diff
  com.duolingo                          200    200      199         1     1             0           0
  com.king.candycrushsaga               200    200       74       126   126             0           0
  com.paypal.android.p2pmobile          200    200      147        53    53             0           0
  com.simplemobiletools.calculator      200    200      200         0     0             0           0
  com.spotify.music                     200    200        0       200   200             0           0
  com.ubercab                           200    200        0       200   200             0           0
  (content_diff / score_diff = number of SHARED reviewIds whose text or star rating
   changed between the two runs; 0 is what we want.)
```

### Interpretation

#### What the data settles

**Reviews are never edited retroactively.** Across every run pair and every app,
`content_diff = 0` and `score_diff = 0` — not one of the shared reviews came
back with different text or a different star rating. **`reviewId` is unique
within every run** (0 duplicates in 1,200 rows x 3 runs) and stable across runs.
Together these mean an **append-only load keyed on `reviewId` is safe**; we do
not need an update path for existing rows.

**Returned order is strictly newest-first.** Checked on run 3: every app's rows
are in strictly descending `at` order, with zero out-of-order points. This is
not documented by the library, but it held perfectly across all six apps.

#### The 200-review window is too shallow at a daily cadence

Over the 15.7-hour gap, two apps had **zero overlap** between runs:

| app | overlap | new | window span (run 3) | unreached interval |
|---|---|---|---|---|
| com.spotify.music | **0** | 200 | 4.05h | **11.48h** |
| com.ubercab | **0** | 200 | 7.23h | **8.64h** |
| com.king.candycrushsaga | 74 | 126 | 23.12h | none — runs connect |
| com.paypal.android.p2pmobile | 147 | 53 | 51.75h | none |
| com.duolingo | 199 | 1 | 299.63h | none |
| com.simplemobiletools.calculator | 200 | 0 | — | none (no new reviews) |

Zero overlap means the two runs do not connect: between run 2's newest review
and run 3's oldest review there is an interval of 11.48h (Spotify) / 8.64h
(Uber) that **neither run sampled**.

**These reviews are not lost.** They are still on the Play Store and still
retrievable — a fixed 200-review window at a daily cadence simply does not
reach back far enough to touch them. Paging deeper recovers them (see
"Backfill is possible" below). The finding is about **fetch depth, not data
loss**: any fixed per-app count will eventually be outrun by a high-volume app.

#### Rough per-day volume estimates

Extrapolating from run 3's window: Spotify ~1,190 reviews/day, Uber ~660,
Candy Crush ~210, PayPal ~95.

**Treat these as rough.** They are extrapolated from a single window of a few
hours, and review volume varies with time of day and day of week. The depth
test below measured Spotify at **32.2 reviews/hour averaged over 13 days**
(~770/day) versus **49.4/hour** implied by run 3's 4-hour window — a 35%
difference from the same app. Use them to pick an order of magnitude, not to
size a quota.

#### The feed withholds roughly the last 24 hours

At the run-3 fetch time of 2026-09-21 13:55:18Z, the newest review available
was about 24 hours old, consistently across the four high-volume apps:

| app | newest review (UTC) | age at fetch |
|---|---|---|
| com.king.candycrushsaga | 2026-09-20 13:55:35 | 24.0h |
| com.ubercab | 2026-09-20 13:54:39 | 24.0h |
| com.spotify.music | 2026-09-20 13:42:35 | 24.2h |
| com.paypal.android.p2pmobile | 2026-09-20 13:44:56 | 24.2h |

Candy Crush's newest review was 23h 59m 43s old — 17 seconds short of exactly
24 hours. A boundary that sharp, reproduced across four unrelated apps, looks
like a deliberate cutoff in the endpoint rather than indexing lag. A spot check
at 14:02Z the next day reproduced it exactly (24.0h).

**Consequence:** nothing described as "today's sentiment" can be built on this
source. A dashboard run at 09:00 shows data ending the previous morning.

> **Timezone correction.** An earlier draft of this section put the lag at
> ~28 hours. That was wrong by exactly 4 hours. The library builds `at` with
> `datetime.fromtimestamp(v)` (`constants/element.py:185`) — **no timezone
> argument**, so the Unix timestamp is converted to a *naive local-time*
> datetime using the clock of whatever machine runs the scrape. This machine is
> EDT (UTC−4), so comparing a local-time `at` against our UTC `fetched_at`
> inflated every lag figure by 4 hours.
>
> `src/fetch_reviews.py` now converts `at` and `repliedAt` to ISO 8601 UTC
> before saving (`to_utc_iso()`). **Sample files from runs 1–3 still contain
> naive local time**; files from run 4 onward are UTC. This does not affect the
> overlap/`content_diff`/`score_diff` numbers above, which compare `at` against
> `at` within the same timezone, nor the window-span and gap figures.

#### One review disappeared (n=1)

Duolingo returned 199 of its 200 reviews from the previous run. The missing one
was `7fa50dcc-3628-44f0-b395-7f7451309f97` (posted 2026-09-17, 5 stars); the
window slid back one position and picked up an older review from 2026-08-29 to
refill the count.

**This is a single observation across three runs and 3,600 rows — one deletion,
in one app.** We do not know how often it happens, and we have no evidence about
*why* that review was removed: it could have been deleted by its author, removed
by Google, or dropped for some reason we cannot see from outside. **Do not
generalise from it.**

What it does establish is that **removal is possible at all**, which append-only
ingestion does not handle: our store would keep a review that no longer exists
upstream. Worth watching across more runs before deciding whether it needs a
reconciliation pass.

#### Backfill is possible — deep paging does not hit a floor

Tested with `src/test_pagination_depth.py` on Spotify, 50 pages of 200 with a
2-second pause between requests:

| Measure | Result |
|---|---|
| Unique reviews retrieved | **10,000** |
| Duplicates across 50 pages | **0** |
| Reached back to | 2026-09-07 14:45Z — **13.0 days** |
| Continuation token at the ceiling | **still alive** — we stopped voluntarily |
| Observed density | 32.2 reviews/hour |
| Request time | 21.1s total (~0.4s/page); 121s wall including 98s of deliberate sleep |
| Errors / throttling | none; one page took 2.98s instead of the usual ~0.35s |

We never found the end of the feed. The 11.48h Spotify interval above sits
roughly 370 reviews deep at the observed density — **two or three extra pages**.
Recovering a missed interval is cheap.

#### Recommendation: fetch until a known reviewId, not a fixed count

Replace "200 per app" with: **page newest-first and stop at the first
`reviewId` already in our store** (with a safety cap on pages).

This self-adjusts — a busy app pages further, a quiet app stops after one page —
and it closes the gap problem permanently instead of guessing a count per app.

Four findings from this test make it safe:

1. **`reviewId` is stable and unique** — 0 duplicates within any run, and IDs
   reappear unchanged across runs, so "have I seen this one?" is a reliable
   stop condition.
2. **Order is strictly descending by `at`** — verified with zero violations
   across all six apps, so the first known ID really does mean everything
   beyond it is already held.
3. **No retroactive edits** — `content_diff = 0` and `score_diff = 0`
   everywhere, so there is no reason to re-read rows we already have.
4. **Deep paging is reliable and cheap** — 10,000 reviews, 0 duplicates, token
   still alive, 21s of request time, so the occasional deep catch-up after an
   outage is affordable.

Caveats to build in: keep a **page cap** so a first run or a long outage cannot
page forever; on hitting that cap, log it and treat the run as incomplete rather
than silently accepting a gap. Because of the ~24h cutoff, the watermark will
always trail real time by about a day — that is a property of the source, not
something the stop condition can fix. And point 3 holds for *edits*, not
*deletions* (see n=1 above), so a periodic re-scan of stored IDs may still be
wanted.

### Still open

* Only one gap longer than a few minutes has been tested (15.7h). Runs spread
  across several days, and across a weekend, would say more.
* Deletion rate is unmeasured (n=1).
* All three runs came from one residential IP at low volume; nothing here
  predicts behaviour from a server IP at production volume.
* Whether the ~24h cutoff is stable, or varies by app, region or time.
