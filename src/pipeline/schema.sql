PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS apps (
  app_id TEXT PRIMARY KEY,
  category TEXT,              -- our own label
  title TEXT, developer TEXT, genre TEXT,
  first_seen_run INTEGER
);

-- one row per ingested raw file; source_sha256 UNIQUE makes re-ingesting a file a no-op
CREATE TABLE IF NOT EXISTS collection_runs (
  run_id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_file TEXT NOT NULL,
  source_sha256 TEXT NOT NULL UNIQUE,
  started_at TEXT, finished_at TEXT,
  country TEXT, lang TEXT, requested_per_app INTEGER,
  ingested_at TEXT NOT NULL
);

-- per run x app: what happened + store-reported app stats at that time
CREATE TABLE IF NOT EXISTS run_apps (
  run_id INTEGER NOT NULL REFERENCES collection_runs(run_id),
  app_id TEXT NOT NULL REFERENCES apps(app_id),
  status TEXT, error TEXT, seconds REAL, fetched_at TEXT,
  n_fetched INTEGER, n_new INTEGER, n_seen_again INTEGER, n_changed INTEGER, n_rejected INTEGER,
  store_score REAL, store_ratings INTEGER, store_installs TEXT,
  oldest_review_at TEXT, newest_review_at TEXT,
  PRIMARY KEY (run_id, app_id)
);

-- current state of each review (one row per Play reviewId)
CREATE TABLE IF NOT EXISTS reviews (
  review_id TEXT PRIMARY KEY,
  app_id TEXT NOT NULL REFERENCES apps(app_id),
  score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
  content_raw TEXT NOT NULL,
  content TEXT NOT NULL,       -- normalised
  content_hash TEXT NOT NULL,
  lang TEXT,                   -- detected; 'und' if undetectable
  is_short INTEGER NOT NULL,   -- <4 alphanumeric chars
  review_at TEXT NOT NULL,     -- UTC ISO-8601
  app_version TEXT,            -- NULL when missing
  thumbs_up INTEGER,
  reply_content TEXT, replied_at TEXT,
  first_seen_run INTEGER NOT NULL REFERENCES collection_runs(run_id),
  last_seen_run INTEGER NOT NULL REFERENCES collection_runs(run_id),
  times_seen INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_reviews_app_time ON reviews(app_id, review_at);

-- every sighting of a review in a run (history of mutable fields)
CREATE TABLE IF NOT EXISTS review_observations (
  run_id INTEGER NOT NULL REFERENCES collection_runs(run_id),
  review_id TEXT NOT NULL REFERENCES reviews(review_id),
  thumbs_up INTEGER, has_reply INTEGER, reply_content TEXT,
  PRIMARY KEY (run_id, review_id)
);

-- immutable-ish fields (text/score) that differ from what we stored
CREATE TABLE IF NOT EXISTS review_changes (
  change_id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL, review_id TEXT NOT NULL,
  field TEXT NOT NULL, old_value TEXT, new_value TEXT
);

CREATE TABLE IF NOT EXISTS rejected_reviews (
  run_id INTEGER NOT NULL, app_id TEXT, review_id TEXT,
  reason TEXT NOT NULL, payload TEXT
);

-- downstream layer: model-ready sentiment dataset
DROP VIEW IF EXISTS sentiment_ready;
CREATE VIEW sentiment_ready AS
SELECT r.review_id, r.app_id, a.category, r.content, r.score,
       CASE WHEN r.score >= 4 THEN 'positive' WHEN r.score <= 2 THEN 'negative' ELSE 'neutral' END AS label,
       r.review_at, r.app_version
FROM reviews r JOIN apps a USING (app_id)
WHERE r.lang = 'en' AND r.is_short = 0
  AND r.review_id = (SELECT MIN(r2.review_id) FROM reviews r2        -- one copy of identical text per app
                     WHERE r2.app_id = r.app_id AND r2.content_hash = r.content_hash AND r2.score = r.score
                       AND r2.lang = 'en' AND r2.is_short = 0);

CREATE INDEX IF NOT EXISTS ix_reviews_dedupe ON reviews(app_id, content_hash, score);
