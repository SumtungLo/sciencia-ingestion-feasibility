"""One-off: build src/pipeline/en_vocab.txt = words frequent in confidently-English long reviews.
Used by process.detect_lang to rescue short English texts ("good", "so bad", "ok") that
statistical detectors mislabel. Re-run only if the vocabulary needs refreshing."""
import re
from collections import Counter
from pathlib import Path
from lingua import Language as L, LanguageDetectorBuilder
from .config import DB_PATH
import sqlite3

from .process import LANGS

d = LanguageDetectorBuilder.from_languages(*LANGS).build()
cnt = Counter()
for (c,) in sqlite3.connect(DB_PATH).execute("select content from reviews where length(content)>=40"):
    if d.compute_language_confidence(c, L.ENGLISH) >= 0.95:
        cnt.update(set(re.findall(r"[a-z']+", c.lower())))
words = sorted(w for w, n in cnt.items() if n >= 15)
Path(__file__).with_name("en_vocab.txt").write_text("\n".join(words))
print(len(words), "words")
