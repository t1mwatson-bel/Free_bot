import logging
import threading
from datetime import datetime, timezone

from app.config import (
    ADMIN_CHAT_ID,
    BOT_TOKEN,
    DATABASE_PATH,
    ODDSPORTAL_URL,
    SCAN_INTERVAL_SECONDS,
    SIGNAL_CHAT_ID,
)
from app.database import Database
from app.oddsportal import fetch_candidates
from app.telegram_bot import TelegramBot, run_bot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def scanner(db: Database, stop_event: threading.Event):
    # Separate HTTP session from the Telegram polling thread.
    publisher = TelegramBot(BOT_TOKEN, database=db, signal_chat_id=SIGNAL_CHAT_ID)
    logging.info("OddsPortal scanner started; interval=%s sec", SCAN_INTERVAL_SECONDS)

    while not stop_event.is_set():
        try:
            candidates = fetch_candidates(ODDSPORTAL_URL)
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            new_signals = 0

            for candidate in candidates:
                db.save_snapshot(candidate, stamp)
                if db.create_signal(candidate, stamp) is not None:
                    new_signals += 1

            logging.info(
                "OddsPortal scan completed: %d candidates, %d new P1/P2 signals",
                len(candidates),
                new_signals,
            )
            if SIGNAL_CHAT_ID:
                publisher.publish_unsent_signals()
            elif new_signals:
                logging.warning(
                    "New signals are stored but not published: SIGNAL_CHAT_ID is not configured"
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
        run_bot(
            BOT_TOKEN,
            stop_event,
            database=db,
            admin_chat_id=ADMIN_CHAT_ID,
            signal_chat_id=SIGNAL_CHAT_ID,
        )
    except KeyboardInterrupt:
        logging.info("Shutdown requested")
    finally:
        stop_event.set()
        scanner_thread.join(timeout=10)
        logging.info("FOOTBALL INTELLIGENCE stopped")


if __name__ == "__main__":
    main()
