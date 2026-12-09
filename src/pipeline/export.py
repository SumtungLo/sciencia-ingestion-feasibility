"""Step 6: downstream layer. Materialise the sentiment_ready view to CSV."""
import pandas as pd
from .config import ROOT
from .ingest import connect

if __name__ == "__main__":
    df = pd.read_sql("SELECT * FROM sentiment_ready", connect())
    out = ROOT / "data" / "sentiment_ready.csv"
    df.to_csv(out, index=False)
    print(len(df), "rows ->", out)
    print(df.label.value_counts(normalize=True).round(3).to_string())
