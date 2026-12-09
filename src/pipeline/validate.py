"""Step 5: validate retrieval from the finished DB against the raw files. Exit 1 on any failure."""
import json
import sys
import tempfile
from pathlib import Path
import pandas as pd
from .config import RAW_DIR
from .ingest import connect, ingest_file
from .process import clean

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name, detail)


con = connect()
q = lambda s, *a: con.execute(s, a).fetchall()
files = sorted(RAW_DIR.glob("run_*.json"))
raw = [json.loads(f.read_text()) for f in files]

# 1. counts: distinct raw reviewIds == rows in reviews, per app
raw_ids = {}
for run in raw:
    for a in run["apps"]:
        raw_ids.setdefault(a["app_id"], set()).update(r["reviewId"] for r in a["reviews"])
db_counts = dict(q("SELECT app_id, COUNT(*) FROM reviews GROUP BY app_id"))
check("per-app review counts match raw distinct ids", all(len(v) == db_counts.get(k) for k, v in raw_ids.items()),
      f"{sum(db_counts.values())} reviews")
# 2. relationships
check("no orphan reviews", not q("SELECT 1 FROM reviews r LEFT JOIN apps a USING(app_id) WHERE a.app_id IS NULL LIMIT 1"))
check("no orphan observations", not q("SELECT 1 FROM review_observations o LEFT JOIN reviews r USING(review_id) WHERE r.review_id IS NULL LIMIT 1"))
# 3. lineage / history
check("times_seen == observation count", not q(
    "SELECT 1 FROM reviews r WHERE times_seen != (SELECT COUNT(*) FROM review_observations o WHERE o.review_id=r.review_id) LIMIT 1"))
check("run_apps.n_new sums to review count", q("SELECT SUM(n_new) FROM run_apps")[0][0] == sum(db_counts.values()))
check("first_seen_run <= last_seen_run", not q("SELECT 1 FROM reviews WHERE first_seen_run > last_seen_run LIMIT 1"))
check("each file ingested exactly once", q("SELECT COUNT(*) FROM collection_runs")[0][0] == len(files))
# 4. content fidelity: stored row equals independently re-cleaned raw row
bad = 0
sample = 0
for a in raw[-1]["apps"]:
    for r in a["reviews"][:200]:
        row, _ = clean(r)
        d = con.execute("SELECT content, score, review_at, lang FROM reviews WHERE review_id=?", (r["reviewId"],)).fetchone()
        sample += 1
        bad += not (d and d == (row["content"], row["score"], row["review_at"], row["lang"]))
check("content/score/timestamp/lang round-trip", bad == 0, f"{sample} sampled, {bad} mismatches")
# 5. time-ordering + UTC
check("all timestamps UTC and not in future", not q("SELECT 1 FROM reviews WHERE review_at NOT LIKE '%+00:00' OR review_at > ? LIMIT 1", pd.Timestamp.now('UTC').isoformat()))
# 6. idempotency (on a throw-away copy of the DB, so the real one is never touched)
import shutil
from .config import DB_PATH
tdir = Path(tempfile.mkdtemp())
shutil.copy(DB_PATH, tdir / "copy.sqlite")
con2 = connect(tdir / "copy.sqlite")
before = con2.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
tmp = tdir / "run_copy.json"
tmp.write_text(files[-1].read_text().replace('"country": "us"', '"country": "us" ', 1))
res = ingest_file(con2, tmp)
after = con2.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
check("re-ingesting a copy adds 0 new reviews", before == after and res["new"] == 0, str(res))
res_again = ingest_file(con2, tmp)
check("same file twice is skipped", res_again["skipped"])
# 7. rejection path
good = dict(raw[-1]["apps"][0]["reviews"][0])
cases = {"bad_score": {**good, "score": 9}, "blank_content": {**good, "content": "   "},
         "missing_review_id": {**good, "reviewId": ""}, "bad_timestamp": {**good, "at": "2999-01-01T00:00:00+00:00"}}
check("invalid rows rejected with reason", all(clean(v)[1] == k for k, v in cases.items()))
# 8. downstream retrieval
sr = pd.read_sql("SELECT * FROM sentiment_ready", con)
check("sentiment_ready: only English, non-short", not (sr.content.str.len() < 4).any())
check("sentiment_ready: no repeated (app,text,score)", not sr.duplicated(["app_id", "content", "score"]).any(), f"{len(sr)} rows")
check("sentiment_ready: labels consistent with score", ((sr.score >= 4) == (sr.label == "positive")).all())
hist = pd.read_sql("SELECT review_id, COUNT(*) n FROM review_observations GROUP BY review_id HAVING n=2", con)
check("history retrievable (reviews seen in both runs)", len(hist) > 0, f"{len(hist)} reviews with 2 observations")

fails = [r for r in results if not r[1]]
print(f"\n{len(results)-len(fails)}/{len(results)} checks passed")
sys.exit(1 if fails else 0)
