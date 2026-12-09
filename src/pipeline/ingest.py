"""Step 4: raw run file -> process -> SQLite. Safe to run repeatedly."""
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import DB_PATH, RAW_DIR
from .process import clean

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path=DB_PATH):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA.read_text())
    return con


def ingest_file(con, path):
    path = Path(path)
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if con.execute("SELECT 1 FROM collection_runs WHERE source_sha256=?", (sha,)).fetchone():
        return {"skipped": True, "file": path.name}
    run = json.loads(data)
    now = datetime.now(timezone.utc).isoformat()
    totals = dict(new=0, again=0, changed=0, rejected=0)
    with con:  # one transaction per file: all-or-nothing
        run_id = con.execute(
            "INSERT INTO collection_runs(source_file,source_sha256,started_at,finished_at,country,lang,requested_per_app,ingested_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (path.name, sha, run["run_started_at"], run.get("run_finished_at"), run["country"], run["lang"],
             run["requested_per_app"], now)).lastrowid
        for a in run["apps"]:
            m = a.get("meta") or {}
            con.execute("INSERT INTO apps(app_id,category,title,developer,genre,first_seen_run) VALUES (?,?,?,?,?,?)"
                        " ON CONFLICT(app_id) DO UPDATE SET category=excluded.category,"
                        " title=COALESCE(excluded.title,title), developer=COALESCE(excluded.developer,developer),"
                        " genre=COALESCE(excluded.genre,genre)",
                        (a["app_id"], a["category"], m.get("title"), m.get("developer"), m.get("genre"), run_id))
            n = dict(new=0, again=0, changed=0, rejected=0)
            ats = []
            seen_in_run = set()
            for raw in a["reviews"]:
                row, why = clean(raw)
                if row is None or row["review_id"] in seen_in_run:
                    con.execute("INSERT INTO rejected_reviews VALUES (?,?,?,?,?)",
                                (run_id, a["app_id"], raw.get("reviewId"), why or "duplicate_in_run",
                                 json.dumps(raw)[:2000]))
                    n["rejected"] += 1
                    continue
                seen_in_run.add(row["review_id"])
                ats.append(row["review_at"])
                old = con.execute("SELECT score,content,thumbs_up,reply_content FROM reviews WHERE review_id=?",
                                  (row["review_id"],)).fetchone()
                if old is None:
                    con.execute(
                        "INSERT INTO reviews(review_id,app_id,score,content_raw,content,content_hash,lang,is_short,review_at,"
                        "app_version,thumbs_up,reply_content,replied_at,first_seen_run,last_seen_run) "
                        "VALUES (:review_id,:app_id,:score,:content_raw,:content,:content_hash,:lang,:is_short,:review_at,"
                        ":app_version,:thumbs_up,:reply_content,:replied_at,:run,:run)",
                        {**row, "app_id": a["app_id"], "run": run_id})
                    n["new"] += 1
                else:
                    n["again"] += 1
                    for f, o, v in (("score", old[0], row["score"]), ("content", old[1], row["content"])):
                        if o != v:
                            con.execute("INSERT INTO review_changes(run_id,review_id,field,old_value,new_value) VALUES (?,?,?,?,?)",
                                        (run_id, row["review_id"], f, str(o), str(v)))
                            n["changed"] += 1
                    con.execute(
                        "UPDATE reviews SET score=:score,content_raw=:content_raw,content=:content,content_hash=:content_hash,"
                        "lang=:lang,is_short=:is_short,thumbs_up=:thumbs_up,reply_content=:reply_content,"
                        "replied_at=:replied_at,last_seen_run=:run,times_seen=times_seen+1 WHERE review_id=:review_id",
                        {**row, "run": run_id})
                con.execute("INSERT INTO review_observations VALUES (?,?,?,?,?)",
                            (run_id, row["review_id"], row["thumbs_up"], int(row["reply_content"] is not None), row["reply_content"]))
            con.execute("INSERT INTO run_apps VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (run_id, a["app_id"], a["status"], a["error"], a["seconds"], a["fetched_at"], len(a["reviews"]),
                         n["new"], n["again"], n["changed"], n["rejected"], m.get("score"), m.get("ratings"),
                         m.get("installs"), min(ats) if ats else None, max(ats) if ats else None))
            for k in totals:
                totals[k] += n[k]
    return {"skipped": False, "file": path.name, "run_id": run_id, **totals}


def main(paths=None):
    con = connect()
    for p in paths or sorted(RAW_DIR.glob("run_*.json")):
        print(ingest_file(con, p))


if __name__ == "__main__":
    main(sys.argv[1:] or None)
