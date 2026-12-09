"""Step 1b: data-quality profile of raw runs -> notes/data_quality.md"""
import json
import re
from pathlib import Path

import pandas as pd

from .config import RAW_DIR, ROOT


def load(path):
    run = json.loads(Path(path).read_text())
    rows = []
    for a in run["apps"]:
        for r in a["reviews"]:
            rows.append({**r, "app_id": a["app_id"], "category": a["category"], "fetched_at": a["fetched_at"]})
    return run, pd.DataFrame(rows)


def nonlatin(s):
    return bool(re.search(r"[^\u0000-ɏ -⯿\U0001F000-\U0001FFFF]", s or ""))


def pct(s):
    return s.mul(100).round(1).astype(str).add("%")


def profile():
    paths = sorted(RAW_DIR.glob("run_*.json"))
    run, df = load(paths[0])
    L = ["# Data quality profile (auto-generated)\n", f"Raw runs: {[p.name for p in paths]}\n",
         f"## Run 1: {len(df):,} rows, {df.app_id.nunique()} apps\n"]
    df["len"] = df.content.fillna("").str.len()
    df["at_dt"] = pd.to_datetime(df["at"], utc=True)
    g = df.groupby("app_id").agg(n=("reviewId", "size"), uniq=("reviewId", "nunique"),
                                 oldest=("at_dt", "min"), newest=("at_dt", "max"),
                                 mean_score=("score", "mean"),
                                 reply_rate=("replyContent", lambda s: s.notna().mean()),
                                 median_len=("len", "median"))
    g["span_days"] = (g.newest - g.oldest).dt.total_seconds() / 86400
    g["oldest"] = g.oldest.dt.strftime("%Y-%m-%d")
    g["newest"] = g.newest.dt.strftime("%Y-%m-%d %H:%M")
    L.append("### Per app\n\n" + g.round(2).to_markdown() + "\n")
    L.append("### Missing rate per field\n\n" + pct(df.isna().mean()).to_frame("missing").to_markdown() + "\n")
    dup_txt = df.duplicated(["app_id", "content"])
    L.append("### Duplicates\n\n"
             f"- duplicate reviewId within run: {df.reviewId.duplicated().sum()}\n"
             f"- repeated (app, content) texts: {dup_txt.sum()} ({dup_txt.mean()*100:.1f}%)\n")
    L.append("### Text quality\n\n"
             f"- empty/whitespace content: {(df.content.fillna('').str.strip() == '').sum()}\n"
             f"- length <=3 chars: {(df.len <= 3).sum()} ({(df.len <= 3).mean()*100:.1f}%)\n"
             f"- length <=10 chars: {(df.len <= 10).mean()*100:.1f}%\n"
             f"- non-Latin script: {df.content.map(nonlatin).mean()*100:.1f}%\n"
             f"- appVersion != reviewCreatedVersion: {(df.appVersion != df.reviewCreatedVersion).sum()}\n"
             f"- score outside 1..5: {(~df.score.between(1, 5)).sum()}\n"
             f"- future timestamps: {(df.at_dt > pd.Timestamp.now(tz='UTC')).sum()}\n")
    L.append("### Score distribution\n\n" + pct(df.score.value_counts(normalize=True).sort_index()).to_frame("share").to_markdown() + "\n")
    L.append("### Most repeated texts\n\n" + df.content.str.lower().value_counts().head(8).to_frame("count").to_markdown() + "\n")
    if len(paths) > 1:
        _, d2 = load(paths[1])
        m = df.merge(d2, on=["app_id", "reviewId"], suffixes=("_1", "_2"))
        L.append(f"## Repeat collection ({paths[0].name} vs {paths[1].name})\n\n"
                 f"- run1 rows {len(df):,}, run2 rows {len(d2):,}, overlap {len(m):,}\n"
                 f"- content changed: {(m.content_1 != m.content_2).sum()}\n"
                 f"- score changed: {(m.score_1 != m.score_2).sum()}\n"
                 f"- thumbsUpCount changed: {(m.thumbsUpCount_1 != m.thumbsUpCount_2).sum()}\n"
                 f"- reply added: {(m.replyContent_1.isna() & m.replyContent_2.notna()).sum()}, "
                 f"reply text changed: {((m.replyContent_1.notna()) & (m.replyContent_1 != m.replyContent_2)).sum()}\n"
                 f"- new in run2 only: {len(d2) - len(m):,}; dropped from run2: {len(df) - len(m):,}\n")
        per = pd.DataFrame({"run1": df.groupby("app_id").size(), "run2": d2.groupby("app_id").size(),
                            "overlap": m.groupby("app_id").size()}).fillna(0).astype(int)
        L.append(per.to_markdown() + "\n")
    out = ROOT / "notes" / "data_quality.md"
    out.write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    profile()
