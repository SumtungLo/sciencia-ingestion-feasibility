"""Downstream layer: score `sentiment_ready` with a pretrained RoBERTa sentiment model.

Reads the view, writes ONLY to its own table `sentiment_predictions` (the ingestion tables are
never touched). Idempotent: (review_id, model) is the key, already-scored reviews are skipped.

    python -m src.downstream.roberta_sentiment [--limit N] [--batch 32]
"""
import argparse
from datetime import datetime, timezone

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from src.pipeline.ingest import connect

MODEL = "cardiffnlp/twitter-roberta-base-sentiment-latest"  # labels: negative / neutral / positive

DDL = """CREATE TABLE IF NOT EXISTS sentiment_predictions (
  review_id TEXT NOT NULL REFERENCES reviews(review_id),
  model TEXT NOT NULL,
  pred_label TEXT NOT NULL,
  p_negative REAL, p_neutral REAL, p_positive REAL,
  scored_at TEXT NOT NULL,
  PRIMARY KEY (review_id, model))"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--batch", type=int, default=32)
    a = ap.parse_args()
    con = connect()
    con.execute(DDL)
    q = ("SELECT review_id, content FROM sentiment_ready WHERE review_id NOT IN "
         "(SELECT review_id FROM sentiment_predictions WHERE model=?)" + (f" LIMIT {a.limit}" if a.limit else ""))
    todo = con.execute(q, (MODEL,)).fetchall()
    print(len(todo), "reviews to score")
    if not todo:
        return
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL).eval()
    names = [model.config.id2label[i].lower() for i in range(model.config.num_labels)]
    for i in range(0, len(todo), a.batch):
        chunk = todo[i:i + a.batch]
        enc = tok([c for _, c in chunk], truncation=True, max_length=128, padding=True, return_tensors="pt")
        with torch.no_grad():
            p = torch.softmax(model(**enc).logits, dim=-1).tolist()
        now = datetime.now(timezone.utc).isoformat()
        with con:
            con.executemany("INSERT OR IGNORE INTO sentiment_predictions VALUES (?,?,?,?,?,?,?)",
                [(rid, MODEL, names[max(range(3), key=row.__getitem__)],
                  row[names.index("negative")], row[names.index("neutral")], row[names.index("positive")], now)
                 for (rid, _), row in zip(chunk, p)])
        if (i // a.batch) % 20 == 0:
            print(f"{i + len(chunk)}/{len(todo)}", flush=True)


if __name__ == "__main__":
    main()
