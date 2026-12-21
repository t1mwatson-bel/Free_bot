import logging
import threading
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.config import (
    ADMIN_CHAT_ID,
    BOT_TOKEN,
    BOOKMAKER_BASE_URL,
    DATABASE_PATH,
    ODDSPORTAL_URL,
    SIGNAL_CHAT_ID,
)
from app.bookmaker import fetch_balanced_candidates, format_balanced_signal
from app.database import Database
from app.oddsportal import fetch_candidates
from app.scheduling import kickoff_moscow_date, next_daily_run
from app.telegram_bot import TelegramBot, run_bot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

MOSCOW = ZoneInfo("Europe/Moscow")


def scanner(db: Database, stop_event: threading.Event):
    # Separate HTTP session from the Telegram polling thread.
    publisher = TelegramBot(BOT_TOKEN, database=db, signal_chat_id=SIGNAL_CHAT_ID)
    # Catch up immediately on process start; subsequent scans run at 00:05 and 09:00 MSK.
    next_run = datetime.now(MOSCOW)
    balanced_sent = set()
    logging.info(
        "Планировщик запущен: выполняю проверку матчей на сегодня; "
        "далее ежедневно в 00:05 и 09:00 МСК",
    )

    while not stop_event.is_set():
        now = datetime.now(MOSCOW)
        if now < next_run:
            if stop_event.wait(min((next_run - now).total_seconds(), 60)):
                break
            continue

        target_date = now.date()
        logging.info(
            "Начинаю суточную проверку OddsPortal. Ищу матчи на сегодня: %s",
            target_date.strftime("%d.%m.%Y"),
        )
        # BALANCED ODDS reads the bookmaker's prematch line independently.
        # It does not use OddsPortal, drops, snapshots, or the UNDERDOG GOAL parser.
        if SIGNAL_CHAT_ID:
            try:
                balanced_candidates = fetch_balanced_candidates(BOOKMAKER_BASE_URL)
                balanced_delivered = 0
                for balanced in balanced_candidates:
                    if balanced.event_key in balanced_sent:
                        continue
                    publisher.send_message(
                        SIGNAL_CHAT_ID, format_balanced_signal(balanced)
                    )
                    balanced_sent.add(balanced.event_key)
                    balanced_delivered += 1
                logging.info(
                    "BALANCED ODDS: найдено=%d; отправлено новых=%d",
                    len(balanced_candidates), balanced_delivered,
                )
            except Exception:
                # A bookmaker-feed outage must not interrupt the existing OddsPortal scan.
                logging.exception("BALANCED ODDS: ошибка чтения/публикации линии БК")

        try:
            candidates = fetch_candidates(ODDSPORTAL_URL)
            today_candidates = [
                candidate
                for candidate in candidates
                if kickoff_moscow_date(candidate.kickoff_text) == target_date
            ]
            excluded = len(candidates) - len(today_candidates)
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            new_signals = 0

            for candidate in today_candidates:
                db.save_snapshot(candidate, stamp)
                if db.create_signal(candidate, stamp) is not None:
                    new_signals += 1

            logging.info(
                "Результат поиска: найдено кандидатов=%d; "
                "матчей на сегодня=%d; другие даты/неизвестная дата=%d; "
                "новых прогнозов=%d",
                len(candidates),
                len(today_candidates),
                excluded,
                new_signals,
            )

            if candidates:
                eligible_pairs = {
                    (candidate.event_key, candidate.selection)
                    for candidate in today_candidates
                }
                suppressed = db.suppress_unsent_signals_not_in(
                    eligible_pairs, target_date
                )
                if suppressed:
                    logging.warning(
                        "Старые неподходящие непросланные сигналы за %s "
                        "переведены в suppressed: %d",
                        target_date.strftime("%d.%m.%Y"),
                        suppressed,
                    )
            else:
                logging.warning(
                    "OddsPortal не вернул ни одного подходящего кандидата; "
                    "публикация старой очереди пропущена, история сохранена."
                )

            if SIGNAL_CHAT_ID and candidates:
                delivery = publisher.publish_unsent_signals(target_date)
                logging.info(
                    "Рассылка за %s завершена: отправлено=%d; "
                    "ожидают отправки=%d; пропущено (другая дата)=%d",
                    target_date.strftime("%d.%m.%Y"),
                    delivery["sent"],
                    delivery["pending"],
                    delivery["skipped"],
                )
            elif not SIGNAL_CHAT_ID:
                logging.info(
                    "Публикация не настроена: добавьте SIGNAL_CHAT_ID в Bothost. "
                    "Прогнозы сохранены в базе и не потеряны."
                )

            stats = db.get_stats()
            logging.info(
                "Статистика прогнозов: всего=%d; успешно=%d; неуспешно=%d; "
                "ожидают результата=%d; проходимость=%.1f%%",
                stats["total"],
                stats["successful"],
                stats["failed"],
                stats["pending"],
                stats["success_rate"],
            )
        except Exception:
            logging.exception(
                "Суточная проверка не завершилась. История базы сохранена."
            )

        next_run = next_daily_run(datetime.now(MOSCOW))
        logging.info(
            "Следующая проверка OddsPortal: %s МСК",
            next_run.strftime("%d.%m.%Y %H:%M:%S"),
        )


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
        logging.info("Остановка по команде")
    finally:
        stop_event.set()
        scanner_thread.join(timeout=10)
        logging.info("FOOTBALL INTELLIGENCE остановлен")


if __name__ == "__main__":
    main()
