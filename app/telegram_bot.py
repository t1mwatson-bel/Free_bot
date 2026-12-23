"""Telegram Bot API client implemented directly with requests."""
import logging
from html import escape
import threading
from datetime import datetime, timezone
from typing import Optional

import requests

LONG_POLL_SECONDS = 25
REQUEST_TIMEOUT_SECONDS = 35


def _trend_graph(values) -> str:
    """Render a compact sparkline from stored snapshots without exposing odds."""
    levels = "▁▂▃▄▅▆▇█"
    values = [float(value) for value in (values or []) if value is not None and float(value) > 0]
    if len(values) < 2:
        return "▇▆▄▂"
    low, high = min(values), max(values)
    if high == low:
        return "▅" * min(len(values), 8)
    return "".join(
        levels[round((value - low) / (high - low) * (len(levels) - 1))]
        for value in values[-8:]
    )


def format_signal_card(signal: dict) -> str:
    """Build a subscriber-facing signal card showing the actual odds-drop percentage."""
    status = signal.get("status", "pending")
    header = "🟢 <b>НОВЫЙ ПРОГНОЗ</b>"
    footer = "⏳ <i>Ожидает завершения матча</i>"
    if status == "successful":
        header = "🟢 <b>ПРОГНОЗ СБЫЛСЯ</b>"
        result_label = (
            "Обе команды забили"
            if signal.get("prediction_type") == "btts_yes"
            else "Целевая команда забила"
        )
        footer = (
            f"✅ <b>{result_label}</b>\n"
            f"🏁 Итоговый счёт: <b>{escape(str(signal.get('final_score') or '—'))}</b>"
        )
    elif status == "unverified":
        header = "⚪ <b>РЕЗУЛЬТАТ НЕ ПОДТВЕРЖДЁН</b>"
        footer = "Автопроверка завершена. В проходимости не учитывается."
    elif status == "failed":
        header = "🔴 <b>ПРОГНОЗ НЕ СБЫЛСЯ</b>"
        result_label = (
            "Прогноз ОЗ не прошёл"
            if signal.get("prediction_type") == "btts_yes"
            else "Целевая команда не забила"
        )
        footer = (
            f"❌ <b>{result_label}</b>\n"
            f"🏁 Итоговый счёт: <b>{escape(str(signal.get('final_score') or '—'))}</b>"
        )

    drop_percent = abs(float(signal.get("drop_percent") or 0))
    if drop_percent == 0:
        previous_odds = float(signal.get("previous_odds") or 0)
        current_odds = float(signal.get("current_odds") or 0)
        if previous_odds > 0 and current_odds > 0:
            drop_percent = max(0.0, (previous_odds - current_odds) / previous_odds * 100)


    lines = [
        "⚽ <b>FOOTBALL INTELLIGENCE</b>",
        header,
        "",
        f"🏟 <b>{escape(str(signal.get('home_team', '')))}</b>",
        "      <i>против</i>",
        f"🏟 <b>{escape(str(signal.get('away_team', '')))}</b>",
    ]
    if signal.get("league"):
        lines.extend(["", f"🏆 {escape(str(signal['league']))}"])
    if signal.get("kickoff_text"):
        from .scheduling import kickoff_moscow_datetime
        kickoff = kickoff_moscow_datetime(signal["kickoff_text"])
        kickoff_label = (
            kickoff.strftime("%d.%m.%Y · %H:%M МСК")
            if kickoff else str(signal["kickoff_text"])
        )
        lines.append(f"🗓 {escape(kickoff_label)}")

    lines.extend([
        "",
        "━━━━━━━━━━━━━━━━━━",
        f"📉 <b>ПРОСАДКА КОЭФФИЦИЕНТА: −{drop_percent:.1f}%</b>",
        "━━━━━━━━━━━━━━━━━━",
        "",
        "🎯 <b>НАШ ПРОГНОЗ</b>",
    ])
    if signal.get("prediction_type") == "btts_yes":
        lines.append("<b>ОБЕ ЗАБЬЮТ — ДА</b>")
        if signal.get("p1_odds") and signal.get("p2_odds"):
            lines.append(
                f"П1: <b>{float(signal['p1_odds']):.2f}</b> · "
                f"П2: <b>{float(signal['p2_odds']):.2f}</b>"
            )
    else:
        lines.append(
            f"<b>{escape(str(signal.get('target_team', '')))} забьёт минимум 1 гол</b>"
        )
    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "",
        footer,
    ])
    return "\n".join(lines)


