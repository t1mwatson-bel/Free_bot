import asyncio
import logging
from datetime import datetime, timezone
from app.config import BOT_TOKEN, ODDSPORTAL_URL, SCAN_INTERVAL_SECONDS, HEADLESS, DATABASE_PATH
from app.database import Database
from app.oddsportal import fetch_candidates
from app.telegram_bot import run_bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

async def scanner():
    db = Database(DATABASE_PATH)
    db.initialize()
    while True:
        try:
            candidates = await fetch_candidates(ODDSPORTAL_URL, HEADLESS)
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for c in candidates:
                db.save_snapshot(c, stamp)
            logging.info("OddsPortal scan: %d allowed P1/P2 candidates", len(candidates))
        except Exception:
            logging.exception("Scan failed; stored history remains untouched")
        await asyncio.sleep(SCAN_INTERVAL_SECONDS)

async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing; set it in .env")
    await asyncio.gather(scanner(), run_bot(BOT_TOKEN))

if __name__ == "__main__":
    asyncio.run(main())
