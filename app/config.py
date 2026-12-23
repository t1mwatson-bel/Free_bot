import os
from pathlib import Path

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "").strip()
SIGNAL_CHAT_ID = os.getenv("SIGNAL_CHAT_ID", ADMIN_CHAT_ID).strip()

BOOKMAKER_BASE_URL = os.getenv("BOOKMAKER_BASE_URL", "https://bqb2ujb4wu14.top").strip().rstrip("/")

ODDSPORTAL_URL = os.getenv(
    "ODDSPORTAL_URL",
    "https://www.oddsportal.com/dropping-odds/3/2/1/football/?_rsc=oyGDnp_9Gc1-w1Po",
)
SCAN_INTERVAL_SECONDS = max(30, int(os.getenv("SCAN_INTERVAL_SECONDS", "180")))

# Bothost uses persistent /app storage by default, as in foot_live.
DATA_DIR = Path(os.getenv("DATA_DIR", "/app")).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_PATH = Path(
    os.getenv("DATABASE_PATH", str(DATA_DIR / "football_intelligence.sqlite3"))
).expanduser()
if not DATABASE_PATH.is_absolute():
    DATABASE_PATH = DATA_DIR / DATABASE_PATH
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
