from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "db" / "reviews.sqlite"

COUNTRY, LANG = "us", "en"
REVIEWS_PER_APP = 1500
SLEEP = 1.0

APPS = [
    ("com.spotify.music", "music"),
    ("com.duolingo", "education"),
    ("com.paypal.android.p2pmobile", "finance"),
    ("com.ubercab", "ride-hailing"),
    ("com.king.candycrushsaga", "game"),
    ("com.simplemobiletools.calculator", "tools"),
    ("com.whatsapp", "messaging"),
    ("com.netflix.mediaclient", "video"),
    ("com.instagram.android", "social"),
    ("com.amazon.mShop.android.shopping", "shopping"),
    ("com.google.android.apps.maps", "maps"),
    ("com.fitbit.FitbitMobile", "health"),
    ("com.robinhood.android", "finance"),
    ("com.zhiliaoapp.musically", "social"),
    ("org.mozilla.firefox", "browser"),
]
