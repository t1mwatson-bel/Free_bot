import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ODDSPORTAL_URL = os.getenv("ODDSPORTAL_URL", "https://www.oddsportal.com/dropping-odds/3/2/1/overall/?_rsc=oyGDnp_9Gc1-w1Po")
SCAN_INTERVAL_SECONDS = max(30, int(os.getenv("SCAN_INTERVAL_SECONDS", "180")))
HEADLESS = os.getenv("HEADLESS", "true").lower() != "false"
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", "data/football_intelligence.sqlite3"))
