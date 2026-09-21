# Fields returned by `google-play-scraper`

**Source of these numbers:** 2 runs of `src/fetch_reviews.py` on 2026-09-20
(22:11 and 22:14 UTC), 6 apps x 200 newest reviews = **2,400 rows combined**
(1,200 distinct reviews, since the two runs overlapped completely).
Missing rates below are measured on those 2,400 rows, not estimated.

The library returns 11 fields per review. We drop 2 of them (`userName`,
`userImage`) before writing to disk, and add 3 of our own (`app_id`,
`category`, `fetched_at`), so the saved CSV has **12 columns**.

## Fields returned by the library

| Field | Type | Meaning | Missing rate (observed) | Useful for sentiment analysis? |
|---|---|---|---|---|
| `reviewId` | string (UUID) | Stable per-review identifier assigned by Google. | 0.0% | **Yes — as a key.** Unique within every run and stable across runs; this is what lets us de-duplicate and do incremental loads. Not a sentiment signal itself. |
| `content` | string | The review text the user wrote. | 0.0% | **Yes — this is the primary input.** Length 1–500 chars, median 28. See the language caveat below. |
| `score` | int 1–5 | Star rating. | 0.0% | **Yes — the natural label.** Gives us a free ground-truth signal to validate a sentiment model against. Distribution is heavily U-shaped (run 1: 307x 1-star, 680x 5-star, only 53x 2-star). |
| `thumbsUpCount` | int | How many other users marked the review helpful. | 0.0% | **Secondary.** Useful as a weighting/importance signal, not as sentiment. Highly skewed: median 0, max 419. |
| `at` | datetime → ISO 8601 UTC string | When the review was posted. | 0.0% | **Yes — for trend analysis.** Needed for any "sentiment over time" work. **See the timezone note below — the library's raw value is local time, and we convert it.** |
| `reviewCreatedVersion` | string \| null | App version the review was written against. | 16.1% | **Secondary.** Lets us attribute a sentiment shift to a specific release. Missing for ~10–20% of reviews depending on app (web-submitted or older reviews). |
| `appVersion` | string \| null | App version. | 16.1% | **Redundant.** In our data it is **identical to `reviewCreatedVersion` in all 1,007 rows where both are present**, and missing in exactly the same rows. Treat as a duplicate column; pick one. |
| `replyContent` | string \| null | The developer's public reply to the review. | 88.3% | **Not as user sentiment — do not mix it into the text column.** This is the *company* talking, not the customer, and it is often boilerplate. Potentially interesting as its own signal (does a reply follow a 1-star?). Presence varies enormously by app: 0% for Duolingo/Candy Crush/Uber, 17.5% Spotify, 51.5% for the small Tools app. |
| `repliedAt` | datetime → ISO 8601 UTC string \| null | When the developer replied. | 88.3% | **No.** Missing exactly when `replyContent` is missing. Only useful for response-time analysis. Same timezone conversion as `at`. |
| `userName` | string | Reviewer's Play Store display name (often a real full name). | — (**dropped**) | **No — and a privacy liability.** Dropped in `fetch_reviews.py` before saving. |
| `userImage` | string (URL) | URL of the reviewer's profile photo. | — (**dropped**) | **No.** Personal data we have no use for. Dropped before saving. |

## Fields we add ourselves

| Field | Type | Meaning | Missing rate | Useful? |
|---|---|---|---|---|
| `app_id` | string | Play Store package name, e.g. `com.spotify.music`. | 0.0% | **Yes — required.** Without it, rows from different apps are indistinguishable once merged. |
| `category` | string | Our own label (`music`, `finance`, ...), from the config list in `fetch_reviews.py`. | 0.0% | **Yes, for slicing.** Note this is *our* label, not the store's genre. |
| `fetched_at` | ISO 8601 UTC string | When *we* pulled the row. | 0.0% | **Yes — for lineage.** Distinguishes "when the review was written" (`at`) from "when we saw it". |

## Caveats that matter for sentiment analysis

1. **`lang="en"` does not guarantee English text.** It selects the storefront
   locale, not the review language. In the 1,200 distinct reviews, **18 (1.5%)
   contain non-Latin-script text** — Persian, Ukrainian, Russian, Bengali,
   Korean, Arabic — and there is additional romanized non-English (e.g. a
   Spotify review reading `"bas primum ka masla ha"`) that a script-based check
   cannot catch, so 1.5% is a floor, not the true rate. **A language-detection
   filter will be needed before sentiment scoring.**
2. **The library returns `at`/`repliedAt` in naive LOCAL time, not UTC.**
   `constants/element.py:185` builds them with `datetime.fromtimestamp(v)` and
   **passes no timezone**, so the Unix timestamp is rendered in the timezone of
   whatever machine runs the scrape. Left alone this silently mixes clocks
   (our `fetched_at` is UTC) and makes files from different machines — or from
   either side of a daylight-saving change — incomparable. It caused a 4-hour
   error in our first lag estimate.
   **`src/fetch_reviews.py` now converts both fields to ISO 8601 UTC
   (`to_utc_iso()`).** Note that sample files from runs 1–3 predate this fix
   and still hold naive local time (EDT, UTC−4); run 4 onward is UTC.

3. **The feed withholds roughly the last 24 hours of reviews.** The newest
   review available was consistently ~24.0h old across four high-volume apps.
   `at` is therefore never close to `fetched_at`, and "today's sentiment" is
   not achievable from this source. See section 4 of `observations.md`.
4. **`content` can be a single character.** Minimum observed length is 1 char.
   Very short reviews ("ok", "👍") carry little signal and may need a length floor.
5. **`appVersion` and `reviewCreatedVersion` are duplicates** in everything we
   observed — don't treat them as two independent features.
6. **No user identifier survives.** Because we drop `userName`/`userImage`, we
   cannot detect the same person reviewing twice. That is the right privacy
   trade-off, but it does rule out per-user analysis.
