from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from app.database import Database
from app.filters import keep_candidate
from app.models import DropCandidate
from app.scheduling import MOSCOW
from app.telegram_bot import format_signal_card


class GoalScannerTest(TestCase):
    def test_goal_only_and_preserve_published_btts(self):
        import main

        now = datetime.now(MOSCOW)
        stamp = now.isoformat()
        home = DropCandidate("a", "Sivasspor", "Samsunspor", "Turkish Cup",
                             f"t{int(now.timestamp())}", "P1", 39.84, 23.72, -40, "/a")
        self.assertTrue(keep_candidate(home))
        away = replace(home, event_key="b", selection="P2")
        old = replace(home, event_key="c")
        with TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "db")
            db.initialize()
            db.create_signal(away, stamp, "btts_yes", 2.7, 2.7)
            sid = db.create_signal(old, stamp, "btts_yes", 2.7, 2.7)
            db.mark_signal_sent(sid, "channel", 123, stamp)
            stop = Event()
            with patch.object(main, "fetch_candidates", return_value=[home, away, old]), \
                 patch.object(main, "TelegramBot") as bot, \
                 patch.object(main, "SIGNAL_CHAT_ID", "channel"), \
                 patch.object(main, "next_daily_run", side_effect=lambda _: stop.set() or now), \
                 patch("requests.sessions.Session.request") as network:
                main.scanner(db, stop)
                network.assert_not_called()
                bot.return_value.publish_unsent_signals.assert_called_once_with(now.date())
            rows = db.get_unsent_signals()
            self.assertEqual(len(rows), 2)
            for row in rows:
                team = {"P1": "Sivasspor", "P2": "Samsunspor"}[row["selection"]]
                self.assertEqual(row["prediction_type"], "team_goal")
                self.assertIsNone(row["p1_odds"])
                self.assertIsNone(row["p2_odds"])
                self.assertIn(team + " забьёт минимум 1 гол", format_signal_card(dict(row)))
            self.assertEqual(db.get_signal(sid)["prediction_type"], "btts_yes")
