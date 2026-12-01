"""Telegram Bot API client implemented with requests (no aiogram)."""
import logging
import threading
from typing import Optional

import requests

API_BASE = "https://api.telegram.org/bot{token}/{method}"
LONG_POLL_SECONDS = 25
REQUEST_TIMEOUT_SECONDS = 35


class TelegramBot:
    def __init__(self, token: str, session: Optional[requests.Session] = None):
        self.token = token
        self.session = session or requests.Session()
        self.api_base = f"https://api.telegram.org/bot{token}"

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
                f"Telegram API {method} failed: {payload.get('description', 'unknown error')}"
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

    def start_polling(self, stop_event: threading.Event):
        # getUpdates cannot be used while a webhook is active.
        self._call("deleteWebhook", params={"drop_pending_updates": "false"})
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
                    "getUpdates",
                    params=params,
                    timeout=REQUEST_TIMEOUT_SECONDS,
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

    def _handle_update(self, update):
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        text = (message.get("text") or "").strip()
        if chat_id is None or not text.startswith("/"):
            return

        command = text.split()[0].split("@", 1)[0].lower()
        if command in ("/start", "/help"):
            answer = (
                "<b>FOOTBALL INTELLIGENCE</b>\n"
                "Система подключена. Мониторинг футбольного рынка 1X2.\n\n"
                "Доступные команды: /start, /help"
            )
            try:
                self.send_message(chat_id, answer)
            except Exception:
                logging.exception("Failed to send Telegram response to chat %s", chat_id)
        else:
            try:
                self.send_message(chat_id, "Неизвестная команда. Используйте /help.")
            except Exception:
                logging.exception("Failed to send Telegram help response to chat %s", chat_id)


def run_bot(token: str, stop_event: threading.Event):
    if not token:
        raise RuntimeError("BOT_TOKEN is missing; set it in Bothost environment variables")
    TelegramBot(token).start_polling(stop_event)
