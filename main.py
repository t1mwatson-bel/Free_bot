import logging
import threading
from datetime import datetime, timezone

from app.config import BOT_TOKEN, ODDSPORTAL_URL, SCAN_INTERVAL_SECONDS, DATABASE_PATH
from app.database import Database
from app.oddsportal import fetch_candidates
from app.telegram_bot import run_bot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def scanner(db: Database, stop_event: threading.Event):
    logging.info("OddsPortal scanner started; interval=%s sec", SCAN_INTERVAL_SECONDS)

    while not stop_event.is_set():
        try:
            candidates = fetch_candidates(ODDSPORTAL_URL)
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for candidate in candidates:
                db.save_snapshot(candidate, stamp)

            logging.info(
                "OddsPortal scan completed: %d allowed P1/P2 candidates",
                len(candidates),
            )
        except Exception:
            logging.exception(
                "OddsPortal scan failed; previous database history is preserved"
            )

        stop_event.wait(SCAN_INTERVAL_SECONDS)


def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is missing; add it to Bothost environment variables"
        )

    # Initialize persistent storage before starting background workers.
    db = Database(DATABASE_PATH)
    db.initialize()

    stop_event = threading.Event()
    scanner_thread = threading.Thread(
        target=scanner,
        args=(db, stop_event),
        name="oddsportal-scanner",
        daemon=True,
    )
    scanner_thread.start()

    try:
        run_bot(BOT_TOKEN, stop_event)
    except KeyboardInterrupt:
        logging.info("Shutdown requested")
    finally:
        stop_event.set()
        scanner_thread.join(timeout=10)
        logging.info("FOOTBALL INTELLIGENCE stopped")


if __name__ == "__main__":
    main()