def format_stats(stats: dict, title: str) -> str:
    return (
        f"<b>{title}</b>\n"
        f"Всего сигналов: <b>{stats['total']}</b>\n"
        f"Успешные: <b>{stats['successful']}</b>\n"
        f"Неуспешные: <b>{stats['failed']}</b>\n"
        f"Ожидают результата: <b>{stats['pending']}</b>\n"
        f"Без подтверждённого счёта: <b>{stats.get('unverified', 0)}</b>\n"
        f"Сняты с публикации: <b>{stats.get('suppressed', 0)}</b>\n"
        f"Success rate: <b>{stats['success_rate']:.1f}%</b>"
    )


class TelegramBot:
    def __init__(
        self,
        token: str,
        session: Optional[requests.Session] = None,
        database=None,
        admin_chat_id: str = "",
        signal_chat_id: str = "",
    ):
        self.session = session or requests.Session()
        self.api_base = f"https://api.telegram.org/bot{token}"
        self.database = database
        self.admin_chat_id = str(admin_chat_id).strip()
        self.signal_chat_id = str(signal_chat_id).strip()

    def _call(self, method: str, *, params=None, json=None, timeout=None):
        response = self.session.post(
            f"{self.api_base}/{method}",
            params=params,
            json=json,
            timeout=timeout or REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise RuntimeError(
                f"Telegram API {method} failed: "
                f"{payload.get('description', 'unknown error')}"
            )
        return payload.get("result")

    def send_message(self, chat_id, text: str):
        return self._call(
            "sendMessage",
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )

    def edit_message(self, chat_id, message_id: int, text: str):
        return self._call(
            "editMessageText",
            json={
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )

    def publish_unsent_signals(self, target_date):
        """Publish only pending signals whose kickoff date is the requested date."""
        from .scheduling import kickoff_moscow_date

        stats = {"sent": 0, "pending": 0, "skipped": 0}
        if not self.database or not self.signal_chat_id:
            return stats

        for signal in self.database.get_unsent_signals(limit=10000):
            if kickoff_moscow_date(signal.get("kickoff_text", "")) != target_date:
                stats["skipped"] += 1
                continue
            try:
                signal["trend_values"] = self.database.get_trend(
                    signal["event_key"], signal["selection"]
                )
                sent = self.send_message(
                    self.signal_chat_id, format_signal_card(signal)
                )
                self.database.mark_signal_sent(
                    signal["id"],
                    self.signal_chat_id,
                    sent["message_id"],
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                )
                stats["sent"] += 1
                logging.info("Сигнал #%s отправлен в Telegram", signal["id"])
            except Exception:
                stats["pending"] += 1
                logging.exception(
                    "Не удалось отправить сигнал #%s; он останется в базе",
                    signal["id"],
                )
                break
        return stats

    def _reply(self, chat_id, text):
        try:
            self.send_message(chat_id, text)
        except Exception:
            logging.exception("Failed to reply to Telegram chat %s", chat_id)

    def _handle_update(self, update):
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        raw_text = (message.get("text") or "").strip()
        if chat_id is None or not raw_text.startswith("/"):
            return

        parts = raw_text.split()
        command = parts[0].split("@", 1)[0].lower()

        if command in ("/start", "/help"):
            self._reply(
                chat_id,
                "<b>FOOTBALL INTELLIGENCE</b>\n"
                "Система подключена. Мониторинг футбольного рынка 1X2.\n\n"
                "Команды:\n"
                "/stats — статистика сигналов\n"
                "/result ID success|failed СЧЁТ — отметить, забила ли целевая команда (администратор)",
            )
            return

        if command == "/stats":
            if not self.database:
                self._reply(chat_id, "Статистика временно недоступна.")
                return
            all_stats = format_stats(self.database.get_stats(), "📊 ВСЯ ИСТОРИЯ")
            week = format_stats(self.database.get_stats(7), "📅 ПОСЛЕДНИЕ 7 ДНЕЙ")
            month = format_stats(self.database.get_stats(30), "🗓 ПОСЛЕДНИЕ 30 ДНЕЙ")
            self._reply(chat_id, "\n\n".join((all_stats, week, month)))
            return

        if command == "/result":
            if str(chat_id) != self.admin_chat_id or not self.admin_chat_id:
                self._reply(chat_id, "Команда доступна только администратору.")
                return
            if len(parts) != 4:
                self._reply(chat_id, "Формат: /result ID success|failed СЧЁТ")
                return
            try:
                signal_id = int(parts[1])
            except ValueError:
                self._reply(chat_id, "ID сигнала должен быть числом.")
                return
            result_word = parts[2].lower()
            status_map = {
                "success": "successful",
                "successful": "successful",
                "failed": "failed",
                "failure": "failed",
            }
            status = status_map.get(result_word)
            if not status:
                self._reply(chat_id, "Результат: success или failed.")
                return
            settled = self.database.settle_signal(
                signal_id,
                status,
                parts[3],
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
            if not settled:
                self._reply(chat_id, "Сигнал не найден или уже получил результат.")
                return
            if settled.get("telegram_chat_id") and settled.get("telegram_message_id"):
                try:
                    settled["trend_values"] = self.database.get_trend(
                        settled["event_key"], settled["selection"]
                    )
                    self.edit_message(
                        settled["telegram_chat_id"],
                        settled["telegram_message_id"],
                        format_signal_card(settled),
                    )
                except Exception:
                    logging.exception("Could not update Telegram card for signal #%s", signal_id)
            self._reply(chat_id, f"Результат сигнала #{signal_id} сохранён.")
            return

        self._reply(chat_id, "Неизвестная команда. Используйте /help.")

    def start_polling(self, stop_event: threading.Event):
        webhook = self._call("getWebhookInfo") or {}
        if webhook.get("url"):
            raise RuntimeError(
                "У Telegram установлен webhook. Отключите его в настройках бота "
                "перед запуском long polling; бот не будет удалять webhook автоматически."
            )

        offset = None
        logging.info("Telegram Bot API polling started")
        while not stop_event.is_set():
            try:
                params = {
                    "timeout": LONG_POLL_SECONDS,
                    "allowed_updates": '["message"]',
                }
                if offset is not None:
                    params["offset"] = offset
                updates = self._call(
                    "getUpdates", params=params, timeout=REQUEST_TIMEOUT_SECONDS
                ) or []
                for update in updates:
                    update_id = update.get("update_id")
                    if isinstance(update_id, int):
                        offset = update_id + 1
                    self._handle_update(update)
            except requests.RequestException as exc:
                logging.warning("Telegram network error: %s", exc)
                stop_event.wait(5)
            except Exception:
                logging.exception("Telegram polling error")
                stop_event.wait(5)
        logging.info("Telegram polling stopped")


def run_bot(
    token: str,
    stop_event: threading.Event,
    database=None,
    admin_chat_id: str = "",
    signal_chat_id: str = "",
):
    if not token:
        raise RuntimeError("BOT_TOKEN is missing; set it in Bothost environment variables")
    bot = TelegramBot(
        token,
        database=database,
        admin_chat_id=admin_chat_id,
        signal_chat_id=signal_chat_id,
    )
    bot.start_polling(stop_event)
