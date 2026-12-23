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
from app.bookmaker import choose_prediction, fetch_prematch_games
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
    # Catch up immediately on process start; subsequent scans run at two-hour intervals on the Moscow clock.
    next_run = datetime.now(MOSCOW)
    logging.info(
        "Планировщик запущен: выполняю проверку матчей на сегодня; "
        "далее каждые 2 часа с 00:05 МСК",
    )

    while not stop_event.is_set():
        now = datetime.now(MOSCOW)
        if now < next_run:
            if stop_event.wait(min((next_run - now).total_seconds(), 60)):
                break
            continue

        target_date = now.date()
        logging.info(
            "Начинаю проверку OddsPortal. Ищу матчи на сегодня: %s",
            target_date.strftime("%d.%m.%Y"),
        )
        try:
            candidates = fetch_candidates(ODDSPORTAL_URL)
            today_candidates = [
                candidate
                for candidate in candidates
                if kickoff_moscow_date(candidate.kickoff_text) == target_date
            ]
            excluded = len(candidates) - len(today_candidates)
            # Check bookmaker odds only after OddsPortal has found the match.
            # On feed failure or no exact fixture match, keep the original forecast.
            bookmaker_games = []
            if today_candidates:
                try:
                    bookmaker_games = fetch_prematch_games(BOOKMAKER_BASE_URL)
                    logging.info("Прематч-линия БК загружена: матчей=%d", len(bookmaker_games))
                except Exception:
                    logging.exception(
                        "Не удалось загрузить прематч-линию БК; "
                        "оставляю первоначальные прогнозы"
                    )

            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            new_signals = 0
            btts_predictions = 0

            for candidate in today_candidates:
                db.save_snapshot(candidate, stamp)
                prediction_type, p1_odds, p2_odds = choose_prediction(
                    candidate, bookmaker_games
                )
                if prediction_type == "btts_yes":
                    btts_predictions += 1
                    logging.info(
                        "П1/П2 близки для %s — %s: %.2f / %.2f; "
                        "прогноз заменён на ОБЕ ЗАБЬЮТ — ДА",
                        candidate.home_team, candidate.away_team, p1_odds, p2_odds,
                    )
                if db.create_signal(
                    candidate, stamp,
                    prediction_type=prediction_type,
                    p1_odds=p1_odds,
                    p2_odds=p2_odds,
                ) is not None:
                    new_signals += 1

            logging.info(
                "Результат поиска: найдено кандидатов=%d; "
                "матчей на сегодня=%d; другие даты/неизвестная дата=%d; "
                "новых прогнозов=%d; прогнозов ОЗ после проверки БК=%d",
                len(candidates),
                len(today_candidates),
                excluded,
                new_signals,
                btts_predictions,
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
                "Проверка OddsPortal не завершилась. История базы сохранена."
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
    from app.ruscore import run_results
    results_thread = threading.Thread(target=run_results, args=(db, BOT_TOKEN, stop_event),
                                      name="ruscore-results", daemon=True)
    results_thread.start()

    office = None
    try:
        from football_office.web import start_office
        office = start_office(DATABASE_PATH)
    except Exception:
        logging.exception("Офис недоступен. Telegram-бот продолжает работу.")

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
        if office is not None:
            office.shutdown()
            office.server_close()
        results_thread.join(timeout=5)
        scanner_thread.join(timeout=10)
        logging.info("FOOTBALL INTELLIGENCE остановлен")


if __name__ == "__main__":
    main()
