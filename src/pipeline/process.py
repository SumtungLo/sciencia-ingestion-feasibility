"""Processing rules, each justified by notes/data_quality.md.

REJECT (row goes to rejected_reviews, never silently dropped):
  - missing/blank reviewId, missing app            (can't key the row)
  - score not an int in 1..5                       (0 seen; guards silent upstream change)
  - `at` missing/unparseable or in the future      (0 seen; same reason)
  - content not a string or blank after normalising (0 seen)
NORMALISE:
  - content: Unicode NFKC, strip, collapse whitespace (raw kept in content_raw)
  - empty appVersion/reply -> NULL (17.4% of versions missing; use NULL, never "")
  - timestamps -> UTC ISO-8601 (library emits naive local time; collect.py converts)
FLAG (kept, filterable downstream):
  - is_short: <4 alphanumeric chars (2.6% of rows <=3 chars, no sentiment signal beyond score)
  - lang: lingua (restricted to 22 languages) + English-vocabulary rule for <=4-word texts. lang="en" storefront != English text (3% non-Latin)
  - identical texts ("good" = 990 rows) are KEPT in `reviews` (they are real, distinct reviews)
    and de-duplicated only in the downstream sentiment_ready view.
PRIVACY: userName / userImage are dropped (not needed).
"""
import hashlib
import re
import unicodedata
from datetime import datetime, timezone

from pathlib import Path

from lingua import Language as L, LanguageDetectorBuilder

# Restricted candidate set: with all ~75 languages, short English ("good", "nice game") was
# mislabelled as Somali/Afrikaans/Polish/Romanian (35% of rows). Languages seen in the data + major ones.
LANGS = [L.ENGLISH, L.SPANISH, L.PORTUGUESE, L.FRENCH, L.GERMAN, L.ITALIAN, L.RUSSIAN, L.ARABIC,
         L.INDONESIAN, L.TURKISH, L.HINDI, L.POLISH, L.DUTCH, L.VIETNAMESE, L.THAI, L.KOREAN,
         L.JAPANESE, L.CHINESE, L.PERSIAN, L.BENGALI, L.UKRAINIAN, L.MALAY]
_DET = LanguageDetectorBuilder.from_languages(*LANGS).build()
_vocab_file = Path(__file__).with_name("en_vocab.txt")
EN_VOCAB = set(_vocab_file.read_text().split()) if _vocab_file.exists() else set()


def norm_text(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s)).strip()


def detect_lang(s):
    """ISO-639-1 code, or 'und' when there is too little text. Short texts made only of
    common English words are accepted as English (detectors are unreliable below ~3 words)."""
    if sum(c.isalpha() for c in s) < 2:
        return "und"
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", s.lower())
    if words and len(words) <= 4 and all(w in EN_VOCAB for w in words):
        return "en"
    lang = _DET.detect_language_of(s)
    return lang.iso_code_639_1.name.lower() if lang else "und"


def clean(raw, now=None):
    """Return (row_dict, None) or (None, reject_reason)."""
    now = now or datetime.now(timezone.utc)
    rid = raw.get("reviewId")
    if not isinstance(rid, str) or not rid.strip():
        return None, "missing_review_id"
    score = raw.get("score")
    if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
        return None, "bad_score"
    try:
        at = datetime.fromisoformat(raw["at"])
        if at.tzinfo is None or at > now:
            return None, "bad_timestamp"
    except (KeyError, TypeError, ValueError):
        return None, "bad_timestamp"
    c = raw.get("content")
    if not isinstance(c, str):
        return None, "bad_content"
    content = norm_text(c)
    if not content:
        return None, "blank_content"
    reply = norm_text(raw["replyContent"]) if isinstance(raw.get("replyContent"), str) else None
    ver = raw.get("appVersion") or raw.get("reviewCreatedVersion") or None
    return {
        "review_id": rid.strip(), "score": score, "content_raw": c, "content": content,
        "content_hash": hashlib.sha1(content.lower().encode()).hexdigest(),
        "lang": detect_lang(content),
        "is_short": int(sum(ch.isalnum() for ch in content) < 4),
        "review_at": at.astimezone(timezone.utc).isoformat(),
        "app_version": ver, "thumbs_up": raw.get("thumbsUpCount"),
        "reply_content": reply or None, "replied_at": raw.get("repliedAt") if reply else None,
    }, None
