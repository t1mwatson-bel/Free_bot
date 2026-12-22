"""Read-only dashboard for the existing bot process."""
import json
import logging
import os
import sqlite3
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


def published(path, channel):
    if not channel:
        return []
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro",
                                 uri=True, timeout=1)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT id, home_team, away_team, target_team, prediction_type,
                   status, final_score, sent_at
            FROM signals
            WHERE sent_at IS NOT NULL AND telegram_chat_id = ?
              AND status IN ('pending','successful','failed')
            ORDER BY sent_at DESC, id DESC LIMIT 20
        """, (channel,))
        return [dict(row) for row in rows]


def start_office(path, port=3000, host="0.0.0.0"):
    html = Path(__file__).with_name("office.html").read_bytes()
    channel = os.getenv("SIGNAL_CHAT_ID", "").strip()
    if not channel:
        logging.warning("Офис: SIGNAL_CHAT_ID не задан, личные прогнозы скрыты")

    class Office(BaseHTTPRequestHandler):
        timeout = 6

        def log_message(self, *args):
            pass

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            route = urlsplit(self.path).path
            code, mime, body = 200, "application/json", b"{}"
            if route in ("/", "/office.html"):
                mime, body = "text/html", html
            elif route == "/api/office":
                try:
                    body = json.dumps(published(path, channel)).encode()
                except sqlite3.Error:
                    code = 503
            elif route == "/health":
                body = b'{"ok":true}'
            else:
                code = 404
            self.send_response(code)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

    server = ThreadingHTTPServer((host, port), Office)
    threading.Thread(target=server.serve_forever, name="office", daemon=True).start()
    logging.info("Football Office запущен на %s:%d", host, server.server_port)
    return server
