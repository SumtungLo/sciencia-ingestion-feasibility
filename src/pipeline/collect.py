"""Step 1: pull raw reviews (paged) + app metadata, write untouched JSON per run."""
import json, sys, time, traceback
from datetime import datetime, timezone
from google_play_scraper import Sort, reviews, app as app_meta
from .config import *


def _default(o):
    if isinstance(o, datetime):
        # library returns naive LOCAL time -> normalise to UTC at the source
        return o.astimezone(timezone.utc).isoformat()
    raise TypeError(type(o))


def fetch_app(app_id, n):
    out, token = [], None
    while len(out) < n:
        batch, token = reviews(app_id, lang=LANG, country=COUNTRY, sort=Sort.NEWEST,
                               count=min(200, n - len(out)), continuation_token=token)
        out += batch
        if not batch or token is None:
            break
    return out[:n]


def collect(n=REVIEWS_PER_APP):
    started = datetime.now(timezone.utc)
    slug = started.strftime("%Y%m%dT%H%M%SZ")
    run = {"run_started_at": started.isoformat(), "country": COUNTRY, "lang": LANG,
           "requested_per_app": n, "apps": []}
    for app_id, cat in APPS:
        rec = {"app_id": app_id, "category": cat, "status": "ok", "error": "", "meta": {}, "reviews": []}
        t0 = time.time()
        try:
            m = app_meta(app_id, lang=LANG, country=COUNTRY)
            rec["meta"] = {k: m.get(k) for k in ("title", "developer", "genre", "score", "ratings", "reviews", "installs")}
            rec["reviews"] = fetch_app(app_id, n)
            if not rec["reviews"]:
                rec["status"] = "empty"
        except Exception as e:
            rec["status"], rec["error"] = "error", f"{type(e).__name__}: {e}"
        rec["seconds"] = round(time.time() - t0, 2)
        rec["fetched_at"] = datetime.now(timezone.utc).isoformat()
        print(f"{app_id:40s} {rec['status']:6s} {len(rec['reviews']):5d} {rec['seconds']}s", flush=True)
        run["apps"].append(rec)
        time.sleep(SLEEP)
    run["run_finished_at"] = datetime.now(timezone.utc).isoformat()
    path = RAW_DIR / f"run_{slug}.json"
    path.write_text(json.dumps(run, default=_default))
    print("wrote", path)
    return path


if __name__ == "__main__":
    collect(int(sys.argv[1]) if len(sys.argv) > 1 else REVIEWS_PER_APP)
